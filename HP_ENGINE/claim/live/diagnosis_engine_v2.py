#!/data/data/com.termux/files/usr/bin/python3
# -*- coding: utf-8 -*-

import json
import uuid

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def confidence_band(v):
    if v >= 0.80:
        return "high"
    if v >= 0.60:
        return "medium"
    return "low"

def default_falsifiers(mech):
    mech_type = str(mech.get("mechanism_type", ""))
    sample_size = int(mech.get("sample_size", 0))
    falsifiers = []

    if "build_up" in mech_type:
        falsifiers.append("build_up_repetition_drops")
        falsifiers.append("channel_release_pattern_not_repeated")

    if "transition" in mech_type or "launch" in mech_type:
        falsifiers.append("transition_repetition_drops")
        falsifiers.append("deep_regain_launch_not_repeated")

    if "pressing" in mech_type:
        falsifiers.append("pressing_direction_bias_not_repeated")

    if sample_size < 3:
        falsifiers.append("sample_size_too_small")

    return sorted(set(falsifiers))

def default_invalidators(mech):
    mech_type = str(mech.get("mechanism_type", ""))
    invalidators = [
        "score_state_shift",
        "match_context_change"
    ]

    if "transition" in mech_type or "launch" in mech_type:
        invalidators.append("transition_window_closes")

    if "build_up" in mech_type:
        invalidators.append("opponent_pressing_structure_changes")

    if "pressing" in mech_type:
        invalidators.append("opponent_build_up_shape_changes")

    return sorted(set(invalidators))

def merge_list(a, b):
    out = []
    for x in (a or []):
        if x not in out:
            out.append(x)
    for x in (b or []):
        if x not in out:
            out.append(x)
    return out

def generate_diagnoses(mechanisms, diagnosis_registry_path, thresholds_path):
    diagnosis_registry = read_json(diagnosis_registry_path)
    thresholds = read_json(thresholds_path)

    min_mech_support = float(thresholds.get("diagnosis_min_support_score", 0.50))
    min_mech_conf = float(thresholds.get("diagnosis_min_confidence", 0.55))

    rules = diagnosis_registry.get("diagnoses", {})
    diagnoses = []

    for mech in mechanisms:
        if mech.get("abstain", False):
            continue
        if float(mech.get("support_score", 0.0)) < min_mech_support:
            continue
        if float(mech.get("confidence", 0.0)) < min_mech_conf:
            continue

        mech_type = str(mech.get("mechanism_type", ""))
        rule = rules.get(mech_type)
        if not rule:
            continue

        conf = min(0.95, float(mech.get("confidence", 0.0)) + float(rule.get("confidence_boost", 0.05)))
        imp = min(0.95, float(mech.get("impact", 0.0)) + float(rule.get("impact_boost", 0.05)))

        falsifiers = merge_list(rule.get("falsifiers", []), default_falsifiers(mech))
        invalidators = merge_list(rule.get("invalidators", []), default_invalidators(mech))

        diagnoses.append({
            "diagnosis_id": f"diag_{uuid.uuid4().hex[:12]}",
            "match_id": mech.get("match_id"),
            "team_id": mech.get("team_id"),
            "claim_stage": "diagnosis",
            "phase": mech.get("phase"),
            "zone": mech.get("macro_zone", mech.get("zone")),
            "time_slice": mech.get("time_slice"),
            "game_state": mech.get("game_state"),
            "diagnosis_type": rule.get("diagnosis_type", "generic_diagnosis"),
            "derived_from_mechanism_ids": [mech.get("mechanism_id")],
            "supporting_sequence_ids": mech.get("supporting_sequence_ids", []),
            "supporting_pattern_ids": mech.get("supporting_pattern_ids", []),
            "supporting_metric_ids": mech.get("supporting_metric_ids", []),
            "support_score": mech.get("support_score", 0.0),
            "sample_size": mech.get("sample_size", 0),
            "confidence": round(conf, 4),
            "confidence_band": confidence_band(conf),
            "impact": round(imp, 4),
            "mechanism_hint": mech.get("mechanism_hint"),
            "treatment_hint": rule.get("treatment_hint", mech.get("treatment_hint")),
            "text": rule.get("text_template", "Takım ilgili bağlamda anlamlı taktik sinyal gösterdi."),
            "risk_signal": bool(rule.get("risk_signal", False)),
            "stability_signal": bool(rule.get("stability_signal", False)),
            "falsifiers": falsifiers,
            "invalidators": invalidators,
            "abstain": False,
            "abstention_reason": None
        })

    seen = set()
    out = []
    for diag in diagnoses:
        key = (
            diag["team_id"],
            diag["phase"],
            diag["zone"],
            diag["time_slice"],
            diag["game_state"],
            diag["diagnosis_type"]
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(diag)

    return out
