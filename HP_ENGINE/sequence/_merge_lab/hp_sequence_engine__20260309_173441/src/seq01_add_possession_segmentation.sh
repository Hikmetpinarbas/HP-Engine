#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

test -f pyproject.toml || { echo "[FAIL] repo root değil (pyproject.toml yok)"; exit 1; }
test -d src/hpfa || { echo "[FAIL] src/hpfa yok"; exit 1; }

mkdir -p src/hpfa/sequence
mkdir -p tests

cat > src/hpfa/sequence/segment.py <<'PY'
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple


# -------------------------
# Action classifiers (minimal)
# -------------------------

_RESTART_RX = re.compile(
    r"\b(kick[\s_-]?off|throw[\s_-]?in|corner|goal[\s_-]?kick|free[\s_-]?kick|penalty|restart)\b",
    re.IGNORECASE,
)
_STOPPAGE_RX = re.compile(
    r"\b(foul|offside|handball|yellow|red|card|injury|stoppage|var)\b",
    re.IGNORECASE,
)


def classify_action(action: str | None, code: str | None = None) -> str:
    a = (action or "").strip()
    c = (code or "").strip()
    s = f"{a} {c}".strip()
    if not s:
        return "LIVE_ACTION"
    if _RESTART_RX.search(s):
        return "RESTART"
    if _STOPPAGE_RX.search(s):
        return "STOPPAGE"
    return "LIVE_ACTION"


def _parse_time(x: Any) -> Optional[float]:
    """
    Accepts:
      - float/int seconds
      - string numbers ("12.34")
      - "MM:SS" or "HH:MM:SS" formats if present
    Returns float seconds or None.
    """
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()
    if not s:
        return None

    # numeric string
    try:
        return float(s)
    except ValueError:
        pass

    # time-like "MM:SS" or "HH:MM:SS"
    parts = s.split(":")
    if len(parts) in (2, 3) and all(p.isdigit() for p in parts):
        nums = [int(p) for p in parts]
        if len(nums) == 2:
            mm, ss = nums
            return float(mm * 60 + ss)
        hh, mm, ss = nums
        return float(hh * 3600 + mm * 60 + ss)

    return None


@dataclass(frozen=True)
class SegPolicy:
    gap_max_seconds: float = 8.0
    # If team is missing, we still split on restart/stoppage/gap/half.
    allow_teamless: bool = True


def segment_possessions(
    events: Iterable[Dict[str, Any]],
    policy: SegPolicy = SegPolicy(),
) -> List[Dict[str, Any]]:
    """
    Input event dicts must include:
      - half
      - start (or time)
      - action
    Optional:
      - team
      - code
      - end
      - ID
      - pos_x,pos_y
    Output: list of dicts with added 'possession_id' (int).
    """
    rows = [dict(e) for e in events]

    # Deterministic ordering key
    def key(e: Dict[str, Any]) -> Tuple[int, float, float, str]:
        half = int(e.get("half") or 0)
        st = _parse_time(e.get("start")) or 0.0
        en = _parse_time(e.get("end")) or st
        rid = str(e.get("ID") or e.get("id") or "")
        return (half, st, en, rid)

    rows.sort(key=key)

    pos_id = 1
    last_half: Optional[int] = None
    last_team: Optional[str] = None
    last_t: Optional[float] = None

    for i, e in enumerate(rows):
        half = int(e.get("half") or 0)
        t = _parse_time(e.get("start"))
        action = str(e.get("action") or "")
        code = str(e.get("code") or "")
        team = (str(e.get("team")).strip() if e.get("team") is not None else "").strip() or None

        cls = classify_action(action, code)

        boundary = False

        # R0: period boundary
        if last_half is not None and half != last_half:
            boundary = True

        # R1: restart/stoppage breaks possessions (conservative)
        if cls in ("RESTART", "STOPPAGE"):
            # This event is still assigned to the NEW possession (boundary before it).
            boundary = True

        # R3: time gap
        if last_t is not None and t is not None:
            if (t - last_t) > policy.gap_max_seconds:
                boundary = True

        # R2: team switch (only if team exists)
        if team is not None:
            if last_team is not None and team != last_team:
                boundary = True
        else:
            if not policy.allow_teamless:
                raise AssertionError(f"[SEQ01] team missing at row index={i} and allow_teamless=False")

        if boundary and i != 0:
            pos_id += 1

        e["possession_id"] = pos_id

        # update trackers (note: stoppage/restart events still update time/half;
        # last_team updates only if present)
        last_half = half
        if team is not None:
            last_team = team
        if t is not None:
            last_t = t

    return rows


