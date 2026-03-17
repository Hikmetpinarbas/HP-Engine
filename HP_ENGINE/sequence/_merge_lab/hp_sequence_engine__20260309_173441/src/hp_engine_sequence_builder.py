#!/usr/bin/env python3
import json, re, sys
from pathlib import Path

TR_MAP = {
    ord("ç"): "c", ord("ğ"): "g", ord("ı"): "i", ord("İ"): "I", ord("ö"): "o", ord("ş"): "s", ord("ü"): "u",
    ord("â"): "a", ord("î"): "i", ord("û"): "u",
    ord("Ç"): "C", ord("Ğ"): "G", ord("Ö"): "O", ord("Ş"): "S", ord("Ü"): "U",
    ord("Â"): "A", ord("Î"): "I", ord("Û"): "U",
}

def slug(s: str) -> str:
    s = str(s).strip().translate(TR_MAP).lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")

def norm_team(x) -> str:
    t = str(x).replace("\r", "").strip()
    if t.lower() in ("nan", "none", "null", ""):
        return ""
    return t

def read_events(csv_path: Path):
    import pandas as pd
    try:
        df = pd.read_csv(csv_path, sep=None, engine="python", encoding="utf-8")
    except UnicodeDecodeError:
        df = pd.read_csv(csv_path, sep=None, engine="python", encoding="utf-8", errors="replace")

    if df.shape[1] == 1 and isinstance(df.columns[0], str) and ";" in df.columns[0]:
        df = pd.read_csv(csv_path, sep=";", engine="python", encoding="utf-8")

    df.columns = [str(c).replace("\r", "").strip() for c in df.columns]
    return df

def to_float_series(s):
    return (
        s.astype(str)
         .str.replace("\r", "", regex=False)
         .str.replace(",", ".", regex=False)
         .astype(float)
    )

def main():
    if len(sys.argv) != 3:
        print("Usage: hp_engine_sequence_builder.py <event_csv> <gap_seconds_int>")
        raise SystemExit(2)

    csv_path = Path(sys.argv[1])
    try:
        gap_s = int(sys.argv[2])
    except Exception:
        raise SystemExit("[FAIL-CLOSED] gap_seconds must be int")

    if not csv_path.exists():
        raise SystemExit(f"[FAIL-CLOSED] missing file: {csv_path}")

    df = read_events(csv_path)
    cols = {c.lower(): c for c in df.columns}

    required = ["id", "start", "end", "team", "action"]
    miss = [c for c in required if c not in cols]
    if miss:
        raise SystemExit(f"[FAIL-CLOSED] missing required columns: {miss}. got={list(df.columns)}")

    id_col = cols["id"]
    start_col = cols["start"]
    end_col = cols["end"]
    team_col = cols["team"]
    action_col = cols["action"]

    try:
        df["_t0"] = to_float_series(df[start_col])
        df["_t1"] = to_float_series(df[end_col])
    except Exception:
        raise SystemExit("[FAIL-CLOSED] start/end not numeric (even after comma->dot).")

    df["_team"] = df[team_col].map(norm_team)
    df["_action"] = df[action_col].astype(str).str.replace("\r", "", regex=False).str.strip()
    df["_aid"] = df["_action"].map(slug)

    # Fail-closed: empty team rows are dropped (they break possession/sequence logic)
    before = len(df)
    df = df[df["_team"] != ""].copy()
    dropped = before - len(df)

    if len(df) == 0:
        raise SystemExit("[FAIL-CLOSED] empty after dropping empty-team rows")

    df = df.sort_values(["_t0", id_col]).reset_index(drop=True)

    sequences = []
    seq_id = 1
    cur = {
        "sequence_id": seq_id,
        "team": df.at[0, "_team"],
        "start": float(df.at[0, "_t0"]),
        "end": float(df.at[0, "_t1"]),
        "event_ids": [int(df.at[0, id_col])],
        "actions": [df.at[0, "_action"]],
        "action_ids": [df.at[0, "_aid"]],
        "event_count": 1
    }

    for i in range(1, len(df)):
        team = df.at[i, "_team"]
        t0 = float(df.at[i, "_t0"])
        t1 = float(df.at[i, "_t1"])
        eid = int(df.at[i, id_col])
        act = df.at[i, "_action"]
        aid = df.at[i, "_aid"]

        same_team = (team == cur["team"])
        close_in_time = (t0 - cur["end"] <= gap_s)

        if same_team and close_in_time:
            cur["end"] = max(cur["end"], t1)
            cur["event_ids"].append(eid)
            cur["actions"].append(act)
            cur["action_ids"].append(aid)
            cur["event_count"] += 1
        else:
            sequences.append(cur)
            seq_id += 1
            cur = {
                "sequence_id": seq_id,
                "team": team,
                "start": t0,
                "end": t1,
                "event_ids": [eid],
                "actions": [act],
                "action_ids": [aid],
                "event_count": 1
            }

    sequences.append(cur)

    out_dir = Path.home() / "hpfa_runtime" / "metric_out"
    out_dir.mkdir(parents=True, exist_ok=True)

    out = {
        "artifact": "sequence_builder_v1",
        "gap_seconds": gap_s,
        "input_rows_raw": int(before),
        "input_rows_used": int(len(df)),
        "dropped_empty_team_rows": int(dropped),
        "sequence_count": int(len(sequences)),
        "note": "Heuristic sequences: same-team continuity + time gap; not true possession without ball/receiver."
    }

    out_json = out_dir / f"sequences_v1_gap{gap_s}.summary.json"
    out_jsonl = out_dir / f"sequences_v1_gap{gap_s}.jsonl"

    out_json.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    with out_jsonl.open("w", encoding="utf-8") as f:
        for s in sequences:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    print("=== SEQUENCE BUILDER OK ===")
    print(f"summary={out_json}")
    print(f"sequences={out_jsonl}")
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
