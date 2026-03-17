#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List


def load_json(path: str | Path) -> Any:
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str | Path, payload: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def fnum(x: Any, default: float = 0.0) -> float:
    try:
        if x is None or x == "":
            return default
        return float(x)
    except Exception:
        return default


def mean(vals: List[float]) -> float:
    vals = [fnum(v) for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else 0.0


def pstdev(vals: List[float]) -> float:
    vals = [fnum(v) for v in vals if v is not None]
    if len(vals) < 2:
        return 0.0
    return statistics.pstdev(vals)


def ratio(a: Any, b: Any, default: float = 0.0) -> float:
    aa = fnum(a)
    bb = fnum(b)
    if bb == 0:
        return default
    return aa / bb


def pick_events(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        ev = payload.get("events") or []
        return [x for x in ev if isinstance(x, dict)]
    return []


def make_temporal_signals(mid: str, canonical_json: str | Path, out_json: str | Path) -> Dict[str, Any]:
    canon = load_json(canonical_json)
    events = pick_events(canon)

    event_count = len(events)
    tempos = [fnum(e.get("tempo"), 0.0) for e in events]
    momenta = [fnum(e.get("momentum"), 0.0) for e in events]
    control = [fnum(e.get("control"), 0.0) for e in events]

    tempo_mean = round(mean(tempos), 4)
    momentum_mean = round(mean(momenta), 4)
    control_mean = round(mean(control), 4)

    tempo_delta = round((tempos[-1] - tempos[0]), 4) if len(tempos) >= 2 else 0.0
    momentum_delta = round((momenta[-1] - momenta[0]), 4) if len(momenta) >= 2 else 0.0
    control_inversion_score = round(pstdev(control), 4)

    rupture_flags = 0
    for i in range(1, len(tempos)):
        if abs(tempos[i] - tempos[i - 1]) >= 0.5:
            rupture_flags += 1
    phase_rupture_index = round(ratio(rupture_flags, max(event_count - 1, 1)), 4)

    payload = {
        "schema": "HPFA_TEMPORAL_SIGNALS_CANON_V1",
        "mid": mid,
        "layer": "temporal_signals",
        "source_contract": {
            "canonical_json": str(canonical_json),
        },
        "signals": {
            "event_count": event_count,
            "tempo_series_mean": tempo_mean,
            "momentum_series_mean": momentum_mean,
            "control_series_mean": control_mean,
            "tempo_delta": tempo_delta,
            "momentum_delta": momentum_delta,
            "phase_rupture_index": phase_rupture_index,
            "control_inversion_score": control_inversion_score,
        },
    }
    write_json(out_json, payload)
    return payload


def build_temporal_metrics(mid: str, temporal_signals_json: str | Path, out_json: str | Path) -> Dict[str, Any]:
    src = load_json(temporal_signals_json)
    signals = src.get("signals") or src

    tempo_score = round(fnum(signals.get("tempo_series_mean"), 0.0), 4)
    momentum_score = round(fnum(signals.get("momentum_series_mean"), 0.0), 4)
    tempo_delta = round(fnum(signals.get("tempo_delta"), 0.0), 4)
    momentum_delta = round(fnum(signals.get("momentum_delta"), 0.0), 4)
    phase_rupture_index = round(fnum(signals.get("phase_rupture_index"), 0.0), 4)
    control_inversion_score = round(fnum(signals.get("control_inversion_score"), 0.0), 4)

    payload = {
        "schema": "HPFA_TEMPORAL_METRICS_CANON_V1",
        "mid": mid,
        "layer": "temporal_metrics",
        "source_contract": {
            "temporal_signals_json": str(temporal_signals_json),
        },
        "metrics": {
            "TEMPO_SCORE": tempo_score,
            "MOMENTUM_SCORE": momentum_score,
            "TEMPO_DELTA": tempo_delta,
            "MOMENTUM_DELTA": momentum_delta,
            "PHASE_RUPTURE_INDEX": phase_rupture_index,
            "CONTROL_INVERSION_SCORE": control_inversion_score,
        },
    }
    write_json(out_json, payload)
    return payload


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="hp_temporal_engine")
    sub = ap.add_subparsers(dest="mode", required=True)

    p_sig = sub.add_parser("signals")
    p_sig.add_argument("mid")
    p_sig.add_argument("canonical_json")
    p_sig.add_argument("out_json")

    p_met = sub.add_parser("metrics")
    p_met.add_argument("mid")
    p_met.add_argument("temporal_signals_json")
    p_met.add_argument("out_json")

    return ap


def main() -> None:
    ap = build_parser()
    args = ap.parse_args()

    if args.mode == "signals":
        make_temporal_signals(args.mid, args.canonical_json, args.out_json)
        return

    if args.mode == "metrics":
        build_temporal_metrics(args.mid, args.temporal_signals_json, args.out_json)
        return

    raise SystemExit("unsupported mode")


if __name__ == "__main__":
    main()
