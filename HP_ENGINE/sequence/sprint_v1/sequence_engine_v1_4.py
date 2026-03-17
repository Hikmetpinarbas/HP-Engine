#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from statistics import mean

FUSED = Path(sys.argv[1])
MATCH_ID = sys.argv[2]
TS = sys.argv[3]
OUTDIR = Path(sys.argv[4])

OUTDIR.mkdir(parents=True, exist_ok=True)

def first_of(d, *keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default

def parse_float(x):
    if x is None:
        return None
    try:
        return float(x)
    except Exception:
        return None

def parse_ts(ev):
    ts = first_of(ev, "timestamp", "ts", "time_seconds", "second", default=None)
    f = parse_float(ts)
    if f is not None:
        return f

    minute = parse_float(first_of(ev, "minute", default=None))
    second = parse_float(first_of(ev, "second", default=None))
    if minute is not None and second is not None:
        return minute * 60.0 + second
    return None

def norm_team(ev):
    t = first_of(ev, "team_id", "team", "team_name", default="UNKNOWN_TEAM")
    t = str(t).strip() if t is not None else "UNKNOWN_TEAM"
    if not t:
        return "UNKNOWN_TEAM"
    return t

def norm_event_type(ev):
    e = first_of(ev, "event_type", "type", "action_type", "event", default="unknown")
    e = str(e).strip().lower() if e is not None else "unknown"
    if not e:
        return "unknown"
    return e

def norm_period(ev):
    p = first_of(ev, "period", "half", "match_period", default="UNKNOWN_PERIOD")
    return str(p)

def is_marker(ev_type):
    return ev_type.endswith("_marker") or ev_type in {
        "positional_attack_marker",
        "counter_attack_marker",
    }

def boundary_reason(prev_team, cur_team, ev_type, prev_ts, cur_ts, prev_period, cur_period):
    if prev_period != cur_period:
        return "period_change"

    if prev_team != cur_team:
        if ev_type == "recovery":
            return "hard_gain_team_switch"
        if ev_type == "duel":
            return "soft_gain_team_switch"
        if ev_type == "foul_won":
            return "soft_gain_team_switch"
        return "hard_gain_team_switch"

    if prev_ts is not None and cur_ts is not None:
        gap = cur_ts - prev_ts
        # v1.4: gap split daha sıkı
        # marker event gap split üretmez
        # aynı takım için kısa aralık bastırılır
        if gap >= 45.0 and ev_type not in {"unknown"} and not is_marker(ev_type):
            return "gap_split"

    return None

events = []
with FUSED.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                events.append(obj)
        except Exception:
            pass

possessions = []
trace_lines = []
ignored_unknown_team_events = 0

current = None
prev_real_team = None
prev_real_ts = None
prev_real_period = None

def close_current():
    global current
    if current is None:
        return
    current["event_count"] = len(current["event_ids"])
    if current["start_ts"] is not None and current["end_ts"] is not None:
        current["duration_sec"] = round(current["end_ts"] - current["start_ts"], 3)
    else:
        current["duration_sec"] = None

    # sequence type
    ev_types = set(current["event_types"])
    if "counter_attack_marker" in ev_types:
        seq_type = "transition"
    elif current["start_reason"] in {"file_start", "restart_attack"}:
        seq_type = "restart_attack"
    else:
        seq_type = "open_play"
    current["sequence_type"] = seq_type

    possessions.append(current)
    current = None

pos_idx = 0

for idx, ev in enumerate(events, start=1):
    event_id = first_of(ev, "event_id", default=f"{MATCH_ID}__{idx}")
    team = norm_team(ev)
    ev_type = norm_event_type(ev)
    period = norm_period(ev)
    ts = parse_ts(ev)

    # UNKNOWN_TEAM gürültü: gerçek possession sayımına girmez
    if team == "UNKNOWN_TEAM":
        ignored_unknown_team_events += 1
        trace_lines.append(
            f"IGNORE event={event_id} reason=unknown_team event_type={ev_type} period={period} ts={ts}"
        )
        continue

    # ilk gerçek takım olayı
    if current is None:
        pos_idx += 1
        current = {
            "possession_id": f"pos_{pos_idx:06d}",
            "match_id": MATCH_ID,
            "team": team,
            "owner": team,
            "period": period,
            "start_reason": "file_start",
            "start_event_id": event_id,
            "start_ts": ts,
            "end_event_id": event_id,
            "end_ts": ts,
            "event_ids": [event_id],
            "event_types": [ev_type],
        }
        trace_lines.append(
            f"START possession={current['possession_id']} event={event_id} reason=file_start team={team} owner={team} period={period} ts={ts}"
        )
        prev_real_team = team
        prev_real_ts = ts
        prev_real_period = period
        continue

    reason = boundary_reason(prev_real_team, team, ev_type, prev_real_ts, ts, prev_real_period, period)

    if reason is not None:
        close_current()
        pos_idx += 1
        current = {
            "possession_id": f"pos_{pos_idx:06d}",
            "match_id": MATCH_ID,
            "team": team,
            "owner": team,
            "period": period,
            "start_reason": reason,
            "start_event_id": event_id,
            "start_ts": ts,
            "end_event_id": event_id,
            "end_ts": ts,
            "event_ids": [event_id],
            "event_types": [ev_type],
        }
        trace_lines.append(
            f"START possession={current['possession_id']} event={event_id} reason={reason} team={team} owner={team} period={period} ts={ts}"
        )
    else:
        current["end_event_id"] = event_id
        current["end_ts"] = ts
        current["event_ids"].append(event_id)
        current["event_types"].append(ev_type)

    # marker event'ler boundary üretmez ama possession içinde kalabilir
    if not is_marker(ev_type):
        prev_real_team = team
        prev_real_ts = ts
        prev_real_period = period

close_current()

# summary
by_team = {}
by_type = {}
durations = []
event_counts = []

for p in possessions:
    team = p["team"]
    by_team[team] = by_team.get(team, 0) + 1
    st = p["sequence_type"]
    by_type[st] = by_type.get(st, 0) + 1
    event_counts.append(p["event_count"])
    if p["duration_sec"] is not None:
        durations.append(p["duration_sec"])

summary = {
    "sequence_total": len(possessions),
    "by_team": by_team,
    "by_type": by_type,
    "avg_events_per_sequence": round(mean(event_counts), 3) if event_counts else 0,
    "avg_duration_sec": round(mean(durations), 3) if durations else 0,
    "duration_known_sequences": len(durations),
    "ignored_unknown_team_events": ignored_unknown_team_events,
}

summary_path = OUTDIR / f"sequence_v1_4_{MATCH_ID}_{TS}_summary.json"
trace_path = OUTDIR / f"sequence_v1_4_{MATCH_ID}_{TS}_trace.txt"
runlog_path = OUTDIR / f"sequence_v1_4_{MATCH_ID}_{TS}_run.log"
possessions_path = OUTDIR / f"sequence_v1_4_{MATCH_ID}_{TS}_possessions.json"

summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
trace_path.write_text("\n".join(trace_lines) + "\n", encoding="utf-8")
runlog_path.write_text(
    "\n".join([
        "HPFA_SEQUENCE_V1_4",
        f"MATCH_ID={MATCH_ID}",
        f"TS={TS}",
        f"FUSED={FUSED}",
        f"OUTDIR={OUTDIR}",
        f"EVENTS_TOTAL={len(events)}",
        f"POSSESSIONS_TOTAL={len(possessions)}",
        f"IGNORED_UNKNOWN_TEAM_EVENTS={ignored_unknown_team_events}",
    ]) + "\n",
    encoding="utf-8"
)
possessions_path.write_text(json.dumps(possessions, ensure_ascii=False, indent=2), encoding="utf-8")

print(summary_path)
print(trace_path)
print(runlog_path)
print(possessions_path)
