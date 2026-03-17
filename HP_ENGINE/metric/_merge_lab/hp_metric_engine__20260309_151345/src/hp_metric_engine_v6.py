import json
import math
import sys
import time
from pathlib import Path

if len(sys.argv) < 7:
    print("USAGE: hp_metric_engine_v6.py <mid> <canonical_json> <sequence_json> <pattern_json> <metrics_v5_json> <out_json> [registry_json]")
    raise SystemExit(1)

MID = sys.argv[1]
CAN = sys.argv[2]
SEQ = sys.argv[3]
PAT = sys.argv[4]
MET5 = sys.argv[5]
OUT = sys.argv[6]
REG = sys.argv[7] if len(sys.argv) >= 8 else "config/hp_metric_registry_v2.json"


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


def mean(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return (sum(vals) / len(vals)) if vals else 0.0


def pstdev(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return 0.0
    m = sum(vals) / len(vals)
    return math.sqrt(sum((v - m) ** 2 for v in vals) / len(vals))


def ratio(num, den):
    if not den:
        return 0.0
    return num / den


def main():
    canon = load_json(CAN)
    seqd = load_json(SEQ)
    patd = load_json(PAT)
    met5 = load_json(MET5)
    regd = load_json(REG)

    events = canon.get("events") or []
    sequences = seqd.get("sequences") or []
    pattern_summary = patd.get("pattern_summary") or {}
    pattern_metrics = patd.get("pattern_metrics") or {}
    registry = regd.get("metrics") or []

    if not isinstance(events, list):
        block("canonical.events is not a list")
    if not isinstance(sequences, list):
        block("sequence.sequences is not a list")
    if not isinstance(registry, list):
        block("registry.metrics is not a list")

    v5_metrics = (met5.get("metrics") or {}).copy()
    if not isinstance(v5_metrics, dict):
        block("metrics_v5.metrics is not a dict")

    seq_durations = [fnum(s.get("duration")) for s in sequences]
    seq_progressions = [abs(fnum(s.get("progression_x")) or 0.0) for s in sequences]
    total_sequences = len(sequences)
    total_events = len(events)

    shot_sequence_n = sum(
        1 for s in sequences
        if (fnum(s.get("shots")) or 0.0) > 0
    )
    shot_sequence_rate = round(ratio(shot_sequence_n, total_sequences), 4)

    channel_concentration = None
    if isinstance(pattern_metrics.get("CHANNEL_CONCENTRATION"), (int, float)):
        channel_concentration = round(float(pattern_metrics.get("CHANNEL_CONCENTRATION")), 4)
    elif isinstance(pattern_summary.get("channel_concentration"), (int, float)):
        channel_concentration = round(float(pattern_summary.get("channel_concentration")), 4)

    direct_attack_rate = fnum(v5_metrics.get("DIRECT_ATTACK_RATE")) or 0.0
    sustained_build_up_rate = fnum(v5_metrics.get("SUSTAINED_BUILD_UP_RATE")) or 0.0
    direct_sustained_delta = round(direct_attack_rate - sustained_build_up_rate, 4)

    sequence_duration_std = round(pstdev(seq_durations), 4)
    progression_distance_std = round(pstdev(seq_progressions), 4)
    event_count_raw = int(total_events)

    v6_metrics = dict(v5_metrics)
    v6_metrics["SHOT_SEQUENCE_RATE"] = shot_sequence_rate
    if channel_concentration is not None:
        v6_metrics["CHANNEL_CONCENTRATION"] = channel_concentration
    v6_metrics["DIRECT_SUSTAINED_DELTA"] = direct_sustained_delta
    v6_metrics["SEQUENCE_DURATION_STD"] = sequence_duration_std
    v6_metrics["PROGRESSION_DISTANCE_STD"] = progression_distance_std
    v6_metrics["EVENT_COUNT_RAW"] = event_count_raw

    registry_ids = [
        str(x.get("metric_id") or "").strip()
        for x in registry
        if str(x.get("metric_id") or "").strip()
    ]
    ready_now_ids = [rid for rid in registry_ids if rid in v6_metrics]
    deferred_ids = [rid for rid in registry_ids if rid not in v6_metrics]

    out = {
        "schema": "HPFA_METRICS_V6",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {
            "canonical": CAN,
            "sequence": SEQ,
            "pattern": PAT,
            "metrics_v5": MET5,
            "registry": REG,
        },
        "registry_summary": {
            "registry_metric_count": len(registry_ids),
            "ready_now_metric_count": len(ready_now_ids),
            "deferred_metric_count": len(deferred_ids),
            "ready_now_metric_ids": ready_now_ids,
            "deferred_metric_ids": deferred_ids,
        },
        "upgraded_from": {
            "source_schema": met5.get("schema"),
            "new_metric_ids": [
                "SHOT_SEQUENCE_RATE",
                "CHANNEL_CONCENTRATION" if channel_concentration is not None else None,
                "DIRECT_SUSTAINED_DELTA",
                "SEQUENCE_DURATION_STD",
                "PROGRESSION_DISTANCE_STD",
                "EVENT_COUNT_RAW",
            ],
        },
        "metrics": v6_metrics,
        "legacy_metrics": met5.get("legacy_metrics") or {},
    }

    out["upgraded_from"]["new_metric_ids"] = [
        x for x in out["upgraded_from"]["new_metric_ids"] if x
    ]

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OUT=" + OUT)
    print("MID=" + MID)
    print("READY_NOW_COUNT=" + str(len(ready_now_ids)))
    print("DEFERRED_COUNT=" + str(len(deferred_ids)))

    ordered = [
        "SEQUENCE_COUNT",
        "AVG_SEQUENCE_DURATION",
        "AVG_EVENT_COUNT",
        "AVG_PROGRESSION_DISTANCE",
        "HIGH_PROGRESSION_RATE",
        "DIRECT_ATTACK_RATE",
        "SUSTAINED_BUILD_UP_RATE",
        "DEEP_BUILD_UP_RATE",
        "BOX_ENTRY_PROFILE_RATE",
        "CENTRAL_PROGRESSION_STRUCTURE_RATE",
        "SWITCH_ATTACK_RATE",
        "AVG_PATTERN_CONFIDENCE",
        "DEGRADED_PATTERN_RATE",
        "SHOT_SEQUENCE_RATE",
        "CHANNEL_CONCENTRATION",
        "DIRECT_SUSTAINED_DELTA",
        "SEQUENCE_DURATION_STD",
        "PROGRESSION_DISTANCE_STD",
        "EVENT_COUNT_RAW",
    ]
    for k in ordered:
        print(f"METRIC::{k}={v6_metrics.get(k)}")


if __name__ == "__main__":
    main()
