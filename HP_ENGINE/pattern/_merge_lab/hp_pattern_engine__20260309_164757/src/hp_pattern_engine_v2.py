import json
import sys
import time
from pathlib import Path

if len(sys.argv) < 5:
    print("USAGE: hp_pattern_engine_v2.py <mid> <sequence_json> <graph_json> <out_json>")
    raise SystemExit(1)

MID = sys.argv[1]
SEQ = sys.argv[2]
GRF = sys.argv[3]
OUT = sys.argv[4]

GX = 6
TOP_NODES_N = 6


def block(msg: str):
    print("BLOCK:", msg)
    raise SystemExit(2)


def load_json(path: str):
    p = Path(path)
    if not p.exists():
        block(f"missing_file={path}")
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        block(f"json_load_error={path} err={e}")


def fnum(x):
    if x is None:
        return None
    try:
        return float(x)
    except Exception:
        try:
            s = str(x).strip()
            return float(s) if s != "" else None
        except Exception:
            return None


def ratio(num, den):
    den = den if den else 1
    return num / den


def mean(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return (sum(vals) / len(vals)) if vals else 0.0


def zone_col(z):
    try:
        z = int(z)
    except Exception:
        return None
    if z < 0:
        return None
    return z % GX


def confidence_from_margin(value, threshold, scale=0.20):
    margin = max(value - threshold, 0.0)
    boost = min(margin / scale, 1.0)
    return round(0.55 + 0.40 * boost, 4)


def degraded_confidence_from_gap(value, threshold):
    if threshold <= 0:
        return 0.0
    closeness = max(min(value / threshold, 1.0), 0.0)
    return round(0.35 + 0.20 * closeness, 4)


def add_active(arr, pattern, label, strength, confidence, evidence_count, source_metric_ids, notes=None):
    arr.append({
        "pattern": pattern,
        "label": label,
        "strength": round(float(strength), 4),
        "confidence": round(float(confidence), 4),
        "degraded_flag": False,
        "evidence_count": int(evidence_count),
        "source_metric_ids": list(source_metric_ids),
        "notes": notes or "",
    })


def add_degraded(arr, pattern, label, strength, confidence, evidence_count, source_metric_ids, notes=None):
    arr.append({
        "pattern": pattern,
        "label": label,
        "strength": round(float(strength), 4),
        "confidence": round(float(confidence), 4),
        "degraded_flag": True,
        "evidence_count": int(evidence_count),
        "source_metric_ids": list(source_metric_ids),
        "notes": notes or "",
    })


def main():
    seqd = load_json(SEQ)
    grfd = load_json(GRF)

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

    direct_n = sum(
        1 for s in sequences
        if str(s.get("sequence_type") or "").strip() == "direct_attack"
    )
    sustained_n = sum(
        1 for s in sequences
        if str(s.get("sequence_type") or "").strip() == "sustained_possession"
    )
    shotseq_n = sum(
        1 for s in sequences
        if (fnum(s.get("shots")) or 0.0) > 0
    )

    switch_n = 0
    for s in sequences:
        sc = zone_col(s.get("start_zone"))
        ec = zone_col(s.get("end_zone"))
        passes = int(fnum(s.get("passes")) or 0)
        prog = fnum(s.get("progression_x")) or 0.0
        if sc is None or ec is None:
            continue
        if abs(ec - sc) >= 3 and passes >= 2 and prog > 0:
            switch_n += 1

    direct_rate = round(ratio(direct_n, seq_count), 4)
    sustained_rate = round(ratio(sustained_n, seq_count), 4)
    shotseq_rate = round(ratio(shotseq_n, seq_count), 4)
    switch_rate = round(ratio(switch_n, seq_count), 4)

    top_nodes = nodes[:TOP_NODES_N]
    top_touch = sum((fnum(n.get("touches")) or 0.0) for n in top_nodes)
    all_touch = sum((fnum(n.get("touches")) or 0.0) for n in nodes) or 1.0
    concentration = round(top_touch / all_touch, 4)

    active_patterns = []
    degraded_patterns = []

    if direct_rate > 0.25:
        add_active(
            active_patterns,
            "direct_play_bias",
            "Direct play bias",
            direct_rate,
            confidence_from_margin(direct_rate, 0.25),
            direct_n,
            ["DIRECT_ATTACK_RATE"],
            "direct_attack share above active threshold",
        )
    elif direct_rate >= 0.20:
        add_degraded(
            degraded_patterns,
            "direct_play_bias",
            "Direct play bias",
            direct_rate,
            degraded_confidence_from_gap(direct_rate, 0.25),
            direct_n,
            ["DIRECT_ATTACK_RATE"],
            "near threshold but below activation",
        )

    if sustained_rate > 0.30:
        add_active(
            active_patterns,
            "positional_possession_bias",
            "Positional possession bias",
            sustained_rate,
            confidence_from_margin(sustained_rate, 0.30),
            sustained_n,
            ["SUSTAINED_BUILD_UP_RATE"],
            "sustained_possession share above active threshold",
        )
    elif sustained_rate >= 0.24:
        add_degraded(
            degraded_patterns,
            "positional_possession_bias",
            "Positional possession bias",
            sustained_rate,
            degraded_confidence_from_gap(sustained_rate, 0.30),
            sustained_n,
            ["SUSTAINED_BUILD_UP_RATE"],
            "near threshold but below activation",
        )

    if shotseq_rate > 0.12:
        add_active(
            active_patterns,
            "shot_conversion_sequences",
            "Shot conversion sequences",
            shotseq_rate,
            confidence_from_margin(shotseq_rate, 0.12),
            shotseq_n,
            ["shots_per_sequence"],
            "shot-sequence share above active threshold",
        )
    elif shotseq_rate >= 0.08:
        add_degraded(
            degraded_patterns,
            "shot_conversion_sequences",
            "Shot conversion sequences",
            shotseq_rate,
            degraded_confidence_from_gap(shotseq_rate, 0.12),
            shotseq_n,
            ["shots_per_sequence"],
            "near threshold but below activation",
        )

    if concentration > 0.45:
        add_active(
            active_patterns,
            "channel_concentration_overload",
            "Channel concentration overload",
            concentration,
            confidence_from_margin(concentration, 0.45, scale=0.15),
            int(top_touch),
            ["channel_concentration_proxy"],
            "top node touch share above active threshold",
        )
    elif concentration >= 0.36:
        add_degraded(
            degraded_patterns,
            "channel_concentration_overload",
            "Channel concentration overload",
            concentration,
            degraded_confidence_from_gap(concentration, 0.45),
            int(top_touch),
            ["channel_concentration_proxy"],
            "near threshold but below activation",
        )

    if switch_rate > 0.08:
        add_active(
            active_patterns,
            "switch_attack",
            "Switch attack",
            switch_rate,
            confidence_from_margin(switch_rate, 0.08, scale=0.12),
            switch_n,
            ["SWITCH_ATTACK_RATE"],
            "wide lateral change proxy from sequence zones",
        )
    elif switch_rate >= 0.05:
        add_degraded(
            degraded_patterns,
            "switch_attack",
            "Switch attack",
            switch_rate,
            degraded_confidence_from_gap(switch_rate, 0.08),
            switch_n,
            ["SWITCH_ATTACK_RATE"],
            "near threshold but below activation",
        )

    active_confidences = [p.get("confidence") for p in active_patterns]
    total_pattern_objects = len(active_patterns) + len(degraded_patterns)

    pattern_summary = {
        "active_pattern_count": len(active_patterns),
        "degraded_pattern_count": len(degraded_patterns),
        "avg_pattern_confidence": round(mean(active_confidences), 4),
        "degraded_pattern_rate": round(ratio(len(degraded_patterns), total_pattern_objects), 4),
        "switch_attack_rate": switch_rate,
        "direct_attack_rate": direct_rate,
        "sustained_build_up_rate": sustained_rate,
        "shot_sequence_rate": shotseq_rate,
        "channel_concentration": concentration,
    }

    out = {
        "schema": "HPFA_PATTERN_V2",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {
            "sequence": SEQ,
            "graph": GRF,
        },
        "pattern_summary": pattern_summary,
        "pattern_metrics": {
            "SWITCH_ATTACK_RATE": switch_rate,
            "AVG_PATTERN_CONFIDENCE": round(mean(active_confidences), 4),
            "DEGRADED_PATTERN_RATE": round(ratio(len(degraded_patterns), total_pattern_objects), 4),
        },
        "patterns": active_patterns,
        "degraded_patterns": degraded_patterns,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: wrote", OUT)
    print("OK: active_patterns=", len(active_patterns))
    print("OK: degraded_patterns=", len(degraded_patterns))
    for k, v in pattern_summary.items():
        print(f"SUMMARY::{k}={v}")


if __name__ == "__main__":
    main()
