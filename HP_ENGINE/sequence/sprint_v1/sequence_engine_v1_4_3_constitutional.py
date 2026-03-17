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
    return float(r.get("row_index") or 0)

def get_team(r):
    t = r.get("team_id")
    return "UNKNOWN_TEAM" if t in (None, "", "null") else str(t)

rows.sort(key=lambda r: (
    int(r.get("period") or 0),
    event_time(r),
    int(r.get("row_index") or 0),
))

START_FAMILIES = {"BALL_REGAIN", "RESTART_INITIATION", "GOALKEEPER_DISTRIBUTION"}
TERMINAL_FAMILIES = {"TERMINAL_ATTEMPT"}
CTX_FAMILIES = {"BALL_RECEPTION_CONTROL"}
MIRROR_FAMILIES = {
    "DUEL_CONTEST",
    "INFRACTION_STOPPAGE",
    "BALL_REGAIN",
    "DISRUPTION_PRESSURE",
}

RESTART_SETTLE_MIN_EVENTS = 5
RESTART_SETTLE_MIN_DURATION = 8.0

TRANSITION_SETTLE_MIN_EVENTS = 6
TRANSITION_SETTLE_MIN_DURATION = 8.0

LONG_BLOCK_MIN_EVENTS = 12
LONG_BLOCK_MIN_DURATION = 20.0
LONG_BLOCK_CIRC_SHARE = 0.60

trace_lines = []
sequences = []
possessions = []

current = None
seq_id = 0
pos_id = 0
prev_event = None

def same_time(a, b, tol=0.01):
    if a is None or b is None:
        return False
    return abs(event_time(a) - event_time(b)) <= tol

def mirrored_pair(prev_e, curr_e):
    if prev_e is None or curr_e is None:
        return False

    prev_f = prev_e.get("constitutional_family")
    curr_f = curr_e.get("constitutional_family")
    prev_t = get_team(prev_e)
    curr_t = get_team(curr_e)

    if not same_time(prev_e, curr_e):
        return False

    if prev_t == "UNKNOWN_TEAM" or curr_t == "UNKNOWN_TEAM":
        return False

    if prev_t == curr_t:
        return prev_f == curr_f and prev_f in MIRROR_FAMILIES

    if prev_f == curr_f and prev_f in MIRROR_FAMILIES:
        return True

    if {prev_f, curr_f} <= {"INFRACTION_STOPPAGE", "DUEL_CONTEST"}:
        return True

    return False

def terminal_cluster(prev_e, curr_e):
    if prev_e is None or curr_e is None:
        return False
    if not same_time(prev_e, curr_e):
        return False

    prev_f = prev_e.get("constitutional_family")
    curr_f = curr_e.get("constitutional_family")
    prev_t = get_team(prev_e)
    curr_t = get_team(curr_e)

    if prev_t != curr_t:
        return False

    if prev_f in TERMINAL_FAMILIES and curr_f in TERMINAL_FAMILIES.union(CTX_FAMILIES):
        return True
    if curr_f in TERMINAL_FAMILIES and prev_f in TERMINAL_FAMILIES.union(CTX_FAMILIES):
        return True
    return False

def classify_sequence(events):
    fam0 = events[0].get("constitutional_family")
    fams = [e.get("constitutional_family") for e in events]
    event_count = len(events)

    start_t = num(events[0].get("start_sec"))
    end_t = num(events[-1].get("end_sec"))
    if start_t is None:
        start_t = event_time(events[0])
    if end_t is None:
        end_t = event_time(events[-1])

    duration = max(0.0, end_t - start_t)

    if fam0 == "RESTART_INITIATION":
        return "restart_attack"

    if fam0 in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}:
        if "TERMINAL_ATTEMPT" in fams and event_count <= 4 and duration <= 8:
            return "direct_transition"
        return "transition"

    if "TERMINAL_ATTEMPT" in fams and event_count <= 4 and duration <= 10:
        return "direct_attack"

    return "open_play"

def event_cluster_role(e):
    fam = e.get("constitutional_family")
    if fam in TERMINAL_FAMILIES:
        return "terminal"
    if fam in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}:
        return "regain"
    if fam == "RESTART_INITIATION":
        return "restart"
    if fam == "BALL_CIRCULATION":
        return "circulation"
    if fam == "BALL_PROGRESSION":
        return "progression"
    if fam in {"DUEL_CONTEST", "DISRUPTION_PRESSURE", "INFRACTION_STOPPAGE"}:
        return "contest"
    if fam == "BALL_RELEASE_DEFENSIVE":
        return "release"
    return "other"

