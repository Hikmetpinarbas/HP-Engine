#!/usr/bin/env python3
import json
import sys
import time

def usage(code=0):
    print("USAGE: hp_pattern_engine.py <mid> <sequence_json> <graph_json> <out_json>")
    raise SystemExit(code)

def block(msg):
    print("BLOCK:", msg)
    raise SystemExit(2)

def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        block(f"missing_file={path}")
    except Exception as e:
        block(f"json_load_error={path} err={e}")

def fnum(x, default=0.0):
    try:
        if x is None or x == "":
            return default
        return float(x)
    except Exception:
        return default

def ratio(a, b, default=0.0):
    aa = fnum(a, 0.0)
    bb = fnum(b, 0.0)
    if bb == 0:
        return default
    return aa / bb

def mean(vals):
    vals = [fnum(v, 0.0) for v in vals if v is not None]
    return (sum(vals) / len(vals)) if vals else 0.0

def add_pattern(arr, pattern, label, strength, confidence, evidence_count, source_metric_ids, degraded_flag=False, notes=""):
    arr.append({
        "pattern": pattern,
        "label": label,
        "strength": round(float(strength), 4),
        "confidence": round(float(confidence), 4),
        "degraded_flag": bool(degraded_flag),
        "evidence_count": int(evidence_count),
        "source_metric_ids": list(source_metric_ids),
        "notes": notes or ""
    })

def confidence_from_strength(v):
    if v >= 0.80:
        return 0.92
    if v >= 0.65:
        return 0.84
    if v >= 0.50:
        return 0.76
    if v >= 0.35:
        return 0.66
    return 0.55

def zone_col(z, gx=6):
    try:
        z = int(z)
    except Exception:
        return None
    if z < 0:
        return None
    return z % gx

