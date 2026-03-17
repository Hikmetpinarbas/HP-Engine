#!/usr/bin/env python3
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from statistics import mode

RESTART_TYPES = {
    "kickoff", "throw_in", "free_kick", "corner", "goal_kick",
    "penalty", "drop_ball"
}

CONTROL_EVENT_HINTS = {
    "pass", "carry", "dribble", "touch", "cross", "shot",
    "recovery", "interception", "clearance", "keeper_claim",
    "keeper_collect", "save", "goal_kick", "throw_in",
    "free_kick", "corner", "penalty"
}

def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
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

def first_of(d, keys, default=None):
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return default

def norm_text(x):
    if x is None:
        return ""
    return str(x).strip().lower()

def parse_ts(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if re.match(r'^\d+(\.\d+)?$', s):
        return float(s)
    m = re.match(r'^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$', s)
    if m:
        h = float(m.group(1) or 0)
        mm = float(m.group(2))
        ss = float(m.group(3))
        return h * 3600 + mm * 60 + ss
    m2 = re.match(r'^(\d+):(\d+(?:\.\d+)?)$', s)
    if m2:
        mm = float(m2.group(1))
        ss = float(m2.group(2))
        return mm * 60 + ss
    return None

def parse_float(v):
    try:
        if v is None or v == "":
            return None
        return float(v)
    except Exception:
        return None

def normalize_event(e):
    event_type = norm_text(first_of(e, ["event_type", "type", "eventName"]))
    subtype = norm_text(first_of(e, ["subtype", "sub_type", "event_subtype", "qualifier_type"]))
    outcome = norm_text(first_of(e, ["outcome", "result", "status"]))
    period = first_of(e, ["period", "half", "match_period"], 1)
    try:
        period = int(period)
    except Exception:
        period = 1

    team_id = first_of(e, ["team_id", "team", "team_code", "team_name"])
    player_id = first_of(e, ["player_id", "player", "player_name"])
    event_id = first_of(e, ["event_id", "id", "uid"], f"line_{e.get('_line_no', 0)}")
    match_id = first_of(e, ["match_id", "match", "fixture_id"], "UNKNOWN_MATCH")

    x = parse_float(first_of(e, ["x", "start_x", "pos_x"]))
    y = parse_float(first_of(e, ["y", "start_y", "pos_y"]))
    end_x = parse_float(first_of(e, ["end_x", "to_x", "dest_x"]))
    end_y = parse_float(first_of(e, ["end_y", "to_y", "dest_y"]))

    ts = parse_ts(first_of(e, ["timestamp", "time_sec", "t", "clock", "match_time", "time"]))
    phase_hint = norm_text(first_of(e, ["phase_hint"], "unknown"))
    possession_hint = norm_text(first_of(e, ["possession_hint"], "unknown"))

    restart_type = None
    if event_type in RESTART_TYPES:
        restart_type = event_type
    elif subtype in RESTART_TYPES:
        restart_type = subtype

    is_control = False
    if event_type in CONTROL_EVENT_HINTS or subtype in CONTROL_EVENT_HINTS:
        is_control = True
    if event_type == "duel" and outcome in {"won", "success", "successful"}:
        is_control = True

    return {
        "raw": e,
        "event_id": str(event_id),
        "match_id": str(match_id),
        "team_id": None if team_id is None else str(team_id),
        "player_id": None if player_id is None else str(player_id),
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
        "is_control_event": is_control,
        "_line_no": e.get("_line_no", 0),
    }

def safe_mode(values, default="unknown"):
    vals = [v for v in values if v not in (None, "", "unknown")]
    if not vals:
        return default
    try:
        return mode(vals)
    except Exception:
        return Counter(vals).most_common(1)[0][0]

def classify_sequence(events):
    if not events:
        return "unknown"
    first_restart = next((e["restart_type"] for e in events if e["restart_type"]), None)
    if first_restart:
        return "restart_attack"
    types = [e["event_type"] for e in events]
    if "recovery" in types or "interception" in types:
        if len(events) <= 6:
            return "transition"
    return "open_play"

def make_sequence(seq_no, pos_no, events, start_reason, end_reason):
    first = events[0]
    last = events[-1]
    start_ts = first["timestamp"]
    end_ts = last["timestamp"]
    duration = None
    if start_ts is not None and end_ts is not None:
        duration = round(max(0.0, end_ts - start_ts), 3)

    sx = first["x"]
    sy = first["y"]
    ex = last["end_x"] if last["end_x"] is not None else last["x"]
    ey = last["end_y"] if last["end_y"] is not None else last["y"]

    dx = None if sx is None or ex is None else round(ex - sx, 3)
    dy = None if sy is None or ey is None else round(ey - sy, 3)
    dist = None
    if dx is not None and dy is not None:
        dist = round(math.sqrt(dx * dx + dy * dy), 3)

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
        "start_reason": start_reason,
        "end_reason": end_reason,
        "sequence_type": classify_sequence(events),
        "phase_hint_mode": safe_mode([e["phase_hint"] for e in events]),
        "possession_hint_mode": safe_mode([e["possession_hint"] for e in events]),
        "event_ids": [e["event_id"] for e in events],
    }

