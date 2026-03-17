#!/usr/bin/env python3
import json, re, sys
from pathlib import Path

TR_MAP = {
    ord("ç"): "c", ord("ğ"): "g", ord("ı"): "i", ord("İ"): "I", ord("ö"): "o", ord("ş"): "s", ord("ü"): "u",
    ord("â"): "a", ord("î"): "i", ord("û"): "u",
    ord("Ç"): "C", ord("Ğ"): "G", ord("Ö"): "O", ord("Ş"): "S", ord("Ü"): "U",
    ord("Â"): "A", ord("Î"): "I", ord("Û"): "U",
    ord("I"): "I",
}

def slug(s: str) -> str:
    s = str(s).strip().translate(TR_MAP).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s

def load_actions_registry():
    p = Path.home() / "hpfa_runtime" / "registry" / "actions.json"
    if not p.exists():
        raise SystemExit(f"[FAIL-CLOSED] missing actions registry: {p}")
    reg = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(reg, dict):
        raise SystemExit("[FAIL-CLOSED] actions registry invalid JSON object")
    reg.pop("_meta", None)
    return reg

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
    return s.astype(str).str.replace("\r", "", regex=False).str.replace(",", ".", regex=False).astype(float)

def main():
    if len(sys.argv) != 3:
        print("Usage: hp_engine_sequence_builder_v2.py <event_csv> <gap_seconds_int>")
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

    df["_team"] = df[team_col].astype(str).str.replace("\r","",regex=False).str.strip()
    df.loc[df["_team"].str.lower().isin(["nan","none","null",""]), "_team"] = ""

    df["_action"] = df[action_col].astype(str).str.replace("\r","",regex=False).str.strip()
    df["_aid"] = df["_action"].map(slug)

    reg = load_actions_registry()

    def get_group(aid: str) -> str:
        v = reg.get(aid)
        if isinstance(v, dict):
            return str(v.get("group","unknown"))
        return "unknown"

    df["_group"] = df["_aid"].map(get_group)

    # Deterministic ordering
    df = df.sort_values(["_t0", id_col]).reset_index(drop=True)
    if len(df) == 0:
        raise SystemExit("[FAIL-CLOSED] empty event table")

    # Break groups (possession-like heuristic)
    BREAK_GROUPS = set([
        "turnover",
        "recovery",
        "stoppage",
        "phase_marker",
        "shot_actual",
    ])

    def is_break(group: str) -> bool:
        return group in BREAK_GROUPS

    sequences = []
    seq_id = 1

    def new_seq(i: int):
        return {
            "sequence_id": seq_id,
            "team": df.at[i, "_team"],
            "start": float(df.at[i, "_t0"]),
            "end": float(df.at[i, "_t1"]),
            "event_ids": [int(df.at[i, id_col])],
            "actions": [df.at[i, "_action"]],
            "action_ids": [df.at[i, "_aid"]],
            "groups": [df.at[i, "_group"]],
            "event_count": 1,
            "end_reason": None,
        }

    cur = new_seq(0)

    for i in range(1, len(df)):
        team = df.at[i, "_team"]
        if not isinstance(team, str) or team.strip() == "":
            continue

        t0 = float(df.at[i, "_t0"])
        t1 = float(df.at[i, "_t1"])
        eid = int(df.at[i, id_col])
        act = df.at[i, "_action"]
        aid = df.at[i, "_aid"]
        grp = df.at[i, "_group"]

        same_team = (team == cur["team"])
        close_in_time = (t0 - cur["end"] <= gap_s)

        # If current sequence already ended by a break, force new
        if cur["end_reason"] is not None:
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
                "groups": [grp],
                "event_count": 1,
                "end_reason": None,
            }
            # If this event is break, end immediately
            if is_break(grp):
                cur["end_reason"] = grp
            continue

        # Decide whether to continue or cut
        if same_team and close_in_time:
            cur["end"] = max(cur["end"], t1)
            cur["event_ids"].append(eid)
            cur["actions"].append(act)
            cur["action_ids"].append(aid)
            cur["groups"].append(grp)
            cur["event_count"] += 1
            if is_break(grp):
                cur["end_reason"] = grp
        else:
            # end previous sequence (reason: switch_team or time_gap)
            cur["end_reason"] = cur["end_reason"] or ("switch_team" if not same_team else "time_gap")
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
                "groups": [grp],
                "event_count": 1,
                "end_reason": None,
            }
            if is_break(grp):
                cur["end_reason"] = grp

    # finalize last
    cur["end_reason"] = cur["end_reason"] or "end_of_data"
    sequences.append(cur)

    # Summary stats
    end_reason_counts = {}
    for s in sequences:
        r = s.get("end_reason") or "unknown"
        end_reason_counts[r] = end_reason_counts.get(r, 0) + 1

    out_dir = Path.home() / "hpfa_runtime" / "metric_out"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        "artifact": "sequence_builder_v2",
        "gap_seconds": gap_s,
        "input_rows": int(len(df)),
        "sequence_count": int(len(sequences)),
        "break_groups": sorted(list(BREAK_GROUPS)),
        "end_reason_counts": end_reason_counts,
        "note": "Heuristic possession-like sequences. Uses actions.json group. End reasons include shot_actual/turnover/recovery/stoppage/phase_marker or switch_team/time_gap."
    }

    out_json = out_dir / f"sequences_v2_gap{gap_s}.summary.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    out_jsonl = out_dir / f"sequences_v2_gap{gap_s}.jsonl"
    with out_jsonl.open("w", encoding="utf-8") as f:
        for s in sequences:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    print("=== SEQUENCE BUILDER V2 OK ===")
    print(f"summary={out_json}")
    print(f"sequences={out_jsonl}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
