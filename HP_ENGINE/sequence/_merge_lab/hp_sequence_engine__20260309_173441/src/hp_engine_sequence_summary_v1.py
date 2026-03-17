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
    return (
        s.astype(str)
         .str.replace("\r", "", regex=False)
         .str.replace(",", ".", regex=False)
         .astype(float)
    )

def sanitize_tag(x: str) -> str:
    # fail-closed: allow only [a-z0-9_-], max 40 chars
    x = str(x).strip()
    x = re.sub(r"[^A-Za-z0-9_-]+", "_", x).strip("_")
    x = x[:40]
    if x == "":
        raise SystemExit("[FAIL-CLOSED] out_tag empty after sanitize")
    return x

def main():
    if len(sys.argv) != 4:
        print("Usage: hp_engine_sequence_summary_v1.py <event_csv> <sequences_jsonl> <out_tag>")
        raise SystemExit(2)

    event_csv = Path(sys.argv[1])
    seq_jsonl = Path(sys.argv[2])
    out_tag = sanitize_tag(sys.argv[3])

    if not event_csv.exists():
        raise SystemExit(f"[FAIL-CLOSED] missing event_csv: {event_csv}")
    if not seq_jsonl.exists():
        raise SystemExit(f"[FAIL-CLOSED] missing sequences_jsonl: {seq_jsonl}")

    reg = load_actions_registry()
    df = read_events(event_csv)

    cols = {c.lower(): c for c in df.columns}
    need = ["id", "start", "end", "team", "action"]
    miss = [c for c in need if c not in cols]
    if miss:
        raise SystemExit(f"[FAIL-CLOSED] missing columns: {miss}. got={list(df.columns)}")

    id_col, start_col, end_col = cols["id"], cols["start"], cols["end"]
    team_col, action_col = cols["team"], cols["action"]

    try:
        df["_t0"] = to_float_series(df[start_col])
        df["_t1"] = to_float_series(df[end_col])
    except Exception:
        raise SystemExit("[FAIL-CLOSED] start/end not numeric (even after comma->dot).")

    df["_team"] = df[team_col].map(norm_team)
    df["_action"] = df[action_col].astype(str).str.replace("\r", "", regex=False).str.strip()
    df["_aid"] = df["_action"].map(slug)

    def get_field(aid, field, default="unknown"):
        v = reg.get(aid)
        if not isinstance(v, dict):
            return default
        return v.get(field, default)

    df["_group"] = df["_aid"].map(lambda x: get_field(x, "group"))
    df["_outcome"] = df["_aid"].map(lambda x: get_field(x, "outcome_layer"))

    # proxies
    df["_is_pass"] = (df["_group"] == "pass")
    df["_is_pass_fail"] = (df["_group"] == "pass") & (df["_outcome"] == "fail")
    df["_is_turnover"] = (df["_group"] == "turnover") | df["_is_pass_fail"]
    df["_is_shot_actual"] = (df["_group"] == "shot_actual")
    df["_is_shot_involvement"] = (df["_group"] == "shot_ending_involvement")

    try:
        df["_eid"] = df[id_col].astype(int)
    except Exception:
        raise SystemExit("[FAIL-CLOSED] ID column not int-castable.")

    keep_cols = ["_eid","_team","_t0","_t1","_is_pass","_is_pass_fail","_is_turnover","_is_shot_actual","_is_shot_involvement"]
    row_by_eid = {int(r["_eid"]): r for r in df[keep_cols].to_dict("records")}

    # read sequences
    seqs = []
    with seq_jsonl.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                seqs.append(json.loads(line))
    if not seqs:
        raise SystemExit("[FAIL-CLOSED] sequences file empty")

    out_rows = []
    team_agg = {}

    for s in seqs:
        eids = s.get("event_ids", [])
        team = norm_team(s.get("team", ""))
        if team == "":
            continue

        t0 = float(s.get("start", 0.0))
        t1 = float(s.get("end", 0.0))
        duration = max(0.0, t1 - t0)

        pass_n = pass_fail_n = turnover_n = shot_actual_n = shot_invol_n = 0
        missing_eids = 0

        for eid in eids:
            rr = row_by_eid.get(int(eid))
            if rr is None:
                missing_eids += 1
                continue
            pass_n += int(bool(rr["_is_pass"]))
            pass_fail_n += int(bool(rr["_is_pass_fail"]))
            turnover_n += int(bool(rr["_is_turnover"]))
            shot_actual_n += int(bool(rr["_is_shot_actual"]))
            shot_invol_n += int(bool(rr["_is_shot_involvement"]))

        rec = {
            "sequence_id": int(s.get("sequence_id")),
            "team": team,
            "start": t0,
            "end": t1,
            "duration_s": duration,
            "event_count": int(s.get("event_count", len(eids))),
            "pass_events_n": pass_n,
            "pass_fail_events_n": pass_fail_n,
            "turnover_events_n": turnover_n,
            "shot_actual_events_n": shot_actual_n,
            "shot_involvement_events_n": shot_invol_n,
            "missing_event_ids_n": missing_eids,
        }
        out_rows.append(rec)

        ta = team_agg.setdefault(team, {
            "sequences_n": 0, "events_n": 0,
            "pass_events_n": 0, "pass_fail_events_n": 0,
            "turnover_events_n": 0,
            "shot_actual_events_n": 0, "shot_involvement_events_n": 0,
            "duration_s": 0.0,
            "missing_event_ids_n": 0,
        })
        ta["sequences_n"] += 1
        ta["events_n"] += rec["event_count"]
        ta["pass_events_n"] += pass_n
        ta["pass_fail_events_n"] += pass_fail_n
        ta["turnover_events_n"] += turnover_n
        ta["shot_actual_events_n"] += shot_actual_n
        ta["shot_involvement_events_n"] += shot_invol_n
        ta["duration_s"] += duration
        ta["missing_event_ids_n"] += missing_eids

    df_shot_actual = int(df[df["_team"] != ""]["_is_shot_actual"].sum())
    agg_shot_actual = sum(v["shot_actual_events_n"] for v in team_agg.values())
    sanity = {
        "df_shot_actual_rows": df_shot_actual,
        "agg_shot_actual_rows": agg_shot_actual,
        "ok": (df_shot_actual == agg_shot_actual)
    }

    out_dir = Path.home() / "hpfa_runtime" / "metric_out"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        "artifact": "sequence_summary_v1",
        "input_event_rows": int(len(df)),
        "input_sequences_n": int(len(seqs)),
        "team_aggregate": team_agg,
        "sanity": sanity,
        "note": "sequence=heuristic; shot_actual strict (İsabetli/İsabetsiz Şutlar), involvement=context marker."
    }

    summary_path = out_dir / f"sequence_summary_v1__{out_tag}.summary.json"
    rows_path = out_dir / f"sequence_summary_v1__{out_tag}.jsonl"

    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    with rows_path.open("w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print("=== SEQUENCE SUMMARY OK ===")
    print(f"summary={summary_path}")
    print(f"rows={rows_path}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