def should_split(prev_e, cur_e, gap_threshold):
    if prev_e is None:
        return True, "period_start"

    if cur_e["period"] != prev_e["period"]:
        return True, "period_change"

    if cur_e["restart_type"]:
        return True, "restart"

    if prev_e["timestamp"] is not None and cur_e["timestamp"] is not None:
        if (cur_e["timestamp"] - prev_e["timestamp"]) > gap_threshold:
            return True, "gap_split"

    if prev_e["possession_hint"] not in ("", "unknown") and cur_e["possession_hint"] not in ("", "unknown"):
        if prev_e["possession_hint"] != cur_e["possession_hint"]:
            return True, "hint_split"

    if prev_e["team_id"] != cur_e["team_id"] and cur_e["is_control_event"]:
        return True, "team_gain"

    return False, None

def summarize(sequences):
    by_team = defaultdict(int)
    by_type = defaultdict(int)
    events_per_seq = []
    duration_per_seq = []
    for s in sequences:
        by_team[str(s["team_id"])] += 1
        by_type[s["sequence_type"]] += 1
        events_per_seq.append(s["event_count"])
        if s["duration_sec"] is not None:
            duration_per_seq.append(s["duration_sec"])
    return {
        "sequence_total": len(sequences),
        "by_team": dict(sorted(by_team.items())),
        "by_type": dict(sorted(by_type.items())),
        "avg_events_per_sequence": round(sum(events_per_seq) / len(events_per_seq), 3) if events_per_seq else 0,
        "avg_duration_sec": round(sum(duration_per_seq) / len(duration_per_seq), 3) if duration_per_seq else 0,
    }

def main():
    if len(sys.argv) != 3:
        print("usage: sequence_engine_v1.py <fused_jsonl> <out_dir>", file=sys.stderr)
        sys.exit(1)

    fused_path = sys.argv[1]
    out_dir = sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    raw_events = load_jsonl(fused_path)
    norm_events = [normalize_event(e) for e in raw_events]
    norm_events = sorted(norm_events, key=lambda e: (
        e["period"],
        1e18 if e["timestamp"] is None else e["timestamp"],
        e["_line_no"]
    ))

    gap_threshold = 12.0
    sequences = []
    trace = []

    current = []
    seq_no = 0
    pos_no = 0
    prev = None
    pending_start_reason = "file_start"

    for cur in norm_events:
        split, reason = should_split(prev, cur, gap_threshold)
        if split:
            if current:
                seq_no += 1
                sequences.append(make_sequence(seq_no, pos_no, current, pending_start_reason, reason))
            pos_no += 1
            current = [cur]
            pending_start_reason = reason
            trace.append(f"START pos_{pos_no:06d} at {cur['event_id']} reason={reason} team={cur['team_id']} ts={cur['timestamp']}")
        else:
            current.append(cur)
        prev = cur

    if current:
        seq_no += 1
        sequences.append(make_sequence(seq_no, pos_no, current, pending_start_reason, "file_end"))

    sequences_path = os.path.join(out_dir, "sequences_v1.jsonl")
    possessions_path = os.path.join(out_dir, "possessions_v1.jsonl")
    index_path = os.path.join(out_dir, "sequence_index_v1.json")
    summary_path = os.path.join(out_dir, "sequence_summary_v1.json")
    trace_path = os.path.join(out_dir, "sequence_trace_v1.txt")

    with open(sequences_path, "w", encoding="utf-8") as f:
        for s in sequences:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    with open(possessions_path, "w", encoding="utf-8") as f:
        for s in sequences:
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

    index = {
        "match_id": sequences[0]["match_id"] if sequences else "UNKNOWN_MATCH",
        "input_event_total": len(norm_events),
        "sequence_total": len(sequences),
        "sequence_ids": [s["sequence_id"] for s in sequences],
        "possession_ids": [s["possession_id"] for s in sequences],
    }

    summary = summarize(sequences)

    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    with open(trace_path, "w", encoding="utf-8") as f:
        for line in trace:
            f.write(line + "\n")

if __name__ == "__main__":
    main()
