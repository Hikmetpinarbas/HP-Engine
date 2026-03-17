#!/data/data/com.termux/files/usr/bin/python3
# -*- coding: utf-8 -*-

import json
import os
import sys
from collections import Counter

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def build_id_set(rows, key):
    out = set()
    for row in rows:
        v = row.get(key)
        if v:
            out.add(v)
    return out

def list_or_empty(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]

def run_validation(
    observations_path,
    mechanisms_path,
    diagnoses_path,
    claims_path,
    intelligence_surface_path,
    rules_path
):
    rules = read_json(rules_path)

    observations = read_jsonl(observations_path)
    mechanisms = read_jsonl(mechanisms_path)
    diagnoses = read_jsonl(diagnoses_path)
    claims = read_jsonl(claims_path)
    intelligence = read_json(intelligence_surface_path)

    observation_ids = build_id_set(observations, "observation_id")
    mechanism_ids = build_id_set(mechanisms, "mechanism_id")
    diagnosis_ids = build_id_set(diagnoses, "diagnosis_id")
    claim_ids = build_id_set(claims, "claim_id")

    checks = []
    errors = []
    warns = []

    def record(name, status, detail, severity="info"):
        checks.append({
            "check_name": name,
            "status": status,
            "severity": severity,
            "detail": detail
        })
        if status == "FAIL":
            errors.append(f"{name}: {detail}")
        elif status == "WARN":
            warns.append(f"{name}: {detail}")

    # 1 observation_metric_link
    obs_missing_metric = []
    for obs in observations:
        mids = list_or_empty(obs.get("supporting_metric_ids"))
        metric_summary = obs.get("metric_evidence_summary")
        if not mids and rules.get("require_observation_metric_ids", True):
            obs_missing_metric.append(obs.get("observation_id"))
        elif rules.get("require_metric_summary", True) and not metric_summary:
            obs_missing_metric.append(obs.get("observation_id"))

    if obs_missing_metric:
        threshold = int(rules.get("max_missing_observation_metric_links_warn", 0))
        if len(obs_missing_metric) > threshold:
            record(
                "observation_metric_link",
                "FAIL",
                f"metric bağı eksik observation sayısı={len(obs_missing_metric)} ids={obs_missing_metric[:10]}",
                "high"
            )
        else:
            record(
                "observation_metric_link",
                "WARN",
                f"sınırlı metric bağı eksiği observation sayısı={len(obs_missing_metric)}",
                "medium"
            )
    else:
        record("observation_metric_link", "PASS", "Tüm observation metric izi taşıyor.")

    # 2 mechanism_observation_link
    broken_mech_obs = []
    for mech in mechanisms:
        derived = list_or_empty(mech.get("derived_from_observation_ids"))
        if not derived:
            broken_mech_obs.append(mech.get("mechanism_id"))
            continue
        for oid in derived:
            if oid not in observation_ids:
                broken_mech_obs.append(mech.get("mechanism_id"))
                break

    if broken_mech_obs:
        record(
            "mechanism_observation_link",
            "FAIL",
            f"observation bağı kopuk mechanism sayısı={len(broken_mech_obs)} ids={broken_mech_obs[:10]}",
            "high"
        )
    else:
        record("mechanism_observation_link", "PASS", "Tüm mechanism observation zincirine bağlı.")

    # 3 diagnosis_mechanism_link
    broken_diag_mech = []
    for diag in diagnoses:
        derived = list_or_empty(diag.get("derived_from_mechanism_ids"))
        if not derived:
            broken_diag_mech.append(diag.get("diagnosis_id"))
            continue
        for mid in derived:
            if mid not in mechanism_ids:
                broken_diag_mech.append(diag.get("diagnosis_id"))
                break

    if broken_diag_mech:
        record(
            "diagnosis_mechanism_link",
            "FAIL",
            f"mechanism bağı kopuk diagnosis sayısı={len(broken_diag_mech)} ids={broken_diag_mech[:10]}",
            "high"
        )
    else:
        record("diagnosis_mechanism_link", "PASS", "Tüm diagnosis mechanism zincirine bağlı.")

    # 4 claim_diagnosis_link
    broken_claim_diag = []
    for cl in claims:
        derived = list_or_empty(cl.get("diagnosis_ids"))
        if not derived:
            broken_claim_diag.append(cl.get("claim_id"))
            continue
        for did in derived:
            if did not in diagnosis_ids:
                broken_claim_diag.append(cl.get("claim_id"))
                break

    if broken_claim_diag:
        record(
            "claim_diagnosis_link",
            "FAIL",
            f"diagnosis bağı kopuk claim sayısı={len(broken_claim_diag)} ids={broken_claim_diag[:10]}",
            "high"
        )
    else:
        record("claim_diagnosis_link", "PASS", "Tüm consolidated claim diagnosis zincirine bağlı.")

    # 5 claim_pattern_link
    claims_missing_patterns = []
    for cl in claims:
        pids = list_or_empty(cl.get("supporting_pattern_ids"))
        if rules.get("require_claim_pattern_link", True) and not pids:
            claims_missing_patterns.append(cl.get("claim_id"))

    if claims_missing_patterns:
        record(
            "claim_pattern_link",
            "FAIL",
            f"pattern bağı olmayan claim sayısı={len(claims_missing_patterns)} ids={claims_missing_patterns[:10]}",
            "high"
        )
    else:
        record("claim_pattern_link", "PASS", "Tüm claim pattern desteği taşıyor.")

    # 6 claim_metric_link
    claims_missing_metrics = []
    for cl in claims:
        mids = list_or_empty(cl.get("supporting_metric_ids"))
        if rules.get("require_claim_metric_link", True) and not mids:
            claims_missing_metrics.append(cl.get("claim_id"))

    metric_missing_fail_threshold = int(rules.get("claim_metric_missing_fail_threshold", 999999))
    if claims_missing_metrics:
        if len(claims_missing_metrics) >= metric_missing_fail_threshold:
            record(
                "claim_metric_link",
                "FAIL",
                f"metric bağı olmayan claim sayısı={len(claims_missing_metrics)} ids={claims_missing_metrics[:10]}",
                "high"
            )
        else:
            record(
                "claim_metric_link",
                "WARN",
                f"metric bağı zayıf claim sayısı={len(claims_missing_metrics)} ids={claims_missing_metrics[:10]}",
                "medium"
            )
    else:
        record("claim_metric_link", "PASS", "Tüm claim metric desteği taşıyor.")

    # 7 claim_evidence_check
    weak_evidence_claims = []
    min_patterns = int(rules.get("claim_min_pattern_count", 1))
    min_sample = int(rules.get("claim_min_total_sample_size", 1))

    for cl in claims:
        pcount = len(list_or_empty(cl.get("supporting_pattern_ids")))
        scount = int(cl.get("total_sample_size", 0))
        if pcount < min_patterns or scount < min_sample:
            weak_evidence_claims.append({
                "claim_id": cl.get("claim_id"),
                "pattern_count": pcount,
                "sample_size": scount
            })

    weak_evidence_limit = int(rules.get("max_weak_evidence_claims_warn", 0))
    if weak_evidence_claims:
        if len(weak_evidence_claims) > weak_evidence_limit:
            record(
                "claim_evidence_check",
                "WARN",
                f"zayıf evidence claim sayısı={len(weak_evidence_claims)} örnek={weak_evidence_claims[:5]}",
                "medium"
            )
        else:
            record(
                "claim_evidence_check",
                "PASS",
                f"sınırlı sayıda zayıf evidence claim var ama tolerans içinde."
            )
    else:
        record("claim_evidence_check", "PASS", "Claim evidence eşiği sağlanıyor.")

    # 8 intelligence_claim_link
    intelligence_supporting = list_or_empty(intelligence.get("supporting_claim_ids"))
    broken_intelligence_links = [cid for cid in intelligence_supporting if cid not in claim_ids]

    if broken_intelligence_links:
        record(
            "intelligence_claim_link",
            "FAIL",
            f"intelligence surface geçersiz claim id taşıyor: {broken_intelligence_links[:10]}",
            "high"
        )
    else:
        record("intelligence_claim_link", "PASS", "Intelligence surface claim id bağı sağlam.")

    # 9 intelligence_supporting_claim_check
    if rules.get("require_intelligence_supporting_claims", True) and not intelligence_supporting:
        record(
            "intelligence_supporting_claim_check",
            "FAIL",
            "intelligence surface supporting_claim_ids boş.",
            "high"
        )
    else:
        record(
            "intelligence_supporting_claim_check",
            "PASS",
            f"intelligence surface supporting claim sayısı={len(intelligence_supporting)}"
        )

    # 10 intelligence_surface_shape_check
    required_surface_fields = list_or_empty(rules.get("required_intelligence_fields"))
    missing_surface_fields = [f for f in required_surface_fields if f not in intelligence]

    if missing_surface_fields:
        record(
            "intelligence_surface_shape_check",
            "FAIL",
            f"intelligence surface eksik alanlar={missing_surface_fields}",
            "high"
        )
    else:
        record(
            "intelligence_surface_shape_check",
            "PASS",
            "Intelligence surface zorunlu alanları taşıyor."
        )

    # Final status
    if errors:
        final_status = "FAIL"
    elif warns:
        final_status = "WARN"
    else:
        final_status = "PASS"

    summary = {
        "status": final_status,
        "check_total": len(checks),
        "pass_total": sum(1 for c in checks if c["status"] == "PASS"),
        "warn_total": sum(1 for c in checks if c["status"] == "WARN"),
        "fail_total": sum(1 for c in checks if c["status"] == "FAIL"),
        "observation_total": len(observations),
        "mechanism_total": len(mechanisms),
        "diagnosis_total": len(diagnoses),
        "claim_total": len(claims),
        "intelligence_supporting_claim_total": len(intelligence_supporting)
    }

    result = {
        "summary": summary,
        "checks": checks,
        "errors": errors,
        "warnings": warns
    }
    return result

