#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

canon_path = Path(sys.argv[1])
seq_path = Path(sys.argv[2])
structures_path = Path(sys.argv[3])
summary_path = Path(sys.argv[4])
trace_path = Path(sys.argv[5])

if not canon_path.exists():
    raise SystemExit(f"MISSING_CANONICAL={canon_path}")
if not seq_path.exists():
    raise SystemExit(f"MISSING_SEQUENCE={seq_path}")

canon_by_id = {}
with canon_path.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        row = json.loads(s)
        fid = row.get("fusion_id")
        if fid:
            canon_by_id[fid] = row

sequences = []
with seq_path.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        sequences.append(json.loads(s))

trace_lines = []
dominant_counter = Counter()
team_counter = Counter()
missing_event_refs = 0
structures = []

def map_event_to_structure(ev):
    fam = ev.get("constitutional_family")

    if fam == "BALL_CIRCULATION":
        return "PASS_CHAIN"
    if fam == "BALL_PROGRESSION":
        return "PROGRESSION_CHAIN"
    if fam == "DUEL_CONTEST":
        return "DUEL_CHAIN"
    if fam in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}:
        return "REGAIN_CHAIN"
    if fam == "TERMINAL_ATTEMPT":
        return "TERMINAL_CHAIN"
    if fam == "BALL_RELEASE_DEFENSIVE":
        return "RELEASE_CHAIN"
    if fam == "DISRUPTION_PRESSURE":
        return "PRESSURE_CHAIN"
    if fam == "RESTART_INITIATION":
        return "RESTART_CHAIN"
    if fam == "INFRACTION_STOPPAGE":
        return "STOPPAGE_CHAIN"
    return "MISC_CHAIN"

for seq in sequences:
    seq_id = seq.get("sequence_id")
    team_id = seq.get("team_id")
    event_ids = seq.get("event_ids", [])
    chain = []
    family_chain = []
    progression_values = []
    pressure_hits = 0
    restart_origin = False
    regain_origin = False
    terminal_presence = False

    for eid in event_ids:
        ev = canon_by_id.get(eid)
        if ev is None:
            missing_event_refs += 1
            trace_lines.append(f"MISSING_EVENT\tseq={seq_id}\tevent={eid}")
            continue

        fam = ev.get("constitutional_family")
        family_chain.append(fam)
        structure = map_event_to_structure(ev)
        chain.append(structure)

        if fam == "RESTART_INITIATION":
            restart_origin = True
        if fam in {"BALL_REGAIN", "GOALKEEPER_DISTRIBUTION"}:
            regain_origin = True
        if fam == "TERMINAL_ATTEMPT":
            terminal_presence = True
        if fam == "DISRUPTION_PRESSURE":
            pressure_hits += 1

        px = ev.get("pos_x")
        try:
            if px is not None:
                progression_values.append(float(px))
        except Exception:
            pass

    if not chain:
        trace_lines.append(f"EMPTY_STRUCTURE\tseq={seq_id}")
        continue

    counts = Counter(chain)
    dominant_structure = counts.most_common(1)[0][0]

    progression_index = 0.0
    if progression_values:
        progression_index = round(max(progression_values) - min(progression_values), 3)

    pressure_index = round(pressure_hits / max(1, len(chain)), 3)

    structure_obj = {
        "structure_id": f"{seq.get('match_id')}__STR_{seq_id}",
        "match_id": seq.get("match_id"),
        "team_id": team_id,
        "sequence_id": seq_id,
        "possession_id": seq.get("possession_id"),
        "sequence_type": seq.get("sequence_type"),
        "dominant_structure": dominant_structure,
        "structure_chain": chain,
        "constitutional_family_chain": family_chain,
        "structure_counts": dict(counts),
        "event_count": seq.get("event_count"),
        "duration_sec": seq.get("duration_sec"),
        "progression_index": progression_index,
        "pressure_index": pressure_index,
        "terminal_presence": terminal_presence,
        "restart_origin": restart_origin,
        "regain_origin": regain_origin,
    }

    structures.append(structure_obj)
    dominant_counter[dominant_structure] += 1
    team_counter[str(team_id)] += 1

    trace_lines.append(
        f"STRUCTURE\tseq={seq_id}\tteam={team_id}\tdominant={dominant_structure}"
        f"\tprogression={progression_index}\tpressure={pressure_index}"
    )

with structures_path.open("w", encoding="utf-8") as f:
    for row in structures:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

summary = {
    "sequence_input_total": len(sequences),
    "structure_total": len(structures),
    "by_dominant_structure": dict(dominant_counter),
    "by_team": dict(team_counter),
    "missing_event_refs": missing_event_refs,
    "canonical_path": str(canon_path),
    "sequence_path": str(seq_path),
}

with summary_path.open("w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

with trace_path.open("w", encoding="utf-8") as f:
    f.write("\n".join(trace_lines) + "\n")
