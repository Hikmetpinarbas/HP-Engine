#!/data/data/com.termux/files/usr/bin/python3
# -*- coding: utf-8 -*-

import argparse
import json
import os
import sys

from observation_engine_v2 import generate_observations
from mechanism_engine_v2 import generate_mechanisms
from diagnosis_engine_v2 import generate_diagnoses
from claim_consolidation_engine_v2 import consolidate_claims

def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

def ensure_file(path, label):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{label} bulunamadı: {path}")

def main():
    parser = argparse.ArgumentParser(description="HPFA Claim Runtime v2.1 Mechanism Bridge")
    parser.add_argument("--sequences", required=True)
    parser.add_argument("--patterns", required=True)
    parser.add_argument("--metrics-base", required=True)
    parser.add_argument("--metrics-team", required=True)
    parser.add_argument("--metrics-context", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--match-id", default="")
    parser.add_argument("--team-id", default="")
    parser.add_argument("--observation-registry", default="HP_ENGINE/claim/registry/observation_registry_v2.json")
    parser.add_argument("--mechanism-registry", default="HP_ENGINE/claim/registry/mechanism_registry_v2.json")
    parser.add_argument("--diagnosis-registry", default="HP_ENGINE/claim/registry/diagnosis_registry_v2.json")
    parser.add_argument("--thresholds", default="HP_ENGINE/claim/registry/claim_thresholds_v2.json")
    parser.add_argument("--consolidation-rules", default="HP_ENGINE/claim/registry/claim_consolidation_rules_v2.json")
    args = parser.parse_args()

    ensure_file(args.sequences, "sequences")
    ensure_file(args.patterns, "patterns")
    ensure_file(args.metrics_base, "metrics_base")
    ensure_file(args.metrics_team, "metrics_team")
    ensure_file(args.metrics_context, "metrics_context")
    ensure_file(args.observation_registry, "observation_registry")
    ensure_file(args.mechanism_registry, "mechanism_registry")
    ensure_file(args.diagnosis_registry, "diagnosis_registry")
    ensure_file(args.thresholds, "thresholds")
    ensure_file(args.consolidation_rules, "consolidation_rules")

    os.makedirs(args.output_dir, exist_ok=True)

    observations = generate_observations(
        sequences_path=args.sequences,
        patterns_path=args.patterns,
        metrics_base_path=args.metrics_base,
        metrics_team_path=args.metrics_team,
        metrics_context_path=args.metrics_context,
        observation_registry_path=args.observation_registry,
        thresholds_path=args.thresholds,
        match_id_override=args.match_id or None,
        team_id_override=args.team_id or None
    )

    mechanisms = generate_mechanisms(
        observations=observations,
        mechanism_registry_path=args.mechanism_registry,
        thresholds_path=args.thresholds
    )

    diagnoses = generate_diagnoses(
        mechanisms=mechanisms,
        diagnosis_registry_path=args.diagnosis_registry,
        thresholds_path=args.thresholds
    )

    consolidated_claims, summary, report_surface = consolidate_claims(
        observations=observations,
        diagnoses=diagnoses,
        consolidation_rules_path=args.consolidation_rules
    )

    write_jsonl(os.path.join(args.output_dir, "observations_v2.jsonl"), observations)
    write_jsonl(os.path.join(args.output_dir, "mechanisms_v2.jsonl"), mechanisms)
    write_jsonl(os.path.join(args.output_dir, "diagnoses_v2.jsonl"), diagnoses)
    write_jsonl(os.path.join(args.output_dir, "claims_v2_consolidated.jsonl"), consolidated_claims)
    write_json(os.path.join(args.output_dir, "claims_v2_summary.json"), summary)
    write_json(os.path.join(args.output_dir, "claims_v2_report_surface.json"), report_surface)

    print("[OK] Claim Runtime v2.1 tamamlandı.")
    print(os.path.join(args.output_dir, "observations_v2.jsonl"))
    print(os.path.join(args.output_dir, "mechanisms_v2.jsonl"))
    print(os.path.join(args.output_dir, "diagnoses_v2.jsonl"))
    print(os.path.join(args.output_dir, "claims_v2_consolidated.jsonl"))
    print(os.path.join(args.output_dir, "claims_v2_summary.json"))
    print(os.path.join(args.output_dir, "claims_v2_report_surface.json"))
    return 0

if __name__ == "__main__":
    sys.exit(main())
