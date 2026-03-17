#!/usr/bin/env python3
import json
import sys
from pathlib import Path

seq_summary_path = Path(sys.argv[1])
struct_summary_path = Path(sys.argv[2])
claim_summary_path = Path(sys.argv[3])
out_json_path = Path(sys.argv[4])
out_txt_path = Path(sys.argv[5])

def load_json(path: Path):
    if not path.exists():
        return None, f"MISSING_FILE={path}"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as e:
        return None, f"READ_ERROR={path}::{e}"

issues = []
warnings = []
checks = []

final_status = "PASS"

seq, seq_err = load_json(seq_summary_path)
stc, stc_err = load_json(struct_summary_path)
clm, clm_err = load_json(claim_summary_path)

if seq_err:
    issues.append(seq_err)
if stc_err:
    issues.append(stc_err)
if clm_err:
    issues.append(clm_err)

if issues:
    final_status = "FAIL"

def fail(msg):
    global final_status
    checks.append({"status": "FAIL", "message": msg})
    final_status = "FAIL"

def warn(msg):
    checks.append({"status": "WARN", "message": msg})
    if final_status == "PASS":
        final_status = "WARN"

def ok(msg):
    checks.append({"status": "PASS", "message": msg})

if seq is not None:
    sequence_total = int(seq.get("sequence_total", 0))
    avg_events = float(seq.get("avg_events_per_sequence", 0) or 0)
    avg_duration = float(seq.get("avg_duration_sec", 0) or 0)
    by_type = seq.get("by_type", {}) or {}

    if sequence_total < 1:
        fail("sequence_total_invalid")
    else:
        ok(f"sequence_total={sequence_total}")

    if not (4 <= avg_events <= 12):
        warn(f"avg_events_per_sequence_outside_target={avg_events}")
    else:
        ok(f"avg_events_per_sequence={avg_events}")

    if not (4 <= avg_duration <= 25):
        warn(f"avg_duration_sec_outside_target={avg_duration}")
    else:
        ok(f"avg_duration_sec={avg_duration}")

    if not by_type:
        fail("sequence_by_type_missing")
    else:
        ok("sequence_by_type_present")

    if "open_play" not in by_type:
        warn("sequence_type_open_play_missing")
    else:
        ok("sequence_type_open_play_present")

    if "transition" not in by_type:
        warn("sequence_type_transition_missing")
    else:
        ok("sequence_type_transition_present")

if stc is not None:
    sequence_input_total = int(stc.get("sequence_input_total", 0))
    structure_total = int(stc.get("structure_total", 0))
    by_dom = stc.get("by_dominant_structure", {}) or {}
    missing_refs = int(stc.get("missing_event_refs", 0))

    if structure_total < 1:
        fail("structure_total_invalid")
    else:
        ok(f"structure_total={structure_total}")

    if structure_total != sequence_input_total:
        fail(f"structure_sequence_mismatch={structure_total}!={sequence_input_total}")
    else:
        ok("structure_total_matches_sequence_input")

    if not by_dom:
        fail("dominant_structure_map_missing")
    else:
        ok("dominant_structure_map_present")

    if missing_refs > 0:
        warn(f"missing_event_refs_gt_zero={missing_refs}")
    else:
        ok("missing_event_refs_zero")

if clm is not None:
    claim_total = int(clm.get("claim_total", 0))
    by_claim_type = clm.get("by_claim_type", {}) or {}

    if claim_total < 1:
        fail("claim_total_invalid")
    else:
        ok(f"claim_total={claim_total}")

    if not by_claim_type:
        fail("claim_type_map_missing")
    else:
        ok("claim_type_map_present")

    abstain_count = int(by_claim_type.get("abstain", 0))
    non_abstain = claim_total - abstain_count

    if non_abstain <= 0:
        warn("only_abstain_claims_present")
    else:
        ok(f"non_abstain_claims={non_abstain}")

report = {
    "validation_version": "v0_1",
    "status": final_status,
    "inputs": {
        "sequence_summary": str(seq_summary_path),
        "structure_summary": str(struct_summary_path),
        "claim_summary": str(claim_summary_path),
    },
    "checks": checks,
    "hard_issues": issues,
}

out_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

txt_lines = []
txt_lines.append("HPFA VALIDATION CORE V0.1")
txt_lines.append("")
txt_lines.append(f"STATUS={final_status}")
txt_lines.append(f"SEQUENCE_SUMMARY={seq_summary_path}")
txt_lines.append(f"STRUCTURE_SUMMARY={struct_summary_path}")
txt_lines.append(f"CLAIM_SUMMARY={claim_summary_path}")
txt_lines.append("")
txt_lines.append("CHECKS")
for c in checks:
    txt_lines.append(f"{c['status']}\t{c['message']}")
txt_lines.append("")
txt_lines.append("HARD_ISSUES")
if issues:
    txt_lines.extend(issues)
else:
    txt_lines.append("none")

out_txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
print(out_json_path)
print(out_txt_path)