def summarize_possessions(segmented: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Aggregate possession summaries for reporting / downstream.
    """
    if not segmented:
        return []

    out: List[Dict[str, Any]] = []
    cur_id = segmented[0]["possession_id"]
    cur: List[Dict[str, Any]] = []

    def flush(pid: int, bucket: List[Dict[str, Any]]) -> None:
        if not bucket:
            return
        # derive team by majority vote if present
        teams = [str(x.get("team")).strip() for x in bucket if x.get("team") is not None and str(x.get("team")).strip()]
        team = None
        if teams:
            team = max(set(teams), key=teams.count)

        starts = [_parse_time(x.get("start")) for x in bucket]
        ends = [_parse_time(x.get("end")) for x in bucket]
        starts_f = [s for s in starts if s is not None]
        ends_f = [e for e in ends if e is not None]

        t0 = min(starts_f) if starts_f else None
        t1 = max(ends_f) if ends_f else (max(starts_f) if starts_f else None)

        first = bucket[0]
        last = bucket[-1]

        out.append(
            {
                "possession_id": pid,
                "team": team,
                "half": int(first.get("half") or 0),
                "t_start": t0,
                "t_end": t1,
                "n_events": len(bucket),
                "start_xy": (first.get("pos_x"), first.get("pos_y")),
                "end_xy": (last.get("pos_x"), last.get("pos_y")),
            }
        )

    for e in segmented:
        pid = e["possession_id"]
        if pid != cur_id:
            flush(cur_id, cur)
            cur_id = pid
            cur = [e]
        else:
            cur.append(e)

    flush(cur_id, cur)
    return out
PY

cat > tests/test_seq01_possession_segmentation.py <<'PY'
from __future__ import annotations

from hpfa.sequence.segment import segment_possessions, summarize_possessions, SegPolicy


def test_seq01_basic_segmentation_rules() -> None:
    # minimal synthetic stream reflecting your CSV fields
    events = [
        {"ID": "1", "half": 1, "start": 1.0, "end": 2.0, "team": "A", "action": "Pass", "code": "", "pos_x": 10, "pos_y": 20},
        {"ID": "2", "half": 1, "start": 3.0, "end": 3.5, "team": "A", "action": "Carry", "code": "", "pos_x": 15, "pos_y": 25},
        # restart => new possession begins at this row
        {"ID": "3", "half": 1, "start": 10.0, "end": 10.0, "team": "A", "action": "Throw-in", "code": "", "pos_x": 0, "pos_y": 0},
        {"ID": "4", "half": 1, "start": 12.0, "end": 12.2, "team": "A", "action": "Pass", "code": "", "pos_x": 20, "pos_y": 30},
        # team switch => new possession
        {"ID": "5", "half": 1, "start": 13.0, "end": 13.5, "team": "B", "action": "Interception", "code": "", "pos_x": 50, "pos_y": 40},
        # period boundary => new possession
        {"ID": "6", "half": 2, "start": 1.0, "end": 1.5, "team": "B", "action": "Pass", "code": "", "pos_x": 60, "pos_y": 45},
    ]

    seg = segment_possessions(events, SegPolicy(gap_max_seconds=8.0))
    pids = [e["possession_id"] for e in seg]

    assert pids[0] == 1
    assert pids[1] == 1
    # restart row starts a new possession
    assert pids[2] == 2
    assert pids[3] == 2
    # team switch creates new possession
    assert pids[4] == 3
    # half change creates new possession
    assert pids[5] == 4

    sums = summarize_possessions(seg)
    assert len(sums) == 4
    assert sums[0]["team"] == "A"
    assert sums[2]["team"] == "B"


def test_seq01_teamless_mode_still_segments_on_restart_gap_half() -> None:
    events = [
        {"ID": "1", "half": 1, "start": 1.0, "action": "Pass"},
        {"ID": "2", "half": 1, "start": 2.0, "action": "Carry"},
        {"ID": "3", "half": 1, "start": 20.5, "action": "Pass"},  # gap => new possession
        {"ID": "4", "half": 1, "start": 30.0, "action": "Throw-in"},  # restart => new possession
        {"ID": "5", "half": 2, "start": 1.0, "action": "Pass"},  # half => new possession
    ]
    seg = segment_possessions(events)
    pids = [e["possession_id"] for e in seg]
    assert pids == [1, 1, 2, 3, 4]
PY

python -m py_compile src/hpfa/sequence/segment.py
python -m py_compile tests/test_seq01_possession_segmentation.py
pytest -q tests/test_seq01_possession_segmentation.py -q

echo "[OK] SEQ01 possession segmentation module + test added."
