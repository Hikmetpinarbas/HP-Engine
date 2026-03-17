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

def zone_family(zone):
    z = str(zone or "").strip().lower()
    if z in ["left_wing", "left_half_space", "left_channel"]:
        return "left_channel"
    if z in ["right_wing", "right_half_space", "right_channel"]:
        return "right_channel"
    if z in ["central_corridor", "zone14", "box", "central_access"]:
        return "central_access"
    if z in ["own_third", "middle_third", "deep_zone"]:
        return "deep_zone"
    return z if z else "unknown_zone"

def mechanism_from_rule(obs, rule):
    conf = min(0.92, float(obs.get("confidence", 0.0)) + float(rule.get("confidence_boost", 0.05)))
    impact = min(0.92, float(obs.get("impact", 0.0)) + float(rule.get("impact_boost", 0.05)))

    return {
        "mechanism_id": f"mech_{uuid.uuid4().hex[:12]}",
        "match_id": obs.get("match_id"),
        "team_id": obs.get("team_id"),
        "claim_stage": "mechanism",
        "phase": obs.get("phase"),
        "zone": obs.get("zone"),
        "macro_zone": zone_family(obs.get("zone")),
        "time_slice": obs.get("time_slice"),
        "game_state": obs.get("game_state"),
        "mechanism_type": rule.get("mechanism_type", "generic_mechanism"),
        "derived_from_observation_ids": [obs.get("observation_id")],
        "supporting_sequence_ids": obs.get("supporting_sequence_ids", []),
        "supporting_pattern_ids": obs.get("supporting_pattern_ids", []),
        "supporting_metric_ids": obs.get("supporting_metric_ids", []),
        "support_score": obs.get("support_score", 0.0),
        "sample_size": obs.get("sample_size", 0),
        "confidence": round(conf, 4),
        "confidence_band": confidence_band(conf),
        "impact": round(impact, 4),
        "text": rule.get("text_template", "Takım ilgili bağlamda belirli bir işleyiş mekanizması gösterdi."),
        "mechanism_hint": rule.get("mechanism_hint"),
        "treatment_hint": rule.get("treatment_hint"),
        "falsifiers": rule.get("falsifiers", []),
        "invalidators": rule.get("invalidators", []),
        "abstain": False,
        "abstention_reason": None
    }

def generate_mechanisms(observations, mechanism_registry_path, thresholds_path):
    registry = read_json(mechanism_registry_path)
    thresholds = read_json(thresholds_path)

    min_obs_support = float(thresholds.get("mechanism_min_support_score", 0.50))
    min_obs_conf = float(thresholds.get("mechanism_min_confidence", 0.55))

    rules = registry.get("mechanisms", {})
    mechanisms = []

    for obs in observations:
        if obs.get("abstain", False):
            continue
        if float(obs.get("support_score", 0.0)) < min_obs_support:
            continue
        if float(obs.get("confidence", 0.0)) < min_obs_conf:
            continue

        obs_type = str(obs.get("observation_type", ""))
        phase = str(obs.get("phase", ""))
        mzone = zone_family(obs.get("zone"))
        matched = False

        candidates = rules.get(obs_type, [])

        for rule in candidates:
            phase_scope = rule.get("phase_scope", [])
            zone_scope = rule.get("zone_scope", [])

            phase_ok = True if not phase_scope else phase in phase_scope
            zone_ok = True if not zone_scope else mzone in zone_scope

            if phase_ok and zone_ok:
                mechanisms.append(mechanism_from_rule(obs, rule))
                matched = True
                break

        if not matched:
            mechanisms.append({
                "mechanism_id": f"mech_{uuid.uuid4().hex[:12]}",
                "match_id": obs.get("match_id"),
                "team_id": obs.get("team_id"),
                "claim_stage": "mechanism",
                "phase": obs.get("phase"),
                "zone": obs.get("zone"),
                "macro_zone": mzone,
                "time_slice": obs.get("time_slice"),
                "game_state": obs.get("game_state"),
                "mechanism_type": "generic_repetition_mechanism",
                "derived_from_observation_ids": [obs.get("observation_id")],
                "supporting_sequence_ids": obs.get("supporting_sequence_ids", []),
                "supporting_pattern_ids": obs.get("supporting_pattern_ids", []),
                "supporting_metric_ids": obs.get("supporting_metric_ids", []),
                "support_score": obs.get("support_score", 0.0),
                "sample_size": obs.get("sample_size", 0),
                "confidence": round(min(0.85, float(obs.get("confidence", 0.0)) + 0.03), 4),
                "confidence_band": confidence_band(min(0.85, float(obs.get("confidence", 0.0)) + 0.03)),
                "impact": round(min(0.85, float(obs.get("impact", 0.0)) + 0.03), 4),
                "text": "Takım ilgili bağlamda tekrar eden bir işleyiş mekanizması gösterdi.",
                "mechanism_hint": "tekrar eden uygulama",
                "treatment_hint": None,
                "falsifiers": [],
                "invalidators": [],
                "abstain": False,
                "abstention_reason": None
            })

    seen = set()
    out = []
    for mech in mechanisms:
        key = (
            mech["team_id"],
            mech["phase"],
            mech["macro_zone"],
            mech["time_slice"],
            mech["game_state"],
            mech["mechanism_type"]
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(mech)

    return out