def should_soft_split(curr):
    evs = current["events"]
    if len(evs) < 2:
        return False, None

    same_team = get_team(curr) == current["team_id"]
    if not same_team:
        return False, None

    start_t = event_time(evs[0])
    curr_t = event_time(curr)
    duration = max(0.0, curr_t - start_t)
    event_count = len(evs)

    fams = [e.get("constitutional_family") for e in evs]
    circ = sum(1 for x in fams if x == "BALL_CIRCULATION")
    prog = sum(1 for x in fams if x == "BALL_PROGRESSION")
    circ_share = circ / event_count if event_count else 0.0
    has_terminal = any(x in TERMINAL_FAMILIES for x in fams)

    start_family = evs[0].get("constitutional_family")
    curr_family = curr.get("constitutional_family")

    # restart sonrası settled circulation
    if start_family == "RESTART_INITIATION":
        if event_count >= RESTART_SETTLE_MIN_EVENTS and duration >= RESTART_SETTLE_MIN_DURATION:
            if circ >= 3 and curr_family in {"BALL_CIRCULATION", "BALL_PROGRESSION"}:
                return True, "RESTART_SETTLED_SPLIT"

    # regain sonrası transition -> open_play ayrımı
    if start_family in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}:
        if event_count >= TRANSITION_SETTLE_MIN_EVENTS and duration >= TRANSITION_SETTLE_MIN_DURATION:
            if circ + prog >= 4 and curr_family in {"BALL_CIRCULATION", "BALL_PROGRESSION"}:
                return True, "TRANSITION_SETTLED_SPLIT"

    # uzun aynı takım circulation bloğu
    if event_count >= LONG_BLOCK_MIN_EVENTS and duration >= LONG_BLOCK_MIN_DURATION:
        if circ_share >= LONG_BLOCK_CIRC_SHARE and not has_terminal:
            if curr_family in {"BALL_CIRCULATION", "BALL_PROGRESSION"}:
                return True, "LONG_SAME_TEAM_BLOCK_SPLIT"

    return False, None

def finalize_current():
    global current
    if current is None or not current["events"]:
        current = None
        return

    events = current["events"]

    while events and events[0].get("constitutional_family") in CTX_FAMILIES:
        events = events[1:]

    if not events:
        current = None
        return

    pruned = []
    last = None
    for e in events:
        if last is not None:
            if terminal_cluster(last, e):
                pruned.append(e)
                last = e
                continue
            if mirrored_pair(last, e):
                pruned.append(e)
                last = e
                continue
        pruned.append(e)
        last = e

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

for r in rows:
    fam = r.get("constitutional_family")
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
        prev_family = current["last_family"]
        prev_time = current["last_time"]

        soft_split, soft_reason = should_soft_split(r)
        if soft_split:
            start_new = True
            reason.append(soft_reason)

        if str(period) != str(prev_period):
            start_new = True
            reason.append("PERIOD_CHANGE")

        if fam == "RESTART_INITIATION" and not same_time(prev_event, r):
            start_new = True
            reason.append("RESTART_INITIATION")

        if fam in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"} and not mirrored_pair(prev_event, r):
            if team != prev_team or not same_time(prev_event, r):
                start_new = True
                reason.append(f"START_FAMILY:{fam}")

        if prev_family in TERMINAL_FAMILIES and not terminal_cluster(prev_event, r):
            if not same_time(prev_event, r):
                # aynı takım yeni dolaşıma geçiyorsa yeni sequence
                if team == prev_team and fam in {"BALL_CIRCULATION", "BALL_PROGRESSION", "BALL_RECEPTION_CONTROL"}:
                    start_new = True
                    reason.append("POST_TERMINAL_RECOVERY")
                elif team != prev_team:
                    start_new = True
                    reason.append("POST_TERMINAL_TEAM_CHANGE")

        if team != prev_team and team != "UNKNOWN_TEAM" and prev_team != "UNKNOWN_TEAM":
            if not mirrored_pair(prev_event, r):
                if abs(t - prev_time) > 1.0:
                    start_new = True
                    reason.append("TEAM_FLIP_TIME_GAP")

        if prev_family == "BALL_RELEASE_DEFENSIVE" and abs(t - prev_time) > 0.5:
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
            "last_family": None,
            "last_time": t,
        }
        trace_lines.append(f"NEW_SEQ\tseq={seq_id}\tteam={team}\tevent={fid}\treason={current['boundary_trigger']}")

    current["events"].append(r)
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
