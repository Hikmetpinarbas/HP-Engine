#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from collections import Counter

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

    evc = seq.get("event_count", 0)
    dur = seq.get("duration_sec")
    prog = seq.get("progression_m")

    if "min_event_count" in rule and evc < rule["min_event_count"]:
        return False
    if "max_event_count" in rule and evc > rule["max_event_count"]:
        return False
    if "max_duration_sec" in rule:
        if dur is None or dur > rule["max_duration_sec"]:
            return False
    if "min_progression_m" in rule:
        if prog is None or prog < rule["min_progression_m"]:
            return False

    return True

def confidence_for(seq, pattern_type):
    evc = seq.get("event_count", 0)
    dur = seq.get("duration_sec")
    prog = seq.get("progression_m")

    if pattern_type == "direct_transition":
        base = 0.72
        if evc <= 5:
            base += 0.08
        return min(base, 0.9)

    if pattern_type == "sustained_build_up":
        base = 0.70
        if prog is not None and prog >= 30:
            base += 0.08
        if evc >= 12:
            base += 0.05
        return min(base, 0.9)

    if pattern_type == "direct_attack":
        base = 0.68
        if dur is not None and dur <= 8:
            base += 0.08
        if prog is not None and prog >= 20:
            base += 0.05
        return min(base, 0.88)

    if pattern_type == "set_piece_restart":
        return 0.95

    return 0.60

def main():
    if len(sys.argv) != 5:
        print("usage: pattern_engine_v1.py <sequence_jsonl> <registry_json> <out_patterns> <out_evidence>", file=sys.stderr)
        sys.exit(1)

    seq_path = Path(sys.argv[1])
    reg_path = Path(sys.argv[2])
    out_patterns = Path(sys.argv[3])
    out_evidence = Path(sys.argv[4])

    seqs = load_jsonl(seq_path)
    reg = load_registry(reg_path)

    patterns = []
    evidence_rows = []
    pcount = 0

    for seq in seqs:
        for rule in reg.get("patterns", []):
            if match_pattern(seq, rule):
                pcount += 1
                pid = f"pat_{pcount:06d}"
                ptype = rule["pattern_type"]
                conf = round(confidence_for(seq, ptype), 3)

                pattern_obj = {
                    "pattern_id": pid,
                    "match_id": seq.get("match_id"),
                    "team_id": seq.get("team_id"),
                    "sequence_id": seq.get("sequence_id"),
                    "possession_id": seq.get("possession_id"),
                    "pattern_type": ptype,
                    "confidence": conf,
                    "derived_metrics": {
                        "event_count": seq.get("event_count"),
                        "duration_sec": seq.get("duration_sec"),
                        "progression_m": seq.get("progression_m")
                    },
                    "evidence_refs": [seq.get("start_event_id"), seq.get("end_event_id")]
                }
                patterns.append(pattern_obj)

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
        for row in patterns:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    with open(out_evidence, "w", encoding="utf-8") as f:
        for row in evidence_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    by_type = Counter(p["pattern_type"] for p in patterns)
    by_team = Counter(p["team_id"] for p in patterns)

    summary = {
        "sequence_input_total": len(seqs),
        "pattern_total": len(patterns),
        "by_type": dict(by_type),
        "by_team": dict(by_team),
        "registry_path": str(reg_path),
        "sequence_path": str(seq_path)
    }

    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
