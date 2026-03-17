#!/usr/bin/env python3
import json
import sys
from pathlib import Path

seq_summary_path = Path(sys.argv[1])
struct_summary_path = Path(sys.argv[2])
claim_summary_path = Path(sys.argv[3])
seq_jsonl_path = Path(sys.argv[4])
struct_jsonl_path = Path(sys.argv[5])
claim_jsonl_path = Path(sys.argv[6])
out_json_path = Path(sys.argv[7])
out_txt_path = Path(sys.argv[8])

checks = []
hard_issues = []
hold_issues = []
final_status = "PASS"

def fail(msg):
    global final_status
    checks.append({"status": "FAIL", "message": msg})
    final_status = "FAIL"

def warn(msg):
    global final_status
    checks.append({"status": "WARN", "message": msg})
    if final_status == "PASS":
        final_status = "WARN"

def ok(msg):
    checks.append({"status": "PASS", "message": msg})

def load_json(path: Path, label: str):
    if not path.exists():
        hard_issues.append(f"MISSING_{label}={path}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        hard_issues.append(f"READ_ERROR_{label}={path}::{e}")
        return None

def load_jsonl(path: Path, label: str):
    rows = []
    if not path.exists():
        hard_issues.append(f"MISSING_{label}={path}")
        return rows
    try:
        with path.open("r", encoding="utf-8") as f:
            for i, line in enumerate(f, start=1):
                s = line.strip()
                if not s:
                    continue
                try:
                    rows.append(json.loads(s))
                except Exception as e:
                    hard_issues.append(f"MALFORMED_{label}_LINE={i}::{e}")
    except Exception as e:
        hard_issues.append(f"READ_ERROR_{label}={path}::{e}")
    return rows

seq_sum = load_json(seq_summary_path, "SEQ_SUMMARY")
stc_sum = load_json(struct_summary_path, "STRUCT_SUMMARY")
clm_sum = load_json(claim_summary_path, "CLAIM_SUMMARY")

seq_rows = load_jsonl(seq_jsonl_path, "SEQ_JSONL")
stc_rows = load_jsonl(struct_jsonl_path, "STRUCT_JSONL")
clm_rows = load_jsonl(claim_jsonl_path, "CLAIM_JSONL")

if hard_issues:
    final_status = "FAIL"

# SUMMARY CHECKS
if seq_sum is not None:
    sequence_total = int(seq_sum.get("sequence_total", 0))
    avg_events = float(seq_sum.get("avg_events_per_sequence", 0) or 0)
    avg_duration = float(seq_sum.get("avg_duration_sec", 0) or 0)
    by_type = seq_sum.get("by_type", {}) or {}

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

if stc_sum is not None:
    structure_total = int(stc_sum.get("structure_total", 0))
    sequence_input_total = int(stc_sum.get("sequence_input_total", 0))
    missing_refs = int(stc_sum.get("missing_event_refs", 0))

    if structure_total != sequence_input_total:
        fail(f"structure_sequence_mismatch={structure_total}!={sequence_input_total}")
    else:
        ok("structure_total_matches_sequence_input")

    if missing_refs > 0:
        warn(f"missing_event_refs_gt_zero={missing_refs}")
    else:
        ok("missing_event_refs_zero")

if clm_sum is not None:
    claim_total = int(clm_sum.get("claim_total", 0))
    by_claim_type = clm_sum.get("by_claim_type", {}) or {}
    abstain_count = int(by_claim_type.get("abstain", 0))
    non_abstain = claim_total - abstain_count

    if claim_total < 1:
        fail("claim_total_invalid")
    else:
        ok(f"claim_total={claim_total}")

    if non_abstain <= 0:
        warn("only_abstain_claims_present")
    else:
        ok(f"non_abstain_claims={non_abstain}")

# ARTIFACT-LEVEL CHECKS
# 1) sequence artifact checks
seq_ids = set()
for i, row in enumerate(seq_rows, start=1):
    sid = row.get("sequence_id")
    team_id = row.get("team_id")
    event_count = row.get("event_count")
    duration = row.get("duration_sec")
    family_chain = row.get("family_chain", [])

    if sid in seq_ids:
        fail(f"duplicate_sequence_id={sid}")
    else:
        seq_ids.add(sid)

    if sid is None:
        fail(f"sequence_missing_id_line={i}")

    if team_id in (None, "", "null"):
        hold_issues.append(f"sequence_unknown_team_line={i}")

    if event_count is None or int(event_count) < 2:
        warn(f"sequence_low_event_count_line={i}")

    if duration is None or float(duration) < 0:
        fail(f"sequence_negative_or_missing_duration_line={i}")

    if not family_chain:
        warn(f"sequence_empty_family_chain_line={i}")

if seq_sum is not None and seq_rows:
    if int(seq_sum.get("sequence_total", -1)) != len(seq_rows):
        fail(f"sequence_summary_count_mismatch={seq_sum.get('sequence_total')}!={len(seq_rows)}")
    else:
        ok("sequence_summary_count_matches_jsonl")

# 2) structure artifact checks
struct_seq_ids = set()
for i, row in enumerate(stc_rows, start=1):
    seq_id = row.get("sequence_id")
    dominant = row.get("dominant_structure")
    chain = row.get("structure_chain", [])
    counts = row.get("structure_counts", {})

    if seq_id is None:
        fail(f"struct_missing_sequence_id_line={i}")
    else:
        struct_seq_ids.add(seq_id)

    if not dominant:
        fail(f"struct_missing_dominant_structure_line={i}")

    if not chain:
        warn(f"struct_empty_structure_chain_line={i}")

    if not counts:
        warn(f"struct_empty_structure_counts_line={i}")

if seq_ids and struct_seq_ids:
    if seq_ids != struct_seq_ids:
        warn("structure_sequence_id_set_differs_from_sequence_jsonl")
    else:
        ok("structure_sequence_id_set_matches_sequence_jsonl")

if stc_sum is not None and stc_rows:
    if int(stc_sum.get("structure_total", -1)) != len(stc_rows):
        fail(f"struct_summary_count_mismatch={stc_sum.get('structure_total')}!={len(stc_rows)}")
    else:
        ok("structure_summary_count_matches_jsonl")

# 3) claim artifact checks
claim_ids = set()
claim_team_ids = set()
for i, row in enumerate(clm_rows, start=1):
    cid = row.get("claim_id")
    team_id = row.get("team_id")
    ctype = row.get("claim_type")
    text = row.get("claim_text")
    abstain = row.get("abstain")

    if cid in claim_ids:
        fail(f"duplicate_claim_id={cid}")
    else:
        claim_ids.add(cid)

    if cid is None:
        fail(f"claim_missing_id_line={i}")

    if not ctype:
        fail(f"claim_missing_type_line={i}")

    if not text:
        warn(f"claim_missing_text_line={i}")

    if team_id in (None, "", "null"):
        warn(f"claim_missing_team_line={i}")
    else:
        claim_team_ids.add(str(team_id))

    if abstain not in (True, False):
        warn(f"claim_abstain_not_bool_line={i}")

if clm_sum is not None and clm_rows:
    if int(clm_sum.get("claim_total", -1)) != len(clm_rows):
        fail(f"claim_summary_count_mismatch={clm_sum.get('claim_total')}!={len(clm_rows)}")
    else:
        ok("claim_summary_count_matches_jsonl")

# HOLD promotion
if final_status != "FAIL" and hold_issues:
    if final_status == "PASS":
        final_status = "WARN"

report = {
    "validation_version": "v0_2",
    "status": final_status,
    "inputs": {
        "sequence_summary": str(seq_summary_path),
        "structure_summary": str(struct_summary_path),
        "claim_summary": str(claim_summary_path),
        "sequence_jsonl": str(seq_jsonl_path),
        "structure_jsonl": str(struct_jsonl_path),
        "claim_jsonl": str(claim_jsonl_path),
    },
    "checks": checks,
    "hard_issues": hard_issues,
    "hold_issues": hold_issues,
}

out_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

txt_lines = []
txt_lines.append("HPFA VALIDATION CORE V0.2")
txt_lines.append("")
txt_lines.append(f"STATUS={final_status}")
txt_lines.append(f"SEQUENCE_SUMMARY={seq_summary_path}")
txt_lines.append(f"STRUCTURE_SUMMARY={struct_summary_path}")
txt_lines.append(f"CLAIM_SUMMARY={claim_summary_path}")
txt_lines.append(f"SEQUENCE_JSONL={seq_jsonl_path}")
txt_lines.append(f"STRUCTURE_JSONL={struct_jsonl_path}")
txt_lines.append(f"CLAIM_JSONL={claim_jsonl_path}")
txt_lines.append("")
txt_lines.append("CHECKS")
for c in checks:
    txt_lines.append(f"{c['status']}\t{c['message']}")
txt_lines.append("")
txt_lines.append("HARD_ISSUES")
if hard_issues:
    txt_lines.extend(hard_issues)
else:
    txt_lines.append("none")
txt_lines.append("")
txt_lines.append("HOLD_ISSUES")
if hold_issues:
    txt_lines.extend(hold_issues)
else:
    txt_lines.append("none")

out_txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
print(out_json_path)
print(out_txt_path)
