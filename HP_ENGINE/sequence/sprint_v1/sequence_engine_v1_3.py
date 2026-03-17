#!/usr/bin/env python3
import json
import math
import re
import sys
from collections import Counter

RESTART_TYPES = {
    "kickoff", "throw_in", "free_kick", "corner", "goal_kick",
    "penalty", "drop_ball", "start", "restart"
}

HARD_GAIN_EVENTS = {
    "recovery", "ball_recovery", "interception", "clearance",
    "keeper_claim", "keeper_collect", "foul_won"
}

CONTROL_EVENTS = {
    "pass", "carry", "dribble", "touch", "cross", "shot",
    "recovery", "interception", "clearance", "ball_recovery",
    "keeper_claim", "keeper_collect", "save", "foul_won"
}

NON_POSSESSION_MARKERS = {
    "positional_attack_marker",
    "counter_attack_marker"
}

def safe_text(v):
    if v is None:
        return ""
    return str(v).strip()

def norm(v):
    return safe_text(v).lower()

def safe_float(v):
    try:
        if v in (None, ""):
            return None
        return float(v)
    except Exception:
        return None

def first_of(d, keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default

def parse_ts(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)

    s = str(v).strip()
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return float(s)

    m = re.fullmatch(r"(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)", s)
    if m:
        h = float(m.group(1) or 0)
        mm = float(m.group(2))
        ss = float(m.group(3))
        return h * 3600 + mm * 60 + ss

    return None

def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                obj["_line_no"] = i
                rows.append(obj)
            except Exception:
                continue
    return rows

def resolve_timestamp(e):
    for k in ["start_sec", "end_sec", "timestamp", "time_sec", "t", "clock", "match_time", "time"]:
        if k in e and e[k] not in (None, ""):
            ts = parse_ts(e[k])
            if ts is not None:
                return ts

    minute = first_of(e, ["minute", "min"], None)
    second = first_of(e, ["second", "sec"], None)
    if minute not in (None, ""):
        m = safe_float(minute)
        s = safe_float(second) if second not in (None, "") else 0.0
        if m is not None and s is not None:
            return m * 60 + s

    return None

def normalize_event(e):
    event_id = first_of(e, ["event_id", "id", "uid", "fusion_id"], f"line_{e.get('_line_no', 0)}")
    match_id = first_of(e, ["match_id", "match", "fixture_id"], "UNKNOWN_MATCH")
    team_id = first_of(e, ["team_id", "team", "team_code", "team_name"], "UNKNOWN_TEAM")
    player_id = first_of(e, ["player_id", "provider_player_id", "player", "player_name"], None)

    event_type = norm(first_of(e, ["event_type", "type", "eventName"], "unknown"))
    subtype = norm(first_of(e, ["subtype", "sub_type", "event_subtype", "provider_action_name"], ""))
    outcome = norm(first_of(e, ["outcome", "result", "status"], ""))

    period = first_of(e, ["period", "half", "match_period"], 1)
    try:
        period = int(period)
    except Exception:
        period = 1

    ts = resolve_timestamp(e)

    x = safe_float(first_of(e, ["x", "start_x", "pos_x"]))
    y = safe_float(first_of(e, ["y", "start_y", "pos_y"]))
    end_x = safe_float(first_of(e, ["end_x", "to_x", "dest_x", "pos_x"]))
    end_y = safe_float(first_of(e, ["end_y", "to_y", "dest_y", "pos_y"]))

    phase_hint = norm(first_of(e, ["phase_hint", "play_pattern"], "unknown"))
    possession_hint = norm(first_of(e, ["possession_hint"], "unknown"))

    restart_type = None
    if event_type in RESTART_TYPES:
        restart_type = event_type
    elif subtype in RESTART_TYPES:
        restart_type = subtype

    is_marker = event_type in NON_POSSESSION_MARKERS
    is_unknown = event_type == "unknown"
    is_control = (event_type in CONTROL_EVENTS) and not is_marker and not is_unknown
    is_hard_gain = (event_type in HARD_GAIN_EVENTS) and not is_marker and not is_unknown

    return {
        "event_id": str(event_id),
        "match_id": str(match_id),
        "team_id": safe_text(team_id) if safe_text(team_id) else "UNKNOWN_TEAM",
        "player_id": None if player_id is None else safe_text(player_id),
        "period": period,
        "timestamp": ts,
        "event_type": event_type,
        "subtype": subtype,
        "outcome": outcome,
        "x": x,
        "y": y,
        "end_x": end_x,
        "end_y": end_y,
        "phase_hint": phase_hint,
        "possession_hint": possession_hint,
        "restart_type": restart_type,
        "is_control": is_control,
        "is_hard_gain": is_hard_gain,
        "is_marker": is_marker,
        "is_unknown": is_unknown,
        "_line_no": e.get("_line_no", 0),
    }

def is_real_event(e):
    if e["event_type"] in NON_POSSESSION_MARKERS:
        return False
    if e["event_type"] == "unknown":
        return False
    return True

def should_split(prev_e, cur_e, possession_owner, gap_threshold):
    if prev_e is None:
        return True, "file_start"

    if cur_e["period"] != prev_e["period"]:
        return True, "period_change"

    if cur_e["restart_type"]:
        return True, "restart"

    if prev_e["timestamp"] is not None and cur_e["timestamp"] is not None:
        if (cur_e["timestamp"] - prev_e["timestamp"]) > gap_threshold:
            return True, "gap_split"

    if possession_owner not in ("", "UNKNOWN_TEAM", None):
        if cur_e["team_id"] != possession_owner:
            if cur_e["is_hard_gain"]:
                return True, "hard_gain_team_switch"

            if cur_e["is_control"]:
                # soft switch only if timestamp moved forward
                if prev_e["timestamp"] is None or cur_e["timestamp"] is None:
                    return True, "soft_gain_team_switch"
                if cur_e["timestamp"] > prev_e["timestamp"]:
                    return True, "soft_gain_team_switch"

    if prev_e["possession_hint"] not in ("", "unknown") and cur_e["possession_hint"] not in ("", "unknown"):
        if prev_e["possession_hint"] != cur_e["possession_hint"]:
            return True, "hint_split"

    return False, ""

def calc_sequence_type(events):
    if not events:
        return "unknown"
    if events[0]["restart_type"]:
        return "restart_attack"
    types = [e["event_type"] for e in events]
    if any(t in {"recovery", "ball_recovery", "interception"} for t in types[:3]) and len(events) <= 8:
        return "transition"
    return "open_play"

def mode_or_unknown(vals):
    vals = [v for v in vals if v not in ("", "unknown", None)]
    if not vals:
        return "unknown"
    return Counter(vals).most_common(1)[0][0]

def build_sequence(seq_no, pos_no, events, s_reason, e_reason):
    first = events[0]
    last = events[-1]

    sx, sy = first["x"], first["y"]
    ex = last["end_x"] if last["end_x"] is not None else last["x"]
    ey = last["end_y"] if last["end_y"] is not None else last["y"]

    dx = None if sx is None or ex is None else round(ex - sx, 3)
    dy = None if sy is None or ey is None else round(ey - sy, 3)

    dist = None
    if dx is not None and dy is not None:
        dist = round(math.sqrt(dx * dx + dy * dy), 3)

    start_ts = first["timestamp"]
    end_ts = last["timestamp"]
    duration = None
    if start_ts is not None and end_ts is not None:
        duration = round(max(0.0, end_ts - start_ts), 3)

    return {
        "sequence_id": f"seq_{seq_no:06d}",
        "possession_id": f"pos_{pos_no:06d}",
        "match_id": first["match_id"],
        "team_id": first["team_id"],
        "period": first["period"],
        "start_event_id": first["event_id"],
        "end_event_id": last["event_id"],
        "start_ts": start_ts,
        "end_ts": end_ts,
        "duration_sec": duration,
        "event_count": len(events),
        "start_x": sx,
        "start_y": sy,
        "end_x": ex,
        "end_y": ey,
        "progression_dx": dx,
        "progression_dy": dy,
        "progression_m": dist,
        "restart_type": first["restart_type"],
        "start_reason": s_reason,
        "end_reason": e_reason,
        "sequence_type": calc_sequence_type(events),
        "phase_hint_mode": mode_or_unknown([e["phase_hint"] for e in events]),
        "possession_hint_mode": mode_or_unknown([e["possession_hint"] for e in events]),
        "event_ids": [e["event_id"] for e in events],
    }

def summarize(seqs):
    by_team = Counter()
    by_type = Counter()
    event_counts = []
    durations = []
    ts_known = 0
    for s in seqs:
        by_team[s["team_id"]] += 1
        by_type[s["sequence_type"]] += 1
        event_counts.append(s["event_count"])
        if s["duration_sec"] is not None:
            durations.append(s["duration_sec"])
            ts_known += 1
    return {
        "sequence_total": len(seqs),
        "by_team": dict(by_team),
        "by_type": dict(by_type),
        "avg_events_per_sequence": round(sum(event_counts) / len(event_counts), 3) if event_counts else 0,
        "avg_duration_sec": round(sum(durations) / len(durations), 3) if durations else 0,
        "duration_known_sequences": ts_known,
    }

def main():
    if len(sys.argv) != 3:
        print("usage: sequence_engine_v1_3.py <fused_jsonl> <prefix_out>", file=sys.stderr)
        sys.exit(1)

    fused_path = sys.argv[1]
    prefix_out = sys.argv[2]

    raw = load_jsonl(fused_path)
    events = [normalize_event(e) for e in raw]
    events = [e for e in events if is_real_event(e)]

    events.sort(key=lambda x: (
        x["period"],
        10**18 if x["timestamp"] is None else x["timestamp"],
        x["_line_no"]
    ))

    gap_threshold = 12.0
    seqs = []
    trace = []

    current = []
    prev = None
    seq_no = 0
    pos_no = 0
    s_reason = "file_start"
    possession_owner = None

    for cur in events:
        split, why = should_split(prev, cur, possession_owner, gap_threshold)

        if split:
            if current:
                seq_no += 1
                seqs.append(build_sequence(seq_no, pos_no, current, s_reason, why))
            pos_no += 1
            current = [cur]
            s_reason = why
            possession_owner = cur["team_id"]
            trace.append(
                f"START possession=pos_{pos_no:06d} "
                f"event={cur['event_id']} reason={why} "
                f"team={cur['team_id']} owner={possession_owner} "
                f"period={cur['period']} ts={cur['timestamp']}"
            )
        else:
            current.append(cur)

        # owner can be learned later if first row is unknown_team restart
        if possession_owner in (None, "", "UNKNOWN_TEAM") and cur["team_id"] not in ("", "UNKNOWN_TEAM"):
            possession_owner = cur["team_id"]

        prev = cur

    if current:
        seq_no += 1
        seqs.append(build_sequence(seq_no, pos_no, current, s_reason, "file_end"))

    seq_path = f"{prefix_out}_sequences.jsonl"
    pos_path = f"{prefix_out}_possessions.jsonl"
    idx_path = f"{prefix_out}_index.json"
    sum_path = f"{prefix_out}_summary.json"
    trc_path = f"{prefix_out}_trace.txt"

    with open(seq_path, "w", encoding="utf-8") as f:
        for s in seqs:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    with open(pos_path, "w", encoding="utf-8") as f:
        for s in seqs:
            f.write(json.dumps({
                "possession_id": s["possession_id"],
                "sequence_id": s["sequence_id"],
                "match_id": s["match_id"],
                "team_id": s["team_id"],
                "period": s["period"],
                "start_event_id": s["start_event_id"],
                "end_event_id": s["end_event_id"],
                "event_count": s["event_count"],
                "duration_sec": s["duration_sec"],
                "sequence_type": s["sequence_type"]
            }, ensure_ascii=False) + "\n")

    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump({
            "input_event_total": len(events),
            "sequence_total": len(seqs),
            "first_sequence_id": seqs[0]["sequence_id"] if seqs else None,
            "last_sequence_id": seqs[-1]["sequence_id"] if seqs else None,
        }, f, ensure_ascii=False, indent=2)

    with open(sum_path, "w", encoding="utf-8") as f:
        json.dump(summarize(seqs), f, ensure_ascii=False, indent=2)

    with open(trc_path, "w", encoding="utf-8") as f:
        for line in trace:
            f.write(line + "\n")

if __name__ == "__main__":
    main()
