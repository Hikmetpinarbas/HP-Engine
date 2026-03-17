#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from statistics import mean

in_path = Path(sys.argv[1])
prefix = sys.argv[2]

seq_path = Path(f"{prefix}_sequences.jsonl")
pos_path = Path(f"{prefix}_possessions.jsonl")
sum_path = Path(f"{prefix}_summary.json")
trace_path = Path(f"{prefix}_trace.txt")
idx_path = Path(f"{prefix}_index.json")

if not in_path.exists():
    raise SystemExit(f"MISSING_INPUT={in_path}")

rows = []
with in_path.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        rows.append(json.loads(s))

def num(x):
    try:
        return float(x)
    except Exception:
        return None

def event_time(r):
    t = num(r.get("start_sec"))
    if t is not None:
        return t
    return float(r.get("row_index", 0))

rows.sort(key=lambda r: (
    int(r.get("period") or 0),
    event_time(r),
    int(r.get("row_index") or 0),
))

START_FAMILIES = {"BALL_REGAIN", "RESTART_INITIATION", "GOALKEEPER_DISTRIBUTION"}
HARD_BOUNDARY = {"HARD"}
TERMINAL_BOUNDARY = {"TERMINAL"}
CTX_MARKERS = {
    "BALL_RECEPTION_CONTROL",
}
TERMINAL_FAMILIES = {"TERMINAL_ATTEMPT"}

trace_lines = []
sequences = []
possessions = []

current = None
seq_id = 0
pos_id = 0

def get_team(r):
    t = r.get("team_id")
    return "UNKNOWN_TEAM" if t in (None, "", "null") else str(t)

def classify_sequence(events):
    fam0 = events[0].get("constitutional_family")
    fams = [e.get("constitutional_family") for e in events]
    event_count = len(events)
    duration = max(
        0.0,
        (num(events[-1].get("end_sec")) or event_time(events[-1])) -
        (num(events[0].get("start_sec")) or event_time(events[0]))
    )

    if fam0 == "RESTART_INITIATION":
        return "restart_attack"

    if fam0 in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}:
        if "TERMINAL_ATTEMPT" in fams and event_count <= 4 and duration <= 8:
            return "direct_transition"
        return "transition"

    if "TERMINAL_ATTEMPT" in fams and event_count <= 4 and duration <= 10:
        return "direct_attack"

    return "open_play"

def same_terminal_cluster(prev_event, curr_event):
    if prev_event is None:
        return False
    prev_fam = prev_event.get("constitutional_family")
    curr_fam = curr_event.get("constitutional_family")
    prev_team = get_team(prev_event)
    curr_team = get_team(curr_event)
    prev_t = event_time(prev_event)
    curr_t = event_time(curr_event)

    if prev_team != curr_team:
        return False

    if abs(curr_t - prev_t) > 0.01:
        return False

    if prev_fam in TERMINAL_FAMILIES and curr_fam in TERMINAL_FAMILIES:
        return True

    if prev_fam in TERMINAL_FAMILIES and curr_fam in CTX_MARKERS:
        return True

    if prev_fam in CTX_MARKERS and curr_fam in TERMINAL_FAMILIES:
        return True

    return False

def finalize_current():
    global current
    if not current or not current["events"]:
        current = None
        return

    events = current["events"]

    # bağlamsal tekil CTX olaylarını ve duplicate cluster artefact'larını yumuşat
    pruned = []
    last = None
    for e in events:
        fam = e.get("constitutional_family")
        if fam in CTX_MARKERS and not pruned:
            continue
        if last is not None and same_terminal_cluster(last, e):
            pruned.append(e)
            last = e
            continue
        pruned.append(e)
        last = e

    if not pruned:
        pruned = events

    start_t = num(pruned[0].get("start_sec"))
    end_t = num(pruned[-1].get("end_sec"))
    if start_t is None:
        start_t = event_time(pruned[0])
    if end_t is None:
        end_t = event_time(pruned[-1])

    duration = max(0.0, end_t - start_t)
    seq_type = classify_sequence(pruned)

    out = {
        "sequence_id": current["sequence_id"],
        "possession_id": current["possession_id"],
        "match_id": current["match_id"],
        "team_id": current["team_id"],
        "start_event_id": pruned[0].get("fusion_id"),
        "end_event_id": pruned[-1].get("fusion_id"),
        "start_sec": start_t,
        "end_sec": end_t,
        "duration_sec": round(duration, 3),
        "event_count": len(pruned),
        "sequence_type": seq_type,
        "constitutional_start_family": pruned[0].get("constitutional_family"),
        "constitutional_end_family": pruned[-1].get("constitutional_family"),
        "boundary_trigger": current["boundary_trigger"],
        "family_chain": [e.get("constitutional_family") for e in pruned],
        "event_ids": [e.get("fusion_id") for e in pruned],
    }
    sequences.append(out)

    possessions.append({
        "possession_id": current["possession_id"],
        "match_id": current["match_id"],
        "team_id": current["team_id"],
        "sequence_ids": [current["sequence_id"]],
        "start_sec": start_t,
        "end_sec": end_t,
        "duration_sec": round(duration, 3),
    })

    current = None