def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        usage(0)
    if len(argv) < 4:
        usage(1)

    mid, sequence_json, graph_json, out_json = argv[:4]

    seqd = load_json(sequence_json)
    grfd = load_json(graph_json)

    sequences = seqd.get("sequences") or []
    nodes = grfd.get("nodes") or []
    edges = grfd.get("edges") or []

    if not isinstance(sequences, list):
        block("sequence.sequences is not a list")
    if not isinstance(nodes, list):
        block("graph.nodes is not a list")
    if not isinstance(edges, list):
        block("graph.edges is not a list")

    seq_count = len(sequences)
    if seq_count == 0:
        out = {
            "schema": "HPFA_PATTERN_V3",
            "mid": mid,
            "created_at_unix": int(time.time()),
            "inputs": {
                "sequence": sequence_json,
                "graph": graph_json
            },
            "pattern_summary": {
                "active_pattern_count": 0,
                "degraded_pattern_count": 0,
                "avg_pattern_confidence": 0.0,
                "degraded_pattern_rate": 0.0,
                "switch_attack_rate": 0.0,
                "direct_attack_rate": 0.0,
                "sustained_build_up_rate": 0.0,
                "transition_attack_rate": 0.0,
                "shot_sequence_rate": 0.0,
                "channel_concentration": 0.0
            },
            "pattern_metrics": {
                "SWITCH_ATTACK_RATE": 0.0,
                "AVG_PATTERN_CONFIDENCE": 0.0,
                "DEGRADED_PATTERN_RATE": 0.0,
                "DIRECT_ATTACK_RATE": 0.0,
                "SUSTAINED_BUILD_UP_RATE": 0.0,
                "TRANSITION_ATTACK_RATE": 0.0,
                "SHOT_SEQUENCE_RATE": 0.0,
                "CHANNEL_CONCENTRATION": 0.0
            },
            "patterns": [],
            "degraded_patterns": []
        }
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print("OK: wrote", out_json)
        print("OK: active_patterns=", 0)
        print("OK: degraded_patterns=", 0)
        return

    direct_n = sum(1 for s in sequences if s.get("sequence_type") == "direct_attack")
    sustained_n = sum(1 for s in sequences if s.get("sequence_type") == "sustained_possession")
    transition_n = sum(1 for s in sequences if s.get("sequence_type") == "transition_attack")
    shot_n = sum(1 for s in sequences if fnum(s.get("shots"), 0.0) > 0)
    contested_n = sum(1 for s in sequences if s.get("sequence_type") == "contested_phase")

    direct_attack_rate = round(ratio(direct_n, seq_count), 4)
    sustained_build_up_rate = round(ratio(sustained_n, seq_count), 4)
    transition_attack_rate = round(ratio(transition_n, seq_count), 4)
    shot_sequence_rate = round(ratio(shot_n, seq_count), 4)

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

        if sc is not None and ec is not None:
            if ec in (2, 3):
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
        add_pattern(
            patterns,
            "direct_attack_bias",
            "Direct Attack Bias",
            direct_attack_rate,
            confidence_from_strength(direct_attack_rate),
            direct_n,
            ["DIRECT_ATTACK_RATE", "SHOT_SEQUENCE_RATE"]
        )
    elif direct_attack_rate > 0:
        add_pattern(
            degraded_patterns,
            "direct_attack_bias",
            "Direct Attack Bias",
            direct_attack_rate,
            0.52,
            direct_n,
            ["DIRECT_ATTACK_RATE"],
            degraded_flag=True,
            notes="Signal exists but below activation threshold."
        )

    if sustained_build_up_rate >= 0.34:
        add_pattern(
            patterns,
            "sustained_possession_bias",
            "Sustained Possession Bias",
            sustained_build_up_rate,
            confidence_from_strength(sustained_build_up_rate),
            sustained_n,
            ["SUSTAINED_BUILD_UP_RATE"]
        )
    elif sustained_build_up_rate > 0:
        add_pattern(
            degraded_patterns,
            "sustained_possession_bias",
            "Sustained Possession Bias",
            sustained_build_up_rate,
            0.52,
            sustained_n,
            ["SUSTAINED_BUILD_UP_RATE"],
            degraded_flag=True,
            notes="Possession signature present but not dominant."
        )

    if transition_attack_rate >= 0.25:
        add_pattern(
            patterns,
            "transition_attack_bias",
            "Transition Attack Bias",
            transition_attack_rate,
            confidence_from_strength(transition_attack_rate),
            transition_n,
            ["TRANSITION_ATTACK_RATE", "SHOT_SEQUENCE_RATE"]
        )
    elif transition_attack_rate > 0:
        add_pattern(
            degraded_patterns,
            "transition_attack_bias",
            "Transition Attack Bias",
            transition_attack_rate,
            0.54,
            transition_n,
            ["TRANSITION_ATTACK_RATE"],
            degraded_flag=True,
            notes="Transition signature exists but remains partial."
        )

    if central_progression_rate >= 0.50:
        add_pattern(
            patterns,
            "central_progression_bias",
            "Central Progression Bias",
            central_progression_rate,
            confidence_from_strength(central_progression_rate),
            central_progressions,
            ["CHANNEL_CONCENTRATION"]
        )

    if switch_attack_rate >= 0.34:
        add_pattern(
            patterns,
            "switch_tendency",
            "Switch Tendency",
            switch_attack_rate,
            confidence_from_strength(switch_attack_rate),
            switches,
            ["SWITCH_ATTACK_RATE", "CHANNEL_CONCENTRATION"]
        )
    elif switch_attack_rate > 0:
        add_pattern(
            degraded_patterns,
            "switch_tendency",
            "Switch Tendency",
            switch_attack_rate,
            0.50,
            switches,
            ["SWITCH_ATTACK_RATE"],
            degraded_flag=True,
            notes="Switch activity exists but below dominant threshold."
        )

    if shot_sequence_rate >= 0.30:
        add_pattern(
            patterns,
            "shot_pressure_pattern",
            "Shot Pressure Pattern",
            shot_sequence_rate,
            confidence_from_strength(shot_sequence_rate),
            shot_n,
            ["SHOT_SEQUENCE_RATE"]
        )

    if contested_n >= 2:
        add_pattern(
            degraded_patterns,
            "contested_instability",
            "Contested Instability",
            ratio(contested_n, seq_count),
            0.48,
            contested_n,
            ["DEGRADED_PATTERN_RATE"],
            degraded_flag=True,
            notes="High contest load reduces pattern clarity."
        )

    all_conf = [p["confidence"] for p in patterns]
    avg_pattern_confidence = round(mean(all_conf), 4) if all_conf else 0.0
    degraded_pattern_rate = round(ratio(len(degraded_patterns), max(len(patterns) + len(degraded_patterns), 1)), 4)

    out = {
        "schema": "HPFA_PATTERN_V3",
        "mid": mid,
        "created_at_unix": int(time.time()),
        "inputs": {
            "sequence": sequence_json,
            "graph": graph_json
        },
        "pattern_summary": {
            "active_pattern_count": len(patterns),
            "degraded_pattern_count": len(degraded_patterns),
            "avg_pattern_confidence": avg_pattern_confidence,
            "degraded_pattern_rate": degraded_pattern_rate,
            "switch_attack_rate": switch_attack_rate,
            "direct_attack_rate": direct_attack_rate,
            "sustained_build_up_rate": sustained_build_up_rate,
            "transition_attack_rate": transition_attack_rate,
            "shot_sequence_rate": shot_sequence_rate,
            "channel_concentration": channel_concentration
        },
        "pattern_metrics": {
            "SWITCH_ATTACK_RATE": switch_attack_rate,
            "AVG_PATTERN_CONFIDENCE": avg_pattern_confidence,
            "DEGRADED_PATTERN_RATE": degraded_pattern_rate,
            "DIRECT_ATTACK_RATE": direct_attack_rate,
            "SUSTAINED_BUILD_UP_RATE": sustained_build_up_rate,
            "TRANSITION_ATTACK_RATE": transition_attack_rate,
            "SHOT_SEQUENCE_RATE": shot_sequence_rate,
            "CHANNEL_CONCENTRATION": channel_concentration
        },
        "patterns": patterns,
        "degraded_patterns": degraded_patterns
    }

    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: wrote", out_json)
    print("OK: active_patterns=", len(patterns))
    print("OK: degraded_patterns=", len(degraded_patterns))
    print("SUMMARY::active_pattern_count=" + str(len(patterns)))
    print("SUMMARY::degraded_pattern_count=" + str(len(degraded_patterns)))
    print("SUMMARY::avg_pattern_confidence=" + str(avg_pattern_confidence))
    print("SUMMARY::degraded_pattern_rate=" + str(degraded_pattern_rate))
    print("SUMMARY::switch_attack_rate=" + str(switch_attack_rate))
    print("SUMMARY::direct_attack_rate=" + str(direct_attack_rate))
    print("SUMMARY::sustained_build_up_rate=" + str(sustained_build_up_rate))
    print("SUMMARY::transition_attack_rate=" + str(transition_attack_rate))
    print("SUMMARY::shot_sequence_rate=" + str(shot_sequence_rate))
    print("SUMMARY::channel_concentration=" + str(channel_concentration))

if __name__ == "__main__":
    main()