def main():
    if len(sys.argv) != 8:
        print(
            "KULLANIM: validation_core_v0_3.py <observations.jsonl> <mechanisms.jsonl> <diagnoses.jsonl> <claims.jsonl> <intelligence.json> <rules.json> <output_dir>",
            file=sys.stderr
        )
        return 1

    observations_path = sys.argv[1]
    mechanisms_path = sys.argv[2]
    diagnoses_path = sys.argv[3]
    claims_path = sys.argv[4]
    intelligence_surface_path = sys.argv[5]
    rules_path = sys.argv[6]
    output_dir = sys.argv[7]

    for p in [observations_path, mechanisms_path, diagnoses_path, claims_path, intelligence_surface_path, rules_path]:
        if not os.path.isfile(p):
            raise FileNotFoundError(f"Dosya bulunamadı: {p}")

    os.makedirs(output_dir, exist_ok=True)

    result = run_validation(
        observations_path=observations_path,
        mechanisms_path=mechanisms_path,
        diagnoses_path=diagnoses_path,
        claims_path=claims_path,
        intelligence_surface_path=intelligence_surface_path,
        rules_path=rules_path
    )

    out_json = os.path.join(output_dir, "validation_v0_3_result.json")
    out_txt = os.path.join(output_dir, "validation_v0_3_result.txt")

    write_json(out_json, result)

    with open(out_txt, "w", encoding="utf-8") as f:
        f.write("HPFA VALIDATION V0.3 RESULT\n")
        f.write("==========================\n\n")
        f.write(f"STATUS: {result['summary']['status']}\n")
        f.write(f"PASS: {result['summary']['pass_total']}\n")
        f.write(f"WARN: {result['summary']['warn_total']}\n")
        f.write(f"FAIL: {result['summary']['fail_total']}\n\n")

        f.write("CHECKS\n")
        f.write("------\n")
        for c in result["checks"]:
            f.write(f"- {c['check_name']} | {c['status']} | {c['detail']}\n")

        if result["warnings"]:
            f.write("\nWARNINGS\n")
            f.write("--------\n")
            for w in result["warnings"]:
                f.write(f"- {w}\n")

        if result["errors"]:
            f.write("\nERRORS\n")
            f.write("------\n")
            for e in result["errors"]:
                f.write(f"- {e}\n")

    print("[OK] validation_v0_3 tamamlandı.")
    print(out_json)
    print(out_txt)
    return 0

if __name__ == "__main__":
    sys.exit(main())