prev_event = None

for r in rows:
    fam = r.get("constitutional_family")
    boundary = r.get("boundary_role")
    team = get_team(r)
    period = r.get("period")
    fid = r.get("fusion_id")
    t = event_time(r)

    start_new = False
    reason = []

    if current is None:
        start_new = True
        reason.append("INIT")
    else:
        prev_team = current["team_id"]
        prev_period = current["period"]
        prev_boundary = current["last_boundary"]
        prev_family = current["last_family"]
        prev_t = current["last_time"]

        if str(period) != str(prev_period):
            start_new = True
            reason.append("PERIOD_CHANGE")

        if team != prev_team and team != "UNKNOWN_TEAM" and prev_team != "UNKNOWN_TEAM":
            start_new = True
            reason.append("TEAM_FLIP")

        if fam in START_FAMILIES and not same_terminal_cluster(prev_event, r):
            start_new = True
            reason.append(f"START_FAMILY:{fam}")

        if boundary in HARD_BOUNDARY and fam not in CTX_MARKERS and not same_terminal_cluster(prev_event, r):
            start_new = True
            reason.append(f"HARD_BOUNDARY:{boundary}")

        if prev_boundary in TERMINAL_BOUNDARY:
            # otomatik yeni sequence değil; sadece farklı cluster ise
            if not same_terminal_cluster(prev_event, r):
                if team != prev_team or (t - prev_t) > 0.5 or fam not in TERMINAL_FAMILIES.union(CTX_MARKERS):
                    start_new = True
                    reason.append("PREV_TERMINAL_SPLIT")

        if prev_family == "BALL_RELEASE_DEFENSIVE" and (t - prev_t) > 0.5:
            start_new = True
            reason.append("POST_DEFENSIVE_RELEASE")

    if start_new:
        finalize_current()
        seq_id += 1
        pos_id += 1
        current = {
            "sequence_id": seq_id,
            "possession_id": pos_id,
            "match_id": r.get("match_id"),
            "team_id": team,
            "period": period,
            "events": [],
            "boundary_trigger": "|".join(reason),
            "last_boundary": None,
            "last_family": None,
            "last_time": t,
        }
        trace_lines.append(f"NEW_SEQ\tseq={seq_id}\tteam={team}\tevent={fid}\treason={current['boundary_trigger']}")

    current["events"].append(r)
    current["last_boundary"] = boundary
    current["last_family"] = fam
    current["last_time"] = t
    prev_event = r

finalize_current()

with seq_path.open("w", encoding="utf-8") as f:
    for x in sequences:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")

with pos_path.open("w", encoding="utf-8") as f:
    for x in possessions:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")

by_team = {}
by_type = {}
durations = []
counts = []

for s in sequences:
    by_team[s["team_id"]] = by_team.get(s["team_id"], 0) + 1
    by_type[s["sequence_type"]] = by_type.get(s["sequence_type"], 0) + 1
    durations.append(s["duration_sec"])
    counts.append(s["event_count"])

summary = {
    "sequence_total": len(sequences),
    "by_team": by_team,
    "by_type": by_type,
    "avg_events_per_sequence": round(mean(counts), 3) if counts else 0,
    "avg_duration_sec": round(mean(durations), 3) if durations else 0,
    "duration_known_sequences": len(durations),
}

with sum_path.open("w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

with trace_path.open("w", encoding="utf-8") as f:
    f.write("\n".join(trace_lines) + "\n")

index = {
    "match_id": rows[0].get("match_id") if rows else None,
    "input_rows": len(rows),
    "sequence_total": len(sequences),
    "files": {
        "sequences": str(seq_path),
        "possessions": str(pos_path),
        "summary": str(sum_path),
        "trace": str(trace_path),
    }
}

with idx_path.open("w", encoding="utf-8") as f:
    json.dump(index, f, ensure_ascii=False, indent=2)
