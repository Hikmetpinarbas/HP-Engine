#!/data/data/com.termux/files/usr/bin/python3

import json
import sys
from pathlib import Path
from statistics import mean

ROOT = Path.home() / "hpfa"
GLOBAL = Path.home() / "hp_global_governance"

PATTERN_SCHEMA_PATH = GLOBAL / "schema" / "pattern.schema.json"
REGISTRY_PATH = GLOBAL / "registry_canonical" / "metric_registry.json"
STATE_ONTOLOGY_PATH = GLOBAL / "ontology_runtime" / "states" / "unified_state_ontology_v1.yaml"
INTEL_ONTOLOGY_PATH = GLOBAL / "ontology_runtime" / "intelligence" / "unified_intelligence_ontology_v1.yaml"

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def load_json_optional(path):
    p = Path(path)
    if not p.exists():
        return None
    return load_json(p)

def write_json(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def ratio(a, b):
    if not b:
        return 0.0
    return a / b

def fnum(x, default=0.0):
    try:
        if x is None:
            return default
        return float(x)
    except Exception:
        return default

def zone_col(zone):
    if zone is None:
        return None
    z = str(zone).lower().strip()

    if any(k in z for k in ["left", "sol"]):
        return 1
    if any(k in z for k in ["center", "central", "middle", "merkez"]):
        return 2
    if any(k in z for k in ["right", "sağ", "sag"]):
        return 3

    try:
        v = int(float(z))
        if v < 0:
            return None
        return v
    except Exception:
        return None

def confidence_from_strength(strength):
    s = fnum(strength, 0.0)
    if s <= 0:
        return 0.0
    return round(min(0.95, 0.50 + (s * 0.90)), 4)

def add_pattern(arr, pattern, label, strength, confidence, evidence_count, source_metric_ids, degraded_flag=False, notes=""):
    arr.append({
        "pattern_id": pattern,
        "label": label,
        "strength": round(fnum(strength, 0.0), 4),
        "confidence": round(fnum(confidence, 0.0), 4),
        "evidence_count": int(fnum(evidence_count, 0)),
        "source_metric_ids": list(source_metric_ids),
        "degraded_flag": bool(degraded_flag),
        "notes": notes
    })

def registry_metric_ids(registry):
    if not isinstance(registry, dict):
        return set()
    mids = registry.get("metric_ids") or registry.get("metrics") or {}
    if isinstance(mids, dict):
        return set(mids.keys())
    if isinstance(mids, list):
        return set(str(x) for x in mids)
    return set()

def main(argv):
    if len(argv) < 4:
        print("USAGE: hp_pattern_engine_v3_canonical.py <mid> <sequence_json> <graph_json> <out_json>")
        return 2

    mid, sequence_json, graph_json, out_json = argv[:4]

    sequence_data = load_json(sequence_json)
    graph_data = load_json(graph_json)

    pattern_schema = load_json_optional(PATTERN_SCHEMA_PATH)
    registry = load_json_optional(REGISTRY_PATH)

    sequences = sequence_data if isinstance(sequence_data, list) else sequence_data.get("sequences", [])
    nodes = graph_data.get("nodes", []) if isinstance(graph_data, dict) else []
    edges = graph_data.get("edges", []) if isinstance(graph_data, dict) else []

    seq_count = len(sequences)

    if seq_count == 0:
        result = {
            "schema": "HPFA_PATTERN_CANON_V1",
            "version": "v3_canonical",
            "match_id": mid,
            "canonical_sources": {
                "pattern_schema": str(PATTERN_SCHEMA_PATH),
                "metric_registry": str(REGISTRY_PATH),
                "state_ontology": str(STATE_ONTOLOGY_PATH),
                "intelligence_ontology": str(INTEL_ONTOLOGY_PATH),
            },
            "input_summary": {
                "sequence_count": 0,
                "graph_node_count": len(nodes),
                "graph_edge_count": len(edges),
            },
            "pattern_summary": {
                "active_pattern_count": 0,
                "degraded_pattern_count": 0,
                "avg_pattern_confidence": 0.0,
                "degraded_pattern_rate": 0.0,
            },
            "pattern_metrics": {
                "AVG_PATTERN_CONFIDENCE": 0.0,
                "DEGRADED_PATTERN_RATE": 0.0,
                "SWITCH_ATTACK_RATE": 0.0,
                "CENTRAL_PROGRESSION_RATE": 0.0,
                "CHANNEL_CONCENTRATION": 0.0,
            },
            "patterns": [],
            "degraded_patterns": [],
        }
        write_json(out_json, result)
        print("OK: active_patterns=", 0)
        print("OK: degraded_patterns=", 0)
        return 0

    direct_n = sum(1 for s in sequences if s.get("sequence_type") == "direct_attack")
    sustained_n = sum(1 for s in sequences if s.get("sequence_type") == "sustained_possession")
    transition_n = sum(1 for s in sequences if s.get("sequence_type") == "transition_attack")
    shot_n = sum(1 for s in sequences if fnum(s.get("shots"), 0.0) > 0)
    contested_n = sum(1 for s in sequences if s.get("sequence_type") == "contested_phase")

    direct_attack_rate = round(ratio(direct_n, seq_count), 4)
    sustained_build_up_rate = round(ratio(sustained_n, seq_count), 4)
    transition_attack_rate = round(ratio(transition_n, seq_count), 4)
    shot_sequence_rate = round(ratio(shot_n, seq_count), 4)
    contested_phase_rate = round(ratio(contested_n, seq_count), 4)

    start_cols = []
    end_cols = []
    central_progressions = 0

    for s in sequences:
        sc = zone_col(s.get("start_zone"))
        ec = zone_col(s.get("end_zone"))
        if sc is not None:
            start_cols.append(sc)
        if ec is not None:
            end_cols.append(ec)
        if sc is not None and ec is not None and ec == 2:
            central_progressions += 1

    central_progression_rate = round(ratio(central_progressions, seq_count), 4)

    switches = 0
    for s in sequences:
        sc = zone_col(s.get("start_zone"))
        ec = zone_col(s.get("end_zone"))
        if sc is None or ec is None:
            continue
        if abs(ec - sc) >= 2:
            switches += 1

    switch_attack_rate = round(ratio(switches, seq_count), 4)

    zone_counts = {}
    for c in end_cols:
        zone_counts[c] = zone_counts.get(c, 0) + 1

    max_zone_share = max((ratio(v, len(end_cols)) for v in zone_counts.values()), default=0.0)

    graph_density = 0.0
    if len(nodes) > 1:
        graph_density = min(len(edges) / max(len(nodes) * (len(nodes) - 1), 1), 1.0)

    channel_concentration = round(max(max_zone_share, graph_density), 4)

    patterns = []
    degraded_patterns = []

    if direct_attack_rate >= 0.34:
        add_pattern(patterns, "direct_attack_bias", "Direct Attack Bias", direct_attack_rate,
                    confidence_from_strength(direct_attack_rate), direct_n,
                    ["DIRECT_ATTACK_RATE", "SHOT_SEQUENCE_RATE"])
    elif direct_attack_rate > 0:
        add_pattern(degraded_patterns, "direct_attack_bias", "Direct Attack Bias", direct_attack_rate,
                    0.52, direct_n, ["DIRECT_ATTACK_RATE"], True,
                    "Signal exists but below activation threshold.")

    if sustained_build_up_rate >= 0.34:
        add_pattern(patterns, "sustained_possession_bias", "Sustained Possession Bias", sustained_build_up_rate,
                    confidence_from_strength(sustained_build_up_rate), sustained_n,
                    ["SUSTAINED_BUILD_UP_RATE"])
    elif sustained_build_up_rate > 0:
        add_pattern(degraded_patterns, "sustained_possession_bias", "Sustained Possession Bias", sustained_build_up_rate,
                    0.52, sustained_n, ["SUSTAINED_BUILD_UP_RATE"], True,
                    "Possession signature present but not dominant.")

    if transition_attack_rate >= 0.25:
        add_pattern(patterns, "transition_attack_bias", "Transition Attack Bias", transition_attack_rate,
                    confidence_from_strength(transition_attack_rate), transition_n,
                    ["TRANSITION_ATTACK_RATE", "SHOT_SEQUENCE_RATE"])
    elif transition_attack_rate > 0:
        add_pattern(degraded_patterns, "transition_attack_bias", "Transition Attack Bias", transition_attack_rate,
                    0.54, transition_n, ["TRANSITION_ATTACK_RATE"], True,
                    "Transition signature exists but remains partial.")

    if switch_attack_rate >= 0.18:
        add_pattern(patterns, "switch_attack_pattern", "Switch Attack Pattern", switch_attack_rate,
                    confidence_from_strength(switch_attack_rate), switches,
                    ["SWITCH_ATTACK_RATE", "CHANNEL_CONCENTRATION"])
    elif switch_attack_rate > 0:
        add_pattern(degraded_patterns, "switch_attack_pattern", "Switch Attack Pattern", switch_attack_rate,
                    0.53, switches, ["SWITCH_ATTACK_RATE"], True,
                    "Switch intent exists but below activation threshold.")

    if central_progression_rate >= 0.28:
        add_pattern(patterns, "central_progression_pattern", "Central Progression Pattern", central_progression_rate,
                    confidence_from_strength(central_progression_rate), central_progressions,
                    ["CENTRAL_PROGRESSION_RATE"])
    elif central_progression_rate > 0:
        add_pattern(degraded_patterns, "central_progression_pattern", "Central Progression Pattern", central_progression_rate,
                    0.52, central_progressions, ["CENTRAL_PROGRESSION_RATE"], True,
                    "Central access exists but lacks repeat dominance.")

    if channel_concentration >= 0.45:
        add_pattern(patterns, "channel_concentration_pattern", "Channel Concentration Pattern", channel_concentration,
                    confidence_from_strength(channel_concentration), len(end_cols),
                    ["CHANNEL_CONCENTRATION"])
    elif channel_concentration > 0:
        add_pattern(degraded_patterns, "channel_concentration_pattern", "Channel Concentration Pattern", channel_concentration,
                    0.51, len(end_cols), ["CHANNEL_CONCENTRATION"], True,
                    "Channel concentration visible but not stable enough.")

    if contested_phase_rate >= 0.20:
        add_pattern(patterns, "shot_pressure_pattern", "Shot Pressure Pattern", contested_phase_rate,
                    confidence_from_strength(contested_phase_rate), contested_n,
                    ["CONTESTED_PHASE_RATE", "SHOT_SEQUENCE_RATE"])
    elif contested_phase_rate > 0:
        add_pattern(degraded_patterns, "shot_pressure_pattern", "Shot Pressure Pattern", contested_phase_rate,
                    0.50, contested_n, ["CONTESTED_PHASE_RATE"], True,
                    "High contest load reduces pattern clarity.")

    all_conf = [p["confidence"] for p in patterns]
    avg_pattern_confidence = round(mean(all_conf), 4) if all_conf else 0.0
    degraded_pattern_rate = round(ratio(len(degraded_patterns), max(len(patterns) + len(degraded_patterns), 1)), 4)

    registry_ids = sorted(list(registry_metric_ids(registry)))
    used_metric_ids = sorted(list({
        mid for p in patterns + degraded_patterns for mid in p.get("source_metric_ids", [])
    }))
    missing_metric_ids = sorted([x for x in used_metric_ids if x not in registry_ids]) if registry_ids else []

    result = {
        "schema": "HPFA_PATTERN_CANON_V1",
        "version": "v3_canonical",
        "match_id": mid,
        "canonical_sources": {
            "pattern_schema": str(PATTERN_SCHEMA_PATH),
            "metric_registry": str(REGISTRY_PATH),
            "state_ontology": str(STATE_ONTOLOGY_PATH),
            "intelligence_ontology": str(INTEL_ONTOLOGY_PATH),
        },
        "input_summary": {
            "sequence_count": seq_count,
            "graph_node_count": len(nodes),
            "graph_edge_count": len(edges),
        },
        "pattern_summary": {
            "active_pattern_count": len(patterns),
            "degraded_pattern_count": len(degraded_patterns),
            "avg_pattern_confidence": avg_pattern_confidence,
            "degraded_pattern_rate": degraded_pattern_rate,
        },
        "pattern_metrics": {
            "AVG_PATTERN_CONFIDENCE": avg_pattern_confidence,
            "DEGRADED_PATTERN_RATE": degraded_pattern_rate,
            "SWITCH_ATTACK_RATE": switch_attack_rate,
            "CENTRAL_PROGRESSION_RATE": central_progression_rate,
            "CHANNEL_CONCENTRATION": channel_concentration,
            "DIRECT_ATTACK_RATE": direct_attack_rate,
            "SUSTAINED_BUILD_UP_RATE": sustained_build_up_rate,
            "TRANSITION_ATTACK_RATE": transition_attack_rate,
            "SHOT_SEQUENCE_RATE": shot_sequence_rate,
            "CONTESTED_PHASE_RATE": contested_phase_rate,
        },
        "registry_alignment": {
            "registry_metric_ids_count": len(registry_ids),
            "used_metric_ids": used_metric_ids,
            "missing_metric_ids": missing_metric_ids,
        },
        "patterns": patterns,
        "degraded_patterns": degraded_patterns
    }

    if pattern_schema is not None:
        result["schema_reference_loaded"] = True
    else:
        result["schema_reference_loaded"] = False

    write_json(out_json, result)

    print("OK: active_patterns=", len(patterns))
    print("OK: degraded_patterns=", len(degraded_patterns))
    print("SUMMARY::active_pattern_count=" + str(len(patterns)))
    print("SUMMARY::degraded_pattern_count=" + str(len(degraded_patterns)))
    print("SUMMARY::avg_pattern_confidence=" + str(avg_pattern_confidence))
    print("SUMMARY::degraded_pattern_rate=" + str(degraded_pattern_rate))
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
