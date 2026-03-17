#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

test -f pyproject.toml || { echo "[FAIL] repo root değil (pyproject.toml yok)"; exit 1; }

mkdir -p src/hpfa/sequence
mkdir -p tests
mkdir -p tools

cat > src/hpfa/sequence/possession_dv.py <<'PY'
from __future__ import annotations

import csv
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Tuple

def _to_float(x: Any) -> float | None:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None

def _to_int(x: Any) -> int | None:
    if x is None:
        return None
    s = str(x).strip()
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None

def _read_csv(path: Path) -> List[Dict[str, Any]]:
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        r = csv.DictReader(f)
        return [{k: v for k, v in row.items()} for row in r]

def _write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)

def shannon_entropy(counts: Mapping[str, int]) -> float:
    total = float(sum(counts.values()))
    if total <= 0:
        return 0.0
    h = 0.0
    for n in counts.values():
        if n <= 0:
            continue
        p = float(n) / total
        h -= p * math.log(p)
    return h

@dataclass(frozen=True)
class SEQ04Inputs:
    segmented_events_csv: Path
    xt01_events_with_dv_csv: Path

def summarize_possessions_dv(
    segmented_events: Iterable[Mapping[str, Any]],
    dv_events: Iterable[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Join on event identity.
    Practical join keys:
      - Prefer ID if present in both.
      - Fallback: (half,start,action,code,team,pos_x,pos_y) exact match.
    """
    # Build dv map
    dv_by_id: Dict[str, Dict[str, Any]] = {}
    dv_by_sig: Dict[Tuple[str, str, str, str, str, str, str], Dict[str, Any]] = {}

    def sig(e: Mapping[str, Any]) -> Tuple[str, str, str, str, str, str, str]:
        return (
            (str(e.get("half") or "")).strip(),
            (str(e.get("start") or "")).strip(),
            (str(e.get("action") or "")).strip(),
            (str(e.get("code") or "")).strip(),
            (str(e.get("team") or "")).strip(),
            (str(e.get("pos_x") or "")).strip(),
            (str(e.get("pos_y") or "")).strip(),
        )

    for e in dv_events:
        idv = (str(e.get("ID") or e.get("id") or "")).strip()
        if idv:
            dv_by_id[idv] = e
        dv_by_sig[sig(e)] = e

    # Aggregate per possession_id
    acc: Dict[int, Dict[str, Any]] = {}
    action_counts: Dict[int, Counter] = defaultdict(Counter)

    for e in segmented_events:
        pid = _to_int(e.get("possession_id"))
        if pid is None:
            continue

        if pid not in acc:
            acc[pid] = {
                "possession_id": pid,
                "half": (str(e.get("half") or "")).strip(),
                "team": (str(e.get("team") or "")).strip(),
                "n_events": 0,
                "dv_sum_pos": 0.0,
                "dv_sum_neg": 0.0,
                "dv_net": 0.0,
                "dv_abs": 0.0,
                "dv_peak": None,
                "dv_min": None,
                "join_miss": 0,
            }

        a = acc[pid]
        a["n_events"] += 1

        # action entropy input
        act = (str(e.get("action") or "")).strip()
        if act:
            action_counts[pid][act] += 1

        # join to dv
        key_id = (str(e.get("ID") or e.get("id") or "")).strip()
        dvr = dv_by_id.get(key_id) if key_id else None
        if dvr is None:
            dvr = dv_by_sig.get(sig(e))

        if dvr is None:
            a["join_miss"] += 1
            continue

        dv = _to_float(dvr.get("dV"))
        if dv is None:
            a["join_miss"] += 1
            continue

        a["dv_net"] += dv
        a["dv_abs"] += abs(dv)
        if dv > 0:
            a["dv_sum_pos"] += dv
        elif dv < 0:
            a["dv_sum_neg"] += dv

        if a["dv_peak"] is None or dv > float(a["dv_peak"]):
            a["dv_peak"] = dv
        if a["dv_min"] is None or dv < float(a["dv_min"]):
            a["dv_min"] = dv

        # prefer a non-empty team if seen later
        t = (str(e.get("team") or "")).strip()
        if t and not a["team"]:
            a["team"] = t

    # finalize entropy fields
    out: List[Dict[str, Any]] = []
    for pid in sorted(acc.keys()):
        row = acc[pid]
        c = action_counts.get(pid, Counter())
        h = shannon_entropy(c)
        k = len([x for x in c.values() if x > 0])
        h_norm = (h / math.log(k)) if k > 1 else 0.0

        row["action_k"] = k
        row["action_entropy"] = h
        row["action_entropy_norm"] = h_norm

        # friction proxy: many negatives + high abs per event
        n = float(row["n_events"] or 1)
        row["friction_proxy"] = (abs(float(row["dv_sum_neg"])) + 0.5 * float(row["dv_abs"])) / n

        # join quality
        row["join_miss_rate"] = float(row["join_miss"]) / n

        out.append(row)

    return out

def run_seq04(segmented_events_csv: Path, xt01_events_with_dv_csv: Path, out_csv: Path) -> None:
    seg = _read_csv(segmented_events_csv)
    dv = _read_csv(xt01_events_with_dv_csv)
    rows = summarize_possessions_dv(seg, dv)

    fields = [
        "possession_id","half","team","n_events",
        "dv_sum_pos","dv_sum_neg","dv_net","dv_abs","dv_peak","dv_min",
        "action_k","action_entropy","action_entropy_norm",
        "friction_proxy","join_miss","join_miss_rate"
    ]
    _write_csv(out_csv, rows, fields)
PY

cat > tools/seq04_run_one_match.py <<'PY'
from __future__ import annotations

import sys
from pathlib import Path
from hpfa.sequence.possession_dv import run_seq04

def _die(msg: str) -> None:
    print(f"[FAIL] {msg}", file=sys.stderr)
    raise SystemExit(1)

def main() -> int:
    if len(sys.argv) != 3:
        print("usage: seq04_run_one_match.py <one_match_out_dir> <out_csv>")
        return 2

    out_dir = Path(sys.argv[1])
    out_csv = Path(sys.argv[2])

    seg = out_dir / "segmented_events.csv"
    dv = out_dir / "xt01_events_with_dV.csv"

    if not seg.is_file():
        _die(f"missing: {seg}")
    if not dv.is_file():
        _die(f"missing: {dv}")

    run_seq04(seg, dv, out_csv)
    print(f"[OK] wrote: {out_csv}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
PY

cat > tests/test_seq04_possession_dv.py <<'PY'
from __future__ import annotations

from hpfa.sequence.possession_dv import summarize_possessions_dv

def test_seq04_summarize_basic() -> None:
    seg = [
        {"ID":"1","possession_id":"1","half":"1","team":"A","start":"1","action":"Pass","code":"","pos_x":"10","pos_y":"10"},
        {"ID":"2","possession_id":"1","half":"1","team":"A","start":"2","action":"Shot","code":"","pos_x":"60","pos_y":"50"},
        {"ID":"3","possession_id":"2","half":"1","team":"B","start":"3","action":"Pass","code":"","pos_x":"20","pos_y":"20"},
    ]
    dv = [
        {"ID":"1","dV":"0.1","half":"1","start":"1","action":"Pass","code":"","team":"A","pos_x":"10","pos_y":"10"},
        {"ID":"2","dV":"0.5","half":"1","start":"2","action":"Shot","code":"","team":"A","pos_x":"60","pos_y":"50"},
        {"ID":"3","dV":"-0.2","half":"1","start":"3","action":"Pass","code":"","team":"B","pos_x":"20","pos_y":"20"},
    ]
    rows = summarize_possessions_dv(seg, dv)
    assert len(rows) == 2
    r1 = [r for r in rows if r["possession_id"] == 1][0]
    assert float(r1["dv_net"]) > 0
    r2 = [r for r in rows if r["possession_id"] == 2][0]
    assert float(r2["dv_net"]) < 0
PY

python -m py_compile src/hpfa/sequence/possession_dv.py
python -m py_compile tools/seq04_run_one_match.py
python -m py_compile tests/test_seq04_possession_dv.py

pytest -q tests/test_seq04_possession_dv.py -q

echo "[OK] SEQ04 possession dV summary module + test + runner added."
