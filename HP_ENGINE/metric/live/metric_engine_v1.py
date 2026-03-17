#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            try:
                rows.append(json.loads(s))
            except Exception:
                pass
    return rows

def safe_num(v):
    try:
        if v is None:
            return None
        return float(v)
    except Exception:
        return None

def round_or_none(v, nd=3):
    return None if v is None else round(v, nd)

def main():
    if len(sys.argv) != 6:
        print("usage: metric_engine_v1.py <sequence_jsonl> <pattern_jsonl> <base_out> <team_out> <context_out>", file=sys.stderr)
        sys.exit(1)

    seq_path = Path(sys.argv[1])
    pat_path = Path(sys.argv[2])
    base_out = Path(sys.argv[3])
    team_out = Path(sys.argv[4])
    context_out = Path(sys.argv[5])

    seqs = load_jsonl(seq_path)
    pats = load_jsonl(pat_path)

    # keep only valid teams
    seqs = [s for s in seqs if s.get("team_id") not in (None, "", "UNKNOWN_TEAM")]
    pats = [p for p in pats if p.get("team_id") not in (None, "", "UNKNOWN_TEAM")]

    teams = sorted(set([s["team_id"] for s in seqs] + [p["team_id"] for p in pats]))

    seqs_by_team = defaultdict(list)
    pats_by_team = defaultdict(list)

    for s in seqs:
        seqs_by_team[s["team_id"]].append(s)
    for p in pats:
        pats_by_team[p["team_id"]].append(p)

    sequence_total = len(seqs)
    pattern_total = len(pats)

    base = {
        "match_id": seqs[0]["match_id"] if seqs else (pats[0]["match_id"] if pats else None),
        "sequence_total": sequence_total,
        "pattern_total": pattern_total,
        "teams": teams
    }

    team_metrics = {}
    for team in teams:
        srows = seqs_by_team.get(team, [])
        prows = pats_by_team.get(team, [])

        seq_count = len(srows)
        pat_count = len(prows)

        durations = [safe_num(s.get("duration_sec")) for s in srows]
        durations = [d for d in durations if d is not None]

        progressions = [safe_num(s.get("progression_m")) for s in srows]
        progressions = [p for p in progressions if p is not None]

        event_counts = [safe_num(s.get("event_count")) for s in srows]
        event_counts = [e for e in event_counts if e is not None]

        seq_type_counter = Counter(s.get("sequence_type", "unknown") for s in srows)
        pat_type_counter = Counter(p.get("pattern_type", "unknown") for p in prows)

        open_play_sequences = seq_type_counter.get("open_play", 0)
        transition_sequences = seq_type_counter.get("transition", 0)
        restart_sequences = seq_type_counter.get("restart_attack", 0)

        sustained_build_up = pat_type_counter.get("sustained_build_up", 0)
        direct_attack = pat_type_counter.get("direct_attack", 0)
        direct_transition = pat_type_counter.get("direct_transition", 0)
        set_piece_restart = pat_type_counter.get("set_piece_restart", 0)

        team_metrics[team] = {
            "sequence_count": seq_count,
            "pattern_count": pat_count,
            "avg_sequence_duration_sec": round_or_none(sum(durations) / len(durations) if durations else None),
            "avg_sequence_progression_m": round_or_none(sum(progressions) / len(progressions) if progressions else None),
            "avg_events_per_sequence": round_or_none(sum(event_counts) / len(event_counts) if event_counts else None),

            "sequence_mix": {
                "open_play": open_play_sequences,
                "transition": transition_sequences,
                "restart_attack": restart_sequences
            },

            "pattern_mix": {
                "sustained_build_up": sustained_build_up,
                "direct_attack": direct_attack,
                "direct_transition": direct_transition,
                "set_piece_restart": set_piece_restart
            },

            "style_rates": {
                "build_up_share_of_patterns": round_or_none(sustained_build_up / pat_count if pat_count else 0),
                "direct_attack_share_of_patterns": round_or_none(direct_attack / pat_count if pat_count else 0),
                "direct_transition_share_of_patterns": round_or_none(direct_transition / pat_count if pat_count else 0),
                "restart_share_of_patterns": round_or_none(set_piece_restart / pat_count if pat_count else 0),
                "pattern_per_sequence": round_or_none(pat_count / seq_count if seq_count else 0),
                "high_progression_sequence_share": round_or_none(
                    sum(1 for s in srows if safe_num(s.get("progression_m")) is not None and safe_num(s.get("progression_m")) >= 20) / seq_count
                    if seq_count else 0
                )
            }
        }

    # context layer: compare teams
    context = {
        "comparison": {}
    }

    if len(teams) == 2:
        a, b = teams[0], teams[1]
        am = team_metrics[a]
        bm = team_metrics[b]

        context["comparison"] = {
            "team_a": a,
            "team_b": b,
            "sequence_count_delta": am["sequence_count"] - bm["sequence_count"],
            "pattern_count_delta": am["pattern_count"] - bm["pattern_count"],
            "avg_sequence_duration_delta": round_or_none(
                (am["avg_sequence_duration_sec"] or 0) - (bm["avg_sequence_duration_sec"] or 0)
            ),
            "avg_sequence_progression_delta": round_or_none(
                (am["avg_sequence_progression_m"] or 0) - (bm["avg_sequence_progression_m"] or 0)
            ),
            "build_up_share_delta": round_or_none(
                (am["style_rates"]["build_up_share_of_patterns"] or 0) - (bm["style_rates"]["build_up_share_of_patterns"] or 0)
            ),
            "direct_attack_share_delta": round_or_none(
                (am["style_rates"]["direct_attack_share_of_patterns"] or 0) - (bm["style_rates"]["direct_attack_share_of_patterns"] or 0)
            ),
            "direct_transition_share_delta": round_or_none(
                (am["style_rates"]["direct_transition_share_of_patterns"] or 0) - (bm["style_rates"]["direct_transition_share_of_patterns"] or 0)
            )
        }

    base_out.write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    team_out.write_text(json.dumps(team_metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    context_out.write_text(json.dumps(context, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
