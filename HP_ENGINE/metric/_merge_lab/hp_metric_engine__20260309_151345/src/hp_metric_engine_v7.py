import json
import sys
import time
from pathlib import Path


if len(sys.argv) < 5:
    print("USAGE: hp_metric_engine_v7.py <mid> <metrics_v6_json> <temporal_metrics_json> <out_json> [registry_json]")
    raise SystemExit(1)

MID = sys.argv[1]
MET6 = sys.argv[2]
TMP = sys.argv[3]
OUT = sys.argv[4]
REG = sys.argv[5] if len(sys.argv) >= 6 else "config/hp_metric_registry_v3.json"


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


def main():
    met6 = load_json(MET6)
    tmp = load_json(TMP)
    regd = load_json(REG)

    base_metrics = met6.get("metrics") or {}
    temporal_metrics = tmp.get("metrics") or {}
    registry = regd.get("metrics") or []

    if not isinstance(base_metrics, dict):
        block("metrics_v6.metrics is not a dict")
    if not isinstance(temporal_metrics, dict):
        block("temporal_metrics.metrics is not a dict")
    if not isinstance(registry, list):
        block("registry.metrics is not a list")

    merged_metrics = {}
    merged_metrics.update(base_metrics)
    merged_metrics.update(temporal_metrics)

    registry_ids = [
        str(x.get("metric_id") or "").strip()
        for x in registry
        if str(x.get("metric_id") or "").strip()
    ]

    ready_now_ids = [rid for rid in registry_ids if rid in merged_metrics]
    deferred_ids = [rid for rid in registry_ids if rid not in merged_metrics]

    out = {
        "schema": "HPFA_METRICS_V7",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {
            "metrics_v6": MET6,
            "temporal_metrics_v1": TMP,
            "registry": REG
        },
        "registry_summary": {
            "registry_metric_count": len(registry_ids),
            "ready_now_metric_count": len(ready_now_ids),
            "deferred_metric_count": len(deferred_ids),
            "ready_now_metric_ids": ready_now_ids,
            "deferred_metric_ids": deferred_ids
        },
        "merge_summary": {
            "base_metric_count": len(base_metrics),
            "temporal_metric_count": len(temporal_metrics),
            "merged_metric_count": len(merged_metrics)
        },
        "metrics": merged_metrics,
        "legacy_metrics": met6.get("legacy_metrics") or {},
        "structure_summary": met6.get("structure_summary") or {},
        "pattern_summary": met6.get("pattern_summary") or {},
        "temporal_summary": tmp.get("summary") or {}
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OUT=" + OUT)
    print("MID=" + MID)
    print("READY_NOW_COUNT=" + str(len(ready_now_ids)))
    print("DEFERRED_COUNT=" + str(len(deferred_ids)))

    for k in [
        "SHOT_SEQUENCE_RATE",
        "CHANNEL_CONCENTRATION",
        "DIRECT_SUSTAINED_DELTA",
        "SEQUENCE_DURATION_STD",
        "PROGRESSION_DISTANCE_STD",
        "EVENT_COUNT_RAW",
        "EVENT_RATE_PER_MIN",
        "ATTACK_RATE_PER_MIN",
        "TURNOVER_PRESSURE_RATE_PER_MIN",
        "TEMPO_PEAK_FREQUENCY_HZ",
        "TEMPO_PEAK_PERIOD_SEC",
        "TEMPO_SPECTRAL_ENTROPY",
        "ATTACK_CLUSTER_INDEX",
        "RHYTHM_STABILITY_INDEX",
        "PHASE_TRANSITION_RATE",
        "TEMPORAL_STATE_ENTROPY"
    ]:
        print(f"METRIC::{k}={merged_metrics.get(k)}")


if __name__ == "__main__":
    main()
