import json
import sys
import time
from pathlib import Path

if len(sys.argv) < 4:
    print("USAGE: hp_structure_proxy_engine_v1.py <mid> <sequence_json> <out_json>")
    raise SystemExit(1)

MID = sys.argv[1]
SEQ = sys.argv[2]
OUT = sys.argv[3]

GX = 6
GY = 4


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


def zone_col(z):
    try:
        z = int(z)
    except Exception:
        return None
    if z < 0:
        return None
    return z % GX


def zone_row(z):
    try:
        z = int(z)
    except Exception:
        return None
    if z < 0:
        return None
    return z // GX


def ratio(num, den):
    den = den if den else 1
    return num / den


def main():
    seqd = load_json(SEQ)
    sequences = seqd.get("sequences") or []
    if not isinstance(sequences, list):
        block("sequence.sequences is not a list")

    total = len(sequences)

    deep_build_up_n = 0
    box_entry_profile_n = 0
    central_progression_structure_n = 0

    rows = []

    for s in sequences:
        sid = s.get("sequence_id")
        stype = str(s.get("sequence_type") or "").strip()
        start_zone = s.get("start_zone")
        end_zone = s.get("end_zone")
        prog = fnum(s.get("progression_x")) or 0.0
        passes = int(fnum(s.get("passes")) or 0)
        shots = int(fnum(s.get("shots")) or 0)
        duration = fnum(s.get("duration")) or 0.0

        sc = zone_col(start_zone)
        ec = zone_col(end_zone)
        er = zone_row(end_zone)

        is_deep_build_up = False
        is_box_entry_profile = False
        is_central_progression_structure = False

        # event-only deterministic proxies
        # deep build-up: starts in first two columns, has passing continuity, positive progression
        if sc is not None and sc <= 1 and passes >= 2 and prog > 0:
            is_deep_build_up = True

        # box-entry proxy: ends in final column with positive progression
        if ec is not None and ec >= 5 and prog > 0:
            is_box_entry_profile = True

        # central progression proxy: ends in central rows and advances meaningfully
        if ec is not None and er is not None and er in (1, 2) and prog >= 10:
            is_central_progression_structure = True

        if is_deep_build_up:
            deep_build_up_n += 1
        if is_box_entry_profile:
            box_entry_profile_n += 1
        if is_central_progression_structure:
            central_progression_structure_n += 1

        rows.append({
            "sequence_id": sid,
            "match_id": s.get("match_id"),
            "team_id": s.get("team_id"),
            "sequence_type": stype,
            "start_zone": start_zone,
            "end_zone": end_zone,
            "progression_x": round(prog, 3),
            "passes": passes,
            "shots": shots,
            "duration": round(duration, 3),
            "is_deep_build_up": is_deep_build_up,
            "is_box_entry_profile": is_box_entry_profile,
            "is_central_progression_structure": is_central_progression_structure,
        })

    metrics = {
        "DEEP_BUILD_UP_RATE": round(ratio(deep_build_up_n, total), 4),
        "BOX_ENTRY_PROFILE_RATE": round(ratio(box_entry_profile_n, total), 4),
        "CENTRAL_PROGRESSION_STRUCTURE_RATE": round(ratio(central_progression_structure_n, total), 4),
    }

    out = {
        "schema": "HPFA_STRUCTURE_PROXY_V1",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {
            "sequence": SEQ,
        },
        "proxy_notice": {
            "event_only": True,
            "tracking_used": False,
            "description": "Structure artifact is proxy-only and must not be promoted to core tracking-derived truth."
        },
        "counts": {
            "sequences_total": total,
            "deep_build_up_n": deep_build_up_n,
            "box_entry_profile_n": box_entry_profile_n,
            "central_progression_structure_n": central_progression_structure_n,
        },
        "metrics": metrics,
        "structures": rows,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("OK: wrote", OUT)
    print("OK: sequences_total=", total)
    for k, v in metrics.items():
        print(f"METRIC::{k}={v}")


if __name__ == "__main__":
    main()
