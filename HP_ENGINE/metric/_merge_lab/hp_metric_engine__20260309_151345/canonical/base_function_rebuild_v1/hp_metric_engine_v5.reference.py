import json
import sys
import time
from pathlib import Path

if len(sys.argv) < 5:
    print("USAGE: hp_metric_engine_v5.py <mid> <canonical_json> <sequence_json> <out_json> [registry_json] [structure_json] [pattern_json]")
    raise SystemExit(1)

MID = sys.argv[1]
CAN = sys.argv[2]
SEQ = sys.argv[3]
OUT = sys.argv[4]
REG = sys.argv[5] if len(sys.argv) >= 6 else "config/metric_registry_v1.json"
STR = sys.argv[6] if len(sys.argv) >= 7 else ""
PAT = sys.argv[7] if len(sys.argv) >= 8 else ""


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


def load_json_optional(path: str):
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def etype(ev):
    return (
        str(
            ev.get("event_type")
            or ev.get("type")
            or ev.get("action")
            or ""
        )
        .strip()
        .lower()
    )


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


def ratio(num, den):
    den = den if den else 1
    return num / den


def main():
    canon = load_json(CAN)
    seqd = load_json(SEQ)
    regd = load_json(REG)
    strd = load_json_optional(STR)
    patd = load_json_optional(PAT)

    events = canon.get("events") or []
    sequences = seqd.get("sequences") or []
    registry = regd.get("metrics") or []

    if not isinstance(events, list):
        block("canonical.events is not a list")
    if not isinstance(sequences, list):
        block("sequence.sequences is not a list")
    if not isinstance(registry, list):
        block("registry.metrics is not a list")

    total_events = len(events)
    total_sequences = len(sequences)

    passes_total = sum(1 for e in events if etype(e) == "pass")
    shots_total = sum(1 for e in events if etype(e) == "shot")

    seq_durations = [fnum(s.get("duration")) for s in sequences]
    seq_event_counts = [fnum(s.get("event_count")) for s in sequences]
    seq_progressions = [abs(fnum(s.get("progression_x")) or 0.0) for s in sequences]

    avg_sequence_duration = round(mean(seq_durations), 4)
    avg_event_count = round(mean(seq_event_counts), 4)
    avg_progression_distance = round(mean(seq_progressions), 4)

    high_progression_n = sum(
        1 for s in sequences
        if abs(fnum(s.get("progression_x")) or 0.0) >= 20.0
    )
    direct_attack_n = sum(
        1 for s in sequences
        if str(s.get("sequence_type") or "").strip() == "direct_attack"
    )
    sustained_build_up_n = sum(
        1 for s in sequences
        if str(s.get("sequence_type") or "").strip() == "sustained_possession"
    )

    registry_metrics = {
        "SEQUENCE_COUNT": total_sequences,
        "AVG_SEQUENCE_DURATION": avg_sequence_duration,
        "AVG_EVENT_COUNT": avg_event_count,
        "AVG_PROGRESSION_DISTANCE": avg_progression_distance,
        "HIGH_PROGRESSION_RATE": round(ratio(high_progression_n, total_sequences), 4),
        "DIRECT_ATTACK_RATE": round(ratio(direct_attack_n, total_sequences), 4),
        "SUSTAINED_BUILD_UP_RATE": round(ratio(sustained_build_up_n, total_sequences), 4),
    }

    structure_metrics_loaded = []
    if isinstance(strd, dict):
        sm = strd.get("metrics") or {}
        for k in [
            "DEEP_BUILD_UP_RATE",
            "BOX_ENTRY_PROFILE_RATE",
            "CENTRAL_PROGRESSION_STRUCTURE_RATE",
        ]:
            if isinstance(sm.get(k), (int, float)):
                registry_metrics[k] = round(float(sm.get(k)), 4)
                structure_metrics_loaded.append(k)

    pattern_metrics_loaded = []
    if isinstance(patd, dict):
        ps = patd.get("pattern_summary") or {}
        pm = patd.get("pattern_metrics") or {}

        if isinstance(pm.get("SWITCH_ATTACK_RATE"), (int, float)):
            registry_metrics["SWITCH_ATTACK_RATE"] = round(float(pm.get("SWITCH_ATTACK_RATE")), 4)
            pattern_metrics_loaded.append("SWITCH_ATTACK_RATE")
        elif isinstance(ps.get("switch_attack_rate"), (int, float)):
            registry_metrics["SWITCH_ATTACK_RATE"] = round(float(ps.get("switch_attack_rate")), 4)
            pattern_metrics_loaded.append("SWITCH_ATTACK_RATE")

        if isinstance(pm.get("AVG_PATTERN_CONFIDENCE"), (int, float)):
            registry_metrics["AVG_PATTERN_CONFIDENCE"] = round(float(pm.get("AVG_PATTERN_CONFIDENCE")), 4)
            pattern_metrics_loaded.append("AVG_PATTERN_CONFIDENCE")
        elif isinstance(ps.get("avg_pattern_confidence"), (int, float)):
            registry_metrics["AVG_PATTERN_CONFIDENCE"] = round(float(ps.get("avg_pattern_confidence")), 4)
            pattern_metrics_loaded.append("AVG_PATTERN_CONFIDENCE")

        if isinstance(pm.get("DEGRADED_PATTERN_RATE"), (int, float)):
            registry_metrics["DEGRADED_PATTERN_RATE"] = round(float(pm.get("DEGRADED_PATTERN_RATE")), 4)
            pattern_metrics_loaded.append("DEGRADED_PATTERN_RATE")
        elif isinstance(ps.get("degraded_pattern_rate"), (int, float)):
            registry_metrics["DEGRADED_PATTERN_RATE"] = round(float(ps.get("degraded_pattern_rate")), 4)
            pattern_metrics_loaded.append("DEGRADED_PATTERN_RATE")

    legacy_metrics = {
        "events_total": total_events,
        "sequences_total": total_sequences,
        "passes_total": passes_total,
        "shots_total": shots_total,
        "avg_sequence_duration": round(avg_sequence_duration, 3),
        "avg_sequence_progression_x": round(avg_progression_distance, 3),
        "direct_attack_sequence_rate": round(ratio(direct_attack_n, total_sequences), 4),
        "sustained_possession_sequence_rate": round(ratio(sustained_build_up_n, total_sequences), 4),
        "shots_per_sequence": round(ratio(shots_total, total_sequences), 4),
        "passes_per_sequence": round(ratio(passes_total, total_sequences), 4),
    }

    registry_ids = [str(m.get("metric_id") or "").strip() for m in registry if str(m.get("metric_id") or "").strip()]
    ready_now_ids = [rid for rid in registry_ids if rid in registry_metrics]
    deferred_ids = [rid for rid in registry_ids if rid not in registry_metrics]

    out = {
        "schema": "HPFA_METRICS_V5",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {
            "canonical": CAN,
            "sequence": SEQ,
            "registry": REG,
            "structure": STR if structure_metrics_loaded else None,
            "pattern": PAT if pattern_metrics_loaded else None,
        },
        "registry_summary": {
            "registry_metric_count": len(registry_ids),
            "ready_now_metric_count": len(ready_now_ids),
            "deferred_metric_count": len(deferred_ids),
            "ready_now_metric_ids": ready_now_ids,
            "deferred_metric_ids": deferred_ids,
        },
        "structure_summary": {
            "structure_metric_count": len(structure_metrics_loaded),
            "structure_metric_ids": structure_metrics_loaded,
            "proxy_only": True if structure_metrics_loaded else False,
        },
        "pattern_summary": {
            "pattern_metric_count": len(pattern_metrics_loaded),
            "pattern_metric_ids": pattern_metrics_loaded,
        },
        "metric_counts": {
            "events_total": total_events,
            "sequences_total": total_sequences,
            "direct_attack_n": direct_attack_n,
            "sustained_build_up_n": sustained_build_up_n,
            "high_progression_n": high_progression_n,
            "passes_total": passes_total,
            "shots_total": shots_total,
        },
        "metrics": registry_metrics,
        "legacy_metrics": legacy_metrics,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: wrote", OUT)
    print("OK: registry_ready_now=", len(ready_now_ids))
    print("OK: registry_deferred=", len(deferred_ids))
    print("OK: structure_metric_count=", len(structure_metrics_loaded))
    print("OK: pattern_metric_count=", len(pattern_metrics_loaded))
    for k in [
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
    ]:
        if k in registry_metrics:
            print(f"METRIC::{k}={registry_metrics.get(k)}")


if __name__ == "__main__":
    main()
