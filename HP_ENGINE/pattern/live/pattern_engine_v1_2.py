#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from collections import Counter

seq_path = Path(sys.argv[1])
patterns_path = Path(sys.argv[2])
evidence_path = Path(sys.argv[3])
overlap_path = Path(sys.argv[4])

if not seq_path.exists():
    raise SystemExit(f"MISSING_SEQUENCE_JSON={seq_path}")

rows = []
with seq_path.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        rows.append(json.loads(s))

patterns = []
evidence = []
overlaps = []

def classify(seq):
    start_family = seq.get("constitutional_start_family")
    end_family = seq.get("constitutional_end_family")
    family_chain = seq.get("family_chain", [])
    event_count = int(seq.get("event_count", 0))
    duration = float(seq.get("duration_sec", 0) or 0)
    seq_type = seq.get("sequence_type")
    team_id = seq.get("team_id")

    terminal = "TERMINAL_ATTEMPT" in family_chain or end_family == "TERMINAL_ATTEMPT"
    circulation_count = sum(1 for x in family_chain if x == "BALL_CIRCULATION")
    progression_count = sum(1 for x in family_chain if x == "BALL_PROGRESSION")
    regain_start = start_family in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}
    restart_start = start_family == "RESTART_INITIATION"

    matches = []

    if restart_start:
        matches.append(("set_piece_restart", 0.88))

    if regain_start:
        if terminal and duration <= 8 and event_count <= 4:
            matches.append(("counter_attack", 0.91))
        if terminal:
            matches.append(("direct_transition", 0.84))
        else:
            matches.append(("direct_transition", 0.72))

    if (not regain_start) and (not restart_start):
        if terminal and event_count <= 4 and duration <= 10:
            matches.append(("direct_attack", 0.79))

        if circulation_count >= max(2, progression_count) and event_count >= 5 and duration >= 5:
            conf = 0.70
            if circulation_count >= 3:
                conf = 0.82
            matches.append(("sustained_build_up", conf))

    if not matches:
        if seq_type == "restart_attack":
            matches.append(("set_piece_restart", 0.70))
        elif seq_type == "transition":
            matches.append(("direct_transition", 0.65))
        elif seq_type == "open_play":
            matches.append(("sustained_build_up", 0.55))
        else:
            matches.append(("unclassified_pattern", 0.40))

    # confidence desc
    matches = sorted(matches, key=lambda x: x[1], reverse=True)

    derived = {
        "event_count": event_count,
        "duration_sec": duration,
        "terminal_attempt": terminal,
        "circulation_count": circulation_count,
        "progression_count": progression_count,
        "start_family": start_family,
        "sequence_type": seq_type,
    }
    return matches, derived

pat_counter = Counter()
team_counter = Counter()
overlap_count = 0

for i, seq in enumerate(rows, start=1):
    team_id = seq.get("team_id")
    if team_id in (None, "", "UNKNOWN_TEAM"):
        continue

    matches, derived = classify(seq)
    primary_type, primary_conf = matches[0]

    pattern_id = f"{seq.get('match_id')}__PAT_{i}"
    pattern_obj = {
        "pattern_id": pattern_id,
        "match_id": seq.get("match_id"),
        "team_id": team_id,
        "sequence_id": seq.get("sequence_id"),
        "possession_id": seq.get("possession_id"),
        "pattern_type": primary_type,
        "confidence": round(primary_conf, 3),
        "derived_metrics": derived,
        "evidence_refs": [
            seq.get("start_event_id"),
            seq.get("end_event_id"),
        ],
    }
    patterns.append(pattern_obj)

    evidence.append({
        "pattern_id": pattern_id,
        "sequence_id": seq.get("sequence_id"),
        "possession_id": seq.get("possession_id"),
        "start_event_id": seq.get("start_event_id"),
        "end_event_id": seq.get("end_event_id"),
        "event_count": seq.get("event_count"),
        "duration_sec": seq.get("duration_sec"),
        "sequence_type": seq.get("sequence_type"),
        "constitutional_start_family": seq.get("constitutional_start_family"),
        "constitutional_end_family": seq.get("constitutional_end_family"),
        "family_chain": seq.get("family_chain", []),
    })

    pat_counter[primary_type] += 1
    team_counter[str(team_id)] += 1

    if len(matches) > 1:
        overlap_count += 1
        overlaps.append({
            "sequence_id": seq.get("sequence_id"),
            "team_id": team_id,
            "primary": {"pattern_type": matches[0][0], "confidence": round(matches[0][1], 3)},
            "alternatives": [
                {"pattern_type": m[0], "confidence": round(m[1], 3)}
                for m in matches[1:]
            ],
        })

with patterns_path.open("w", encoding="utf-8") as f:
    for row in patterns:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

with evidence_path.open("w", encoding="utf-8") as f:
    for row in evidence:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

with overlap_path.open("w", encoding="utf-8") as f:
    for row in overlaps:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

summary = {
    "sequence_input_total": len(rows),
    "pattern_total": len(patterns),
    "by_pattern_type": dict(pat_counter),
    "by_team": dict(team_counter),
    "overlap_sequence_total": overlap_count,
    "sequence_path": str(seq_path),
}

print(json.dumps(summary, ensure_ascii=False, indent=2))
