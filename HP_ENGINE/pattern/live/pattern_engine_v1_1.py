#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            try:
                rows.append(json.loads(s))
            except Exception:
                pass
    return rows

def load_registry(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return json.load(f)

def match_pattern(seq, rule):
    stype = seq.get("sequence_type")
    if stype != rule.get("sequence_type"):
        return False

    evc = seq.get("event_count", 0) or 0
    dur = seq.get("duration_sec")
    prog = seq.get("progression_m")
    team = seq.get("team_id")

    # global hygiene
    if team in (None, "", "UNKNOWN_TEAM"):
        return False

    if "min_event_count" in rule and evc < rule["min_event_count"]:
        return False
    if "max_event_count" in rule and evc > rule["max_event_count"]:
        return False
    if "max_duration_sec" in rule:
        if dur is None or dur > rule["max_duration_sec"]:
            return False
    if "min_duration_sec" in rule:
        if dur is None or dur < rule["min_duration_sec"]:
            return False
    if "min_progression_m" in rule:
        if prog is None or prog < rule["min_progression_m"]:
            return False
    if "max_progression_m" in rule:
        if prog is None or prog > rule["max_progression_m"]:
            return False

    return True

def confidence_for(seq, pattern_type):
    evc = seq.get("event_count", 0) or 0
    dur = seq.get("duration_sec")
    prog = seq.get("progression_m")

    if pattern_type == "direct_transition":
        base = 0.70
        if evc <= 5:
            base += 0.05
        if prog is not None and prog >= 10:
            base += 0.05
        return min(base, 0.86)

    if pattern_type == "sustained_build_up":
        base = 0.72
        if prog is not None and prog >= 30:
            base += 0.06
        if evc >= 12:
            base += 0.05
        return min(base, 0.90)

    if pattern_type == "direct_attack":
        base = 0.68
        if dur is not None and dur <= 8:
            base += 0.06
        if prog is not None and prog >= 20:
            base += 0.06
        return min(base, 0.86)

    if pattern_type == "set_piece_restart":
        return 0.93

    return 0.60

def choose_primary(matches):
    priority = {
        "set_piece_restart": 1,
        "sustained_build_up": 2,
        "direct_attack": 3,
        "direct_transition": 4
    }
    matches = sorted(
        matches,
        key=lambda x: (priority.get(x["pattern_type"], 99), -x["confidence"])
    )
    return matches[0]

def main():
    if len(sys.argv) != 6:
        print("usage: pattern_engine_v1_1.py <sequence_jsonl> <registry_json> <out_patterns> <out_evidence> <out_overlap>", file=sys.stderr)
        sys.exit(1)

    seq_path = Path(sys.argv[1])
    reg_path = Path(sys.argv[2])
    out_patterns = Path(sys.argv[3])
    out_evidence = Path(sys.argv[4])
    out_overlap = Path(sys.argv[5])

    seqs = load_jsonl(seq_path)
    reg = load_registry(reg_path)

    all_matches = []
    overlap_rows = []
    primary_patterns = []
    evidence_rows = []

    filtered_unknown_team = 0
    filtered_low_signal_transition = 0
    filtered_restart_noise = 0

    pcount = 0

    for seq in seqs:
        team = seq.get("team_id")
        stype = seq.get("sequence_type")
        evc = seq.get("event_count", 0) or 0
        dur = seq.get("duration_sec")
        prog = seq.get("progression_m")

        if team in (None, "", "UNKNOWN_TEAM"):
            filtered_unknown_team += 1
            continue

        seq_matches = []

        for rule in reg.get("patterns", []):
            if not match_pattern(seq, rule):
                continue

            ptype = rule["pattern_type"]

            # additional hardening
            if ptype == "direct_transition":
                # kill ultra-weak transitions
                if evc < 2:
                    filtered_low_signal_transition += 1
                    continue
                if prog is None or prog < 5:
                    filtered_low_signal_transition += 1
                    continue

            if ptype == "set_piece_restart":
                if evc < 2:
                    filtered_restart_noise += 1
                    continue

            conf = round(confidence_for(seq, ptype), 3)

            seq_matches.append({
                "pattern_type": ptype,
                "confidence": conf
            })

        if not seq_matches:
            continue

        if len(seq_matches) > 1:
            overlap_rows.append({
                "sequence_id": seq.get("sequence_id"),
                "team_id": seq.get("team_id"),
                "sequence_type": seq.get("sequence_type"),
                "matches": seq_matches
            })

        primary = choose_primary(seq_matches)

        pcount += 1
        pid = f"pat_{pcount:06d}"

        pattern_obj = {
            "pattern_id": pid,
            "match_id": seq.get("match_id"),
            "team_id": seq.get("team_id"),
            "sequence_id": seq.get("sequence_id"),
            "possession_id": seq.get("possession_id"),
            "pattern_type": primary["pattern_type"],
            "confidence": primary["confidence"],
            "derived_metrics": {
                "event_count": seq.get("event_count"),
                "duration_sec": seq.get("duration_sec"),
                "progression_m": seq.get("progression_m")
            },
            "evidence_refs": [seq.get("start_event_id"), seq.get("end_event_id")]
        }
        primary_patterns.append(pattern_obj)

        evidence_rows.append({
            "pattern_id": pid,
            "sequence_id": seq.get("sequence_id"),
            "start_event_id": seq.get("start_event_id"),
            "end_event_id": seq.get("end_event_id"),
            "sequence_type": seq.get("sequence_type"),
            "event_count": seq.get("event_count"),
            "duration_sec": seq.get("duration_sec"),
            "progression_m": seq.get("progression_m")
        })

    with open(out_patterns, "w", encoding="utf-8") as f:
        for row in primary_patterns:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with open(out_evidence, "w", encoding="utf-8") as f:
        for row in evidence_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with open(out_overlap, "w", encoding="utf-8") as f:
        for row in overlap_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    by_type = Counter(p["pattern_type"] for p in primary_patterns)
    by_team = Counter(p["team_id"] for p in primary_patterns)

    summary = {
        "sequence_input_total": len(seqs),
        "pattern_total": len(primary_patterns),
        "by_type": dict(by_type),
        "by_team": dict(by_team),
        "overlap_sequence_total": len(overlap_rows),
        "filtered_unknown_team": filtered_unknown_team,
        "filtered_low_signal_transition": filtered_low_signal_transition,
        "filtered_restart_noise": filtered_restart_noise,
        "registry_path": str(reg_path),
        "sequence_path": str(seq_path)
    }

    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
