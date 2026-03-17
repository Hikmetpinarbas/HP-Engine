#!/usr/bin/env python3
import json, sys, statistics
from pathlib import Path

def read_jsonl(path: Path):
    if not path.exists():
        raise SystemExit(f"[FAIL-CLOSED] missing input: {path}")
    out = []
    with path.open("r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception as e:
                raise SystemExit(f"[FAIL-CLOSED] invalid json at line {i}: {e}")
            if not isinstance(obj, dict):
                raise SystemExit(f"[FAIL-CLOSED] line {i} is not an object")
            out.append(obj)
    if not out:
        raise SystemExit("[FAIL-CLOSED] empty jsonl")
    return out

def as_int(v, name):
    try:
        return int(v)
    except Exception:
        raise SystemExit(f"[FAIL-CLOSED] {name} not int: {v!r}")

def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None

def pctl(xs, q):
    xs = sorted([x for x in xs if x is not None])
    if not xs:
        return None
    if q <= 0:
        return float(xs[0])
    if q >= 100:
        return float(xs[-1])
    k = (len(xs) - 1) * (q / 100.0)
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    if f == c:
        return float(xs[f])
    return float(xs[f] + (xs[c] - xs[f]) * (k - f))

def main():
    if len(sys.argv) != 3:
        print("Usage: hp_engine_sequence_efficiency_v2.py <sequence_rows_jsonl> <out_tag>")
        raise SystemExit(2)

    in_jsonl = Path(sys.argv[1])
    tag = str(sys.argv[2]).strip()
    if not tag:
        raise SystemExit("[FAIL-CLOSED] out_tag empty")

    rows = read_jsonl(in_jsonl)

    need = [
        "team","sequence_id","pass_events_n","shot_actual_events_n",
        "shot_involvement_events_n","turnover_events_n","duration_s"
    ]

    teams = {}
    usable = 0
    total_shots = 0

    for r in rows:
        for k in need:
            if k not in r:
                raise SystemExit(f"[FAIL-CLOSED] missing field '{k}' in a row")

        team = str(r["team"]).strip()
        if team == "" or team.lower() in ("nan","none","null"):
            continue

        passes = as_int(r["pass_events_n"], "pass_events_n")
        shots = as_int(r["shot_actual_events_n"], "shot_actual_events_n")
        turns = as_int(r["turnover_events_n"], "turnover_events_n")
        invol = as_int(r["shot_involvement_events_n"], "shot_involvement_events_n")

        usable += 1
        total_shots += shots

        t = teams.setdefault(team, {
            "sequences_n": 0,
            "shot_sequences_n": 0,
            "no_shot_sequences_n": 0,

            "pass0_sequences_n": 0,
            "pass_ge1_sequences_n": 0,

            "passes_in_shot_seqs": [],
            "passes_in_no_shot_seqs": [],
            "passes_in_shot_seqs_nonzero": [],
            "passes_in_no_shot_seqs_nonzero": [],

            "turnovers_in_shot_seqs": [],
            "turnovers_in_no_shot_seqs": [],

            "shot_actual_total": 0,
            "shot_involvement_total": 0,
        })

        t["sequences_n"] += 1
        t["shot_actual_total"] += shots
        t["shot_involvement_total"] += invol

        if passes == 0:
            t["pass0_sequences_n"] += 1
        else:
            t["pass_ge1_sequences_n"] += 1

        if shots > 0:
            t["shot_sequences_n"] += 1
            t["passes_in_shot_seqs"].append(passes)
            t["turnovers_in_shot_seqs"].append(turns)
            if passes > 0:
                t["passes_in_shot_seqs_nonzero"].append(passes)
        else:
            t["no_shot_sequences_n"] += 1
            t["passes_in_no_shot_seqs"].append(passes)
            t["turnovers_in_no_shot_seqs"].append(turns)
            if passes > 0:
                t["passes_in_no_shot_seqs_nonzero"].append(passes)

    if not teams:
        raise SystemExit("[FAIL-CLOSED] no team rows after filtering")

    team_summary = {}
    for team, t in teams.items():
        seq = t["sequences_n"]
        shot_seq = t["shot_sequences_n"]
        share_shot = (100.0 * shot_seq / seq) if seq > 0 else None

        pass_ge1 = t["pass_ge1_sequences_n"]
        share_pass_ge1 = (100.0 * pass_ge1 / seq) if seq > 0 else None

        team_summary[team] = {
            "sequences_n": seq,
            "shot_sequences_n": shot_seq,
            "no_shot_sequences_n": t["no_shot_sequences_n"],
            "shot_sequence_share_pct": share_shot,

            "pass0_sequences_n": t["pass0_sequences_n"],
            "pass_ge1_sequences_n": pass_ge1,
            "pass_ge1_sequence_share_pct": share_pass_ge1,

            "shot_actual_total": t["shot_actual_total"],
            "shot_involvement_total": t["shot_involvement_total"],

            # klasik median (çoğu zaman 0 kalır)
            "median_passes_in_shot_sequences": med(t["passes_in_shot_seqs"]),
            "median_passes_in_no_shot_sequences": med(t["passes_in_no_shot_seqs"]),

            # anlatı için asıl değer: nonzero koşullu median
            "median_passes_in_shot_sequences_cond_nonzero": med(t["passes_in_shot_seqs_nonzero"]),
            "median_passes_in_no_shot_sequences_cond_nonzero": med(t["passes_in_no_shot_seqs_nonzero"]),

            # kuyruk: p75
            "p75_passes_in_shot_sequences": pctl(t["passes_in_shot_seqs"], 75),
            "p75_passes_in_no_shot_sequences": pctl(t["passes_in_no_shot_seqs"], 75),

            "median_turnovers_in_shot_sequences": med(t["turnovers_in_shot_seqs"]),
            "median_turnovers_in_no_shot_sequences": med(t["turnovers_in_no_shot_seqs"]),
        }

    sanity_sum = sum(v["shot_actual_total"] for v in team_summary.values())
    summary = {
        "artifact": "sequence_efficiency_v2",
        "input_rows_n": len(rows),
        "usable_rows_n": usable,
        "team_summary": team_summary,
        "sanity": {
            "total_shot_actual_from_rows": total_shots,
            "total_shot_actual_from_team_sum": sanity_sum,
            "ok": total_shots == sanity_sum
        },
        "note": "Median can be 0 because most heuristic sequences contain no pass. Use pass_ge1_share + conditional medians for narrative."
    }

    out_dir = Path.home() / "hpfa_runtime" / "metric_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"sequence_efficiency_v2__{tag}.summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== SEQUENCE EFFICIENCY V2 OK ===")
    print(f"output={out_path}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
