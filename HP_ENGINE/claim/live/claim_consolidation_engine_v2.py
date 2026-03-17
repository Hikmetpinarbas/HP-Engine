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

def impact_band(v):
    if v >= 0.75:
        return "high"
    if v >= 0.45:
        return "medium"
    return "low"

def macro_zone(zone):
    z = str(zone or "unknown_zone").strip().lower()
    if z in ["left_wing", "left_half_space"]:
        return "left_channel"
    if z in ["right_wing", "right_half_space"]:
        return "right_channel"
    if z in ["central_corridor", "zone14", "box"]:
        return "central_access"
    if z in ["own_third", "middle_third"]:
        return "deep_zone"
    if z in ["final_third"]:
        return "attacking_zone"
    return z if z else "unknown_zone"

def consolidate_claims(observations, diagnoses, consolidation_rules_path):
    rules = read_json(consolidation_rules_path)
    top_n_surface = int(rules.get("report_surface_top_n", 6))
    max_final_claims = int(rules.get("max_final_claims", 6))
    contradiction_pairs = rules.get("contradiction_pairs", [])

    grouped = {}

    for diag in diagnoses:
        mz = macro_zone(diag.get("zone"))
        key = (
            str(diag.get("team_id")),
            str(diag.get("phase")),
            str(mz),
            str(diag.get("time_slice")),
            str(diag.get("game_state")),
            str(diag.get("diagnosis_type"))
        )
        bucket = grouped.setdefault(key, {
            "team_id": diag.get("team_id"),
            "match_id": diag.get("match_id"),
            "phase": diag.get("phase"),
            "macro_zone": mz,
            "time_slice": diag.get("time_slice"),
            "game_state": diag.get("game_state"),
            "claim_family": diag.get("diagnosis_type"),
            "diagnosis_ids": [],
            "observation_ids": [],
            "supporting_sequence_ids": [],
            "supporting_pattern_ids": [],
            "supporting_metric_ids": [],
            "micro_zones": [],
            "mechanism_hints": [],
            "treatment_hints": [],
            "confidences": [],
            "impacts": [],
            "sample_sizes": [],
            "texts": []
        })

        bucket["diagnosis_ids"].append(diag.get("diagnosis_id"))
        bucket["observation_ids"].extend(diag.get("derived_from_observation_ids", []))
        bucket["supporting_sequence_ids"].extend(diag.get("supporting_sequence_ids", []))
        bucket["supporting_pattern_ids"].extend(diag.get("supporting_pattern_ids", []))
        bucket["supporting_metric_ids"].extend(diag.get("supporting_metric_ids", []))
        bucket["micro_zones"].append(diag.get("zone"))
        if diag.get("mechanism_hint"):
            bucket["mechanism_hints"].append(diag.get("mechanism_hint"))
        if diag.get("treatment_hint"):
            bucket["treatment_hints"].append(diag.get("treatment_hint"))
        bucket["confidences"].append(float(diag.get("confidence", 0.0)))
        bucket["impacts"].append(float(diag.get("impact", 0.0)))
        bucket["sample_sizes"].append(int(diag.get("sample_size", 0)))
        bucket["texts"].append(str(diag.get("text", "")))

    consolidated = []

    for _, bucket in grouped.items():
        avg_conf = sum(bucket["confidences"]) / max(len(bucket["confidences"]), 1)
        avg_imp = sum(bucket["impacts"]) / max(len(bucket["impacts"]), 1)
        total_sample = sum(bucket["sample_sizes"])
        evidence_scale = min(0.10, len(set(bucket["supporting_pattern_ids"])) * 0.005)

        final_conf = min(0.92, avg_conf + evidence_scale)
        final_imp = min(0.92, avg_imp + evidence_scale)

        mz = bucket["macro_zone"]
        phase = bucket["phase"]
        family = bucket["claim_family"]

        if family == "build_up_structural_signal":
            text = f"Takım {phase} fazında {mz} üzerinden tekrar eden kurulum sinyali gösterdi."
        elif family == "transition_attack_tendency":
            text = f"Takım {phase} bağlamında {mz} üzerinden tekrar eden geçiş hücumu sinyali gösterdi."
        elif family == "progression_route_signal":
            text = f"Takım {phase} fazında {mz} üzerinden ilerleme rotası sinyali gösterdi."
        elif family == "pressing_bias_signal":
            text = f"Takım {phase} bağlamında {mz} bölgesinde baskı yönelimi sinyali verdi."
        else:
            text = f"Takım {phase} bağlamında {mz} üzerinden anlamlı taktik sinyal gösterdi."

        if bucket["mechanism_hints"]:
            text += " Mekanizma ipucu: " + ", ".join(sorted(set(bucket["mechanism_hints"]))) + "."
        if bucket["treatment_hints"]:
            text += " Treatment ipucu: " + ", ".join(sorted(set(bucket["treatment_hints"]))) + "."

        consolidated.append({
            "claim_id": f"cl_{uuid.uuid4().hex[:12]}",
            "match_id": bucket["match_id"],
            "team_id": bucket["team_id"],
            "phase": phase,
            "zone": mz,
            "micro_zones": sorted(set([z for z in bucket["micro_zones"] if z])),
            "time_slice": bucket["time_slice"],
            "game_state": bucket["game_state"],
            "claim_family": family,
            "observation_ids": sorted(set(bucket["observation_ids"])),
            "diagnosis_ids": sorted(set(bucket["diagnosis_ids"])),
            "supporting_sequence_ids": sorted(set(bucket["supporting_sequence_ids"])),
            "supporting_pattern_ids": sorted(set(bucket["supporting_pattern_ids"])),
            "supporting_metric_ids": sorted(set(bucket["supporting_metric_ids"])),
            "mechanism_hints": sorted(set(bucket["mechanism_hints"])),
            "treatment_hints": sorted(set(bucket["treatment_hints"])),
            "confidence": round(final_conf, 4),
            "confidence_band": confidence_band(final_conf),
            "impact": round(final_imp, 4),
            "impact_band": impact_band(final_imp),
            "report_priority": 1 if final_imp >= 0.68 else 2 if final_imp >= 0.52 else 3,
            "total_sample_size": total_sample,
            "text": text,
            "abstain": False,
            "abstention_reason": None
        })

    consolidated = sorted(
        consolidated,
        key=lambda x: (
            x["report_priority"],
            -x["impact"],
            -x["confidence"],
            -x["total_sample_size"]
        )
    )

    suppressed_items = []
    if len(consolidated) > max_final_claims:
        for item in consolidated[max_final_claims:]:
            suppressed_items.append({
                "type": "final_claim_suppressed",
                "claim_id": item.get("claim_id"),
                "claim_family": item.get("claim_family"),
                "phase": item.get("phase"),
                "zone": item.get("zone"),
                "reason": "max_final_claims_exceeded"
            })
        consolidated = consolidated[:max_final_claims]

    contradiction_notes = []
    by_context = {}
    for cl in consolidated:
        ckey = (
            str(cl.get("team_id")),
            str(cl.get("phase")),
            str(cl.get("zone")),
            str(cl.get("time_slice")),
            str(cl.get("game_state"))
        )
        by_context.setdefault(ckey, []).append(cl)

    for _, items in by_context.items():
        families = {str(x.get("claim_family")) for x in items}
        for a, b in contradiction_pairs:
            if a in families and b in families:
                contradiction_notes.append(f"context_conflict:{a}<->{b}")

    summary = {
        "observation_total": len(observations),
        "diagnosis_total": len(diagnoses),
        "consolidated_claim_total": len(consolidated),
        "suppressed_total": len(suppressed_items),
        "contradiction_note_total": len(contradiction_notes)
    }

    report_surface = {
        "top_observations": sorted(
            observations,
            key=lambda x: (
                float(x.get("impact", 0.0)),
                float(x.get("confidence", 0.0)),
                int(x.get("sample_size", 0))
            ),
            reverse=True
        )[:top_n_surface],
        "top_diagnoses": sorted(
            diagnoses,
            key=lambda x: (
                float(x.get("impact", 0.0)),
                float(x.get("confidence", 0.0)),
                int(x.get("sample_size", 0))
            ),
            reverse=True
        )[:top_n_surface],
        "top_consolidated_claims": consolidated[:top_n_surface],
        "suppressed_items": suppressed_items[:top_n_surface],
        "contradiction_notes": contradiction_notes,
        "confidence_impact_balance": {
            "avg_consolidated_confidence": round(sum(float(x.get("confidence", 0.0)) for x in consolidated) / max(len(consolidated), 1), 4) if consolidated else 0.0,
            "avg_consolidated_impact": round(sum(float(x.get("impact", 0.0)) for x in consolidated) / max(len(consolidated), 1), 4) if consolidated else 0.0
        }
    }

    return consolidated, summary, report_surface
