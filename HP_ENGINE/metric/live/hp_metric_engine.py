#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
HP Metric Engine - Canonical Merge Skeleton

Purpose
-------
Canonical superset metric stack for hp_metric_engine_v2..v7 family.

Design
------
This file intentionally separates three phases:

1) Base Metrics Layer
   - canonical + sequence inputs
   - registry-aware primitive metrics
   - optional structure/pattern enrichments

2) Composite Metrics Layer
   - derived metrics built from prior metric outputs
   - composite aggregation / dispersion / derived summaries

3) Fusion Metrics Layer
   - merges composite metrics with temporal metrics
   - final enriched metric payload

Safety
------
- This file is created only inside merge lab.
- It is NOT bound to active motor scripts.
- No production path should reference this file yet.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------
# IO HELPERS
# ---------------------------------------------------------------------

def load_json(path: str | Path) -> Any:
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_json_optional(path: Optional[str | Path]) -> Any:
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str | Path, payload: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------
# PRIMITIVE HELPERS
# ---------------------------------------------------------------------

def block(title: str) -> str:
    return f"[HP_METRIC] {title}"


def etype(event: Dict[str, Any]) -> str:
    return str(event.get("type") or event.get("event_type") or "").strip().lower()


def fnum(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def mean(values: List[float]) -> float:
    clean = [fnum(v) for v in values if v is not None]
    return sum(clean) / len(clean) if clean else 0.0


def ratio(a: Any, b: Any, default: float = 0.0) -> float:
    aa = fnum(a)
    bb = fnum(b)
    if bb == 0:
        return default
    return aa / bb


def pstdev(values: List[float]) -> float:
    clean = [fnum(v) for v in values if v is not None]
    if len(clean) < 2:
        return 0.0
    return statistics.pstdev(clean)


# ---------------------------------------------------------------------
# BASE METRICS LAYER  (v3-v5 consolidation)
# ---------------------------------------------------------------------

def extract_base_metrics(
    mid: str,
    canonical_json: str | Path,
    sequence_json: str | Path,
    registry_json: Optional[str | Path] = None,
    structure_json: Optional[str | Path] = None,
    pattern_json: Optional[str | Path] = None,
) -> Dict[str, Any]:
    canonical = load_json(canonical_json)
    sequence = load_json(sequence_json)
    registry = load_json_optional(registry_json)
    structure = load_json_optional(structure_json)
    pattern = load_json_optional(pattern_json)

    events = canonical if isinstance(canonical, list) else canonical.get("events", [])
    sequences = sequence if isinstance(sequence, list) else sequence.get("sequences", [])

    total_events = len(events)
    total_sequences = len(sequences)

    sequence_durations: List[float] = []
    high_progression_n = 0
    direct_attack_n = 0
    sustained_build_up_n = 0

    for seq in sequences:
        if not isinstance(seq, dict):
            continue
        sequence_durations.append(fnum(seq.get("duration"), 0.0))

        prog = fnum(seq.get("progression"), 0.0)
        if prog >= 1:
            high_progression_n += 1

        style = str(seq.get("style") or "").strip().lower()
        if style == "direct_attack":
            direct_attack_n += 1
        if style == "sustained_build_up":
            sustained_build_up_n += 1

    registry_metric_ids: List[str] = []
    if isinstance(registry, dict):
        registry_metric_ids = list((registry.get("metric_ids") or registry.get("metrics") or {}).keys())             if isinstance((registry.get("metric_ids") or registry.get("metrics") or {}), dict)             else list(registry.get("metric_ids") or [])

    registry_metrics: Dict[str, float] = {
        "SEQUENCE_COUNT": round(float(total_sequences), 4),
        "AVG_SEQUENCE_DURATION": round(mean(sequence_durations), 4),
        "HIGH_PROGRESSION_RATE": round(ratio(high_progression_n, total_sequences), 4),
        "DIRECT_ATTACK_RATE": round(ratio(direct_attack_n, total_sequences), 4),
        "SUSTAINED_BUILD_UP_RATE": round(ratio(sustained_build_up_n, total_sequences), 4),
    }

    structure_metrics_loaded: List[str] = []
    if isinstance(structure, dict):
        sm = structure.get("metrics") or structure
        for k in [
            "DEEP_BUILD_UP_RATE",
            "BOX_ENTRY_PROFILE_RATE",
            "CENTRAL_PROGRESSION_STRUCTURE_RATE",
        ]:
            if isinstance(sm.get(k), (int, float)):
                registry_metrics[k] = round(float(sm.get(k)), 4)
                structure_metrics_loaded.append(k)

    pattern_metrics_loaded: List[str] = []
    if isinstance(pattern, dict):
        ps = pattern.get("pattern_summary") or {}
        pm = pattern.get("pattern_metrics") or pattern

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

    ready_now_ids = sorted(list(registry_metrics.keys()))
    deferred_ids = [rid for rid in registry_metric_ids if rid not in registry_metrics]

    event_type_counts: Dict[str, int] = {}
    for ev in events:
        t = etype(ev)
        if not t:
            continue
        event_type_counts[t] = event_type_counts.get(t, 0) + 1

    payload: Dict[str, Any] = {
        "schema": "HPFA_METRICS_CANON_BASE_V1",
        "mid": mid,
        "layer": "base_metrics",
        "counts": {
            "total_events": total_events,
            "total_sequences": total_sequences,
        },
        "event_type_counts": event_type_counts,
        "registry_attached": registry is not None,
        "structure_attached": structure is not None,
        "pattern_attached": pattern is not None,
        "source_contract": {
            "canonical_json": str(canonical_json),
            "sequence_json": str(sequence_json),
            "registry_json": str(registry_json) if registry_json else None,
            "structure_json": str(structure_json) if structure_json else None,
            "pattern_json": str(pattern_json) if pattern_json else None,
        },
        "registry_summary": {
            "registry_metric_count": len(registry_metric_ids),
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
        "registry_metrics": registry_metrics,
        "legacy_metrics": {
            "events_total": total_events,
            "sequences_total": total_sequences,
        },
    }

    return payload


# ---------------------------------------------------------------------
# COMPOSITE METRICS LAYER  (v6 consolidation)
# ---------------------------------------------------------------------

def build_composite_metrics(
    mid: str,
    canonical_json: str | Path,
    sequence_json: str | Path,
    pattern_json: str | Path,
    metrics_v5_json: str | Path,
    registry_json: Optional[str | Path] = None,
) -> Dict[str, Any]:
    canonical = load_json(canonical_json)
    sequence = load_json(sequence_json)
    pattern = load_json(pattern_json)
    metrics_v5 = load_json(metrics_v5_json)
    registry = load_json_optional(registry_json)

    events = canonical.get("events") or [] if isinstance(canonical, dict) else []
    sequences = sequence.get("sequences") or [] if isinstance(sequence, dict) else []
    pattern_summary = pattern.get("pattern_summary") or {} if isinstance(pattern, dict) else {}
    pattern_metrics = pattern.get("pattern_metrics") or {} if isinstance(pattern, dict) else {}

    registry_items = []
    if isinstance(registry, dict):
        if isinstance(registry.get("metrics"), list):
            registry_items = registry.get("metrics")
        elif isinstance(registry.get("metric_ids"), list):
            registry_items = [{"metric_id": x} for x in registry.get("metric_ids")]

    v5_metrics = {}
    if isinstance(metrics_v5, dict):
        v5_metrics = (
            metrics_v5.get("metrics")
            or metrics_v5.get("registry_metrics")
            or {}
        )
    if not isinstance(v5_metrics, dict):
        v5_metrics = {}

    seq_durations = [fnum(s.get("duration")) for s in sequences if isinstance(s, dict)]
    seq_progressions = [abs(fnum(s.get("progression_x")) or 0.0) for s in sequences if isinstance(s, dict)]

    total_sequences = len(sequences)
    total_events = len(events)

    shot_sequence_n = sum(
        1 for s in sequences
        if isinstance(s, dict) and (fnum(s.get("shots")) or 0.0) > 0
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
        for x in registry_items
        if isinstance(x, dict) and str(x.get("metric_id") or "").strip()
    ]
    ready_now_ids = [rid for rid in registry_ids if rid in v6_metrics]
    deferred_ids = [rid for rid in registry_ids if rid not in v6_metrics]

    payload: Dict[str, Any] = {
        "schema": "HPFA_METRICS_CANON_COMPOSITE_V1",
        "mid": mid,
        "layer": "composite_metrics",
        "registry_attached": registry is not None,
        "source_contract": {
            "canonical_json": str(canonical_json),
            "sequence_json": str(sequence_json),
            "pattern_json": str(pattern_json),
            "metrics_v5_json": str(metrics_v5_json),
            "registry_json": str(registry_json) if registry_json else None,
        },
        "registry_summary": {
            "registry_metric_count": len(registry_ids),
            "ready_now_metric_count": len(ready_now_ids),
            "deferred_metric_count": len(deferred_ids),
            "ready_now_metric_ids": ready_now_ids,
            "deferred_metric_ids": deferred_ids,
        },
        "upgraded_from": {
            "source_schema": metrics_v5.get("schema") if isinstance(metrics_v5, dict) else None,
            "new_metric_ids": [
                x for x in [
                    "SHOT_SEQUENCE_RATE",
                    "CHANNEL_CONCENTRATION" if channel_concentration is not None else None,
                    "DIRECT_SUSTAINED_DELTA",
                    "SEQUENCE_DURATION_STD",
                    "PROGRESSION_DISTANCE_STD",
                    "EVENT_COUNT_RAW",
                ] if x
            ],
        },
        "composite_summary": {
            "canonical_present": canonical is not None,
            "sequence_present": sequence is not None,
            "pattern_present": pattern is not None,
            "metrics_v5_present": metrics_v5 is not None,
        },
        "metrics": v6_metrics,
        "legacy_metrics": (
            metrics_v5.get("legacy_metrics")
            if isinstance(metrics_v5, dict) else {}
        ) or {},
    }

    return payload


# ---------------------------------------------------------------------
# FUSION METRICS LAYER  (v7 consolidation)
# ---------------------------------------------------------------------

def build_fusion_metrics(
    mid: str,
    metrics_v6_json: str | Path,
    temporal_metrics_json: str | Path,
    registry_json: Optional[str | Path] = None,
) -> Dict[str, Any]:
    metrics_v6 = load_json(metrics_v6_json)
    temporal = load_json(temporal_metrics_json)
    registry = load_json_optional(registry_json)

    v6_metrics = {}
    if isinstance(metrics_v6, dict):
        v6_metrics = (
            metrics_v6.get("metrics")
            or metrics_v6.get("registry_metrics")
            or {}
        )
    if not isinstance(v6_metrics, dict):
        v6_metrics = {}

    temporal_metrics = {}
    if isinstance(temporal, dict):
        temporal_metrics = (
            temporal.get("metrics")
            or temporal.get("temporal_metrics")
            or temporal
        )
    if not isinstance(temporal_metrics, dict):
        temporal_metrics = {}

    registry_items = []
    if isinstance(registry, dict):
        if isinstance(registry.get("metrics"), list):
            registry_items = registry.get("metrics")
        elif isinstance(registry.get("metric_ids"), list):
            registry_items = [{"metric_id": x} for x in registry.get("metric_ids")]

    fused_metrics = dict(v6_metrics)

    temporal_keys_loaded = []
    for key in [
        "TEMPO_SCORE",
        "MOMENTUM_SCORE",
        "MOMENTUM_DELTA",
        "TEMPO_DELTA",
        "PHASE_RUPTURE_INDEX",
        "CONTROL_INVERSION_SCORE",
    ]:
        if isinstance(temporal_metrics.get(key), (int, float)):
            fused_metrics[key] = round(float(temporal_metrics.get(key)), 4)
            temporal_keys_loaded.append(key)

    if "tempo" in temporal_metrics and isinstance(temporal_metrics.get("tempo"), (int, float)):
        fused_metrics["TEMPO_SCORE"] = round(float(temporal_metrics.get("tempo")), 4)
        if "TEMPO_SCORE" not in temporal_keys_loaded:
            temporal_keys_loaded.append("TEMPO_SCORE")

    if "momentum" in temporal_metrics and isinstance(temporal_metrics.get("momentum"), (int, float)):
        fused_metrics["MOMENTUM_SCORE"] = round(float(temporal_metrics.get("momentum")), 4)
        if "MOMENTUM_SCORE" not in temporal_keys_loaded:
            temporal_keys_loaded.append("MOMENTUM_SCORE")

    registry_ids = [
        str(x.get("metric_id") or "").strip()
        for x in registry_items
        if isinstance(x, dict) and str(x.get("metric_id") or "").strip()
    ]
    ready_now_ids = [rid for rid in registry_ids if rid in fused_metrics]
    deferred_ids = [rid for rid in registry_ids if rid not in fused_metrics]

    payload: Dict[str, Any] = {
        "schema": "HPFA_METRICS_CANON_FUSION_V1",
        "mid": mid,
        "layer": "fusion_metrics",
        "registry_attached": registry is not None,
        "source_contract": {
            "metrics_v6_json": str(metrics_v6_json),
            "temporal_metrics_json": str(temporal_metrics_json),
            "registry_json": str(registry_json) if registry_json else None,
        },
        "registry_summary": {
            "registry_metric_count": len(registry_ids),
            "ready_now_metric_count": len(ready_now_ids),
            "deferred_metric_count": len(deferred_ids),
            "ready_now_metric_ids": ready_now_ids,
            "deferred_metric_ids": deferred_ids,
        },
        "upgraded_from": {
            "source_schema": metrics_v6.get("schema") if isinstance(metrics_v6, dict) else None,
            "temporal_metric_ids": temporal_keys_loaded,
        },
        "fusion_summary": {
            "metrics_v6_present": metrics_v6 is not None,
            "temporal_present": temporal is not None,
            "temporal_metric_count": len(temporal_keys_loaded),
        },
        "metrics": fused_metrics,
        "legacy_metrics": (
            metrics_v6.get("legacy_metrics")
            if isinstance(metrics_v6, dict) else {}
        ) or {},
    }

    return payload


# ---------------------------------------------------------------------
# CLI ROUTING
# ---------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="hp_metric_engine")
    sub = ap.add_subparsers(dest="mode", required=True)

    p_base = sub.add_parser("base")
    p_base.add_argument("mid")
    p_base.add_argument("canonical_json")
    p_base.add_argument("sequence_json")
    p_base.add_argument("out_json")
    p_base.add_argument("--registry-json", default=None)
    p_base.add_argument("--structure-json", default=None)
    p_base.add_argument("--pattern-json", default=None)

    p_comp = sub.add_parser("composite")
    p_comp.add_argument("mid")
    p_comp.add_argument("canonical_json")
    p_comp.add_argument("sequence_json")
    p_comp.add_argument("pattern_json")
    p_comp.add_argument("metrics_v5_json")
    p_comp.add_argument("out_json")
    p_comp.add_argument("--registry-json", default=None)

    p_fuse = sub.add_parser("fusion")
    p_fuse.add_argument("mid")
    p_fuse.add_argument("metrics_v6_json")
    p_fuse.add_argument("temporal_metrics_json")
    p_fuse.add_argument("out_json")
    p_fuse.add_argument("--registry-json", default=None)

    return ap


def main() -> None:
    ap = build_parser()
    args = ap.parse_args()

    if args.mode == "base":
        payload = extract_base_metrics(
            mid=args.mid,
            canonical_json=args.canonical_json,
            sequence_json=args.sequence_json,
            registry_json=args.registry_json,
            structure_json=args.structure_json,
            pattern_json=args.pattern_json,
        )
        write_json(args.out_json, payload)
        return

    if args.mode == "composite":
        payload = build_composite_metrics(
            mid=args.mid,
            canonical_json=args.canonical_json,
            sequence_json=args.sequence_json,
            pattern_json=args.pattern_json,
            metrics_v5_json=args.metrics_v5_json,
            registry_json=args.registry_json,
        )
        write_json(args.out_json, payload)
        return

    if args.mode == "fusion":
        payload = build_fusion_metrics(
            mid=args.mid,
            metrics_v6_json=args.metrics_v6_json,
            temporal_metrics_json=args.temporal_metrics_json,
            registry_json=args.registry_json,
        )
        write_json(args.out_json, payload)
        return

    raise SystemExit("unsupported mode")


if __name__ == "__main__":
    main()
