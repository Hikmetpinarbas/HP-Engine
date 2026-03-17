#!/usr/bin/env python3
import json
import sys
import time

BREAK_TYPES = {
    "shot", "foul", "out", "offside", "corner", "throw_in",
    "goal_kick", "free_kick", "penalty", "kick_off",
    "half_end", "full_end"
}

TRANSITION_GAIN_TYPES = {
    "recovery", "interception", "tackle_won", "turnover_won", "ball_recovery"
}

DUEL_LIKE_TYPES = {
    "duel", "aerial_duel", "tackle", "challenge"
}

PASS_LIKE_TYPES = {
    "pass", "cross", "cutback", "switch_pass"
}

PROGRESSION_LIKE_TYPES = {
    "carry", "dribble", "progressive_run"
}


def usage(code=0):
    print("USAGE: hp_sequence_engine.py <mid> <canonical_json> <out_json>")
    raise SystemExit(code)


def block(msg):
    print("BLOCK:", msg)
    raise SystemExit(2)


def norm_type(ev):
    return (ev.get("event_type") or ev.get("type") or ev.get("action") or "").strip().lower()


def norm_team(ev):
    return (ev.get("team_id") or ev.get("team") or "").strip()


def fnum(x):
    if x is None:
        return None
    s = str(x).strip()
    if s == "":
        return None
    try:
        return float(s)
    except Exception:
        return None


def xy(ev):
    x = fnum(ev.get("x"))
    y = fnum(ev.get("y"))

    if x is None:
        x = fnum(ev.get("start_x"))
    if y is None:
        y = fnum(ev.get("start_y"))

    return x, y


def end_xy(ev):
    x = fnum(ev.get("end_x"))
    y = fnum(ev.get("end_y"))
    if x is None or y is None:
        sx, sy = xy(ev)
        return sx, sy
    return x, y


def ts(ev):
    candidates = [
        ev.get("timestamp"),
        ev.get("time_seconds"),
        ev.get("sec"),
        ev.get("seconds"),
    ]

    for v in candidates:
        if v is None:
            continue
        try:
            return float(str(v).strip())
        except Exception:
            pass

    minute = fnum(ev.get("minute"))
    second = fnum(ev.get("second"))
    if minute is not None or second is not None:
        return float((minute or 0.0) * 60.0 + (second or 0.0))

    period_minute = fnum(ev.get("match_minute"))
    period_second = fnum(ev.get("match_second"))
    if period_minute is not None or period_second is not None:
        return float((period_minute or 0.0) * 60.0 + (period_second or 0.0))

    return None


def zone_id(x, y, gx=6, gy=4):
    if x is None or y is None:
        return -1
    if not (0.0 <= x <= 100.0 and 0.0 <= y <= 100.0):
        return -1
    ix = min(gx - 1, int((x / 100.0) * gx))
    iy = min(gy - 1, int((y / 100.0) * gy))
    return iy * gx + ix


def progression(seq):
    starts = []
    ends = []

    for e in seq:
        sx, _ = xy(e)
        ex, _ = end_xy(e)
        if sx is not None:
            starts.append(sx)
        if ex is not None:
            ends.append(ex)

    if not starts or not ends:
        return 0.0

    return float(ends[-1] - starts[0])


def duration(seq):
    vals = [ts(e) for e in seq]
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return 0.0
    return float(max(vals) - min(vals))


def is_break(ev):
    t = norm_type(ev)
    if t in BREAK_TYPES:
        return True

    q = ev.get("qualifiers") or {}
    qtxt = json.dumps(q, ensure_ascii=False).lower()
    if t == "pass" and ("clear" in qtxt or "clearance" in qtxt):
        return True

    return False


def is_transition_gain(ev):
    t = norm_type(ev)
    if t in TRANSITION_GAIN_TYPES:
        return True

    q = ev.get("qualifiers") or {}
    qtxt = json.dumps(q, ensure_ascii=False).lower()
    if "interception" in qtxt or "recovery" in qtxt or "turnover" in qtxt:
        return True

    return False


def detect_boundary_reason(prev_ev, ev, cur_team):
    team = norm_team(ev)
    etype = norm_type(ev)

    if cur_team is not None and team and team != cur_team:
        if is_transition_gain(ev):
            return "team_switch_transition_gain"
        return "team_switch"

    if is_break(ev):
        return f"break_event:{etype or 'unknown'}"

    return None


def summarize(seq, sid, mid, boundary_reason=None):
    first = seq[0]
    last = seq[-1]

    team = norm_team(first)
    types = [norm_type(e) for e in seq]

    passes = sum(1 for t in types if t in PASS_LIKE_TYPES)
    shots = sum(1 for t in types if t == "shot")
    duels = sum(1 for t in types if t in DUEL_LIKE_TYPES)
    carries = sum(1 for t in types if t in PROGRESSION_LIKE_TYPES)
    recoveries = sum(1 for t in types if t in TRANSITION_GAIN_TYPES)

    prog = progression(seq)
    dur = duration(seq)

    x0, y0 = xy(first)
    x1, y1 = end_xy(last)
    z0 = zone_id(x0, y0)
    z1 = zone_id(x1, y1)

    start_time = ts(first)
    end_time = ts(last)
    terminal_event_type = norm_type(last)

    transition_flag = recoveries > 0 or str(boundary_reason or "").startswith("team_switch_transition_gain")

    if shots > 0 and prog >= 12:
        stype = "attack_to_shot"
    elif transition_flag and prog >= 15:
        stype = "transition_attack"
    elif prog >= 20 and dur <= 15 and (passes + carries) >= 2:
        stype = "direct_attack"
    elif passes >= 4 and dur >= 10:
        stype = "sustained_possession"
    elif duels >= 2 and dur <= 10:
        stype = "contested_phase"
    else:
        stype = "build_up_or_recycle"

    return {
        "sequence_id": sid,
        "match_id": mid,
        "team_id": team,
        "start_event_id": first.get("event_id"),
        "end_event_id": last.get("event_id"),
        "event_count": len(seq),
        "duration": round(dur, 3),
        "start_time": round(start_time, 3) if start_time is not None else None,
        "end_time": round(end_time, 3) if end_time is not None else None,
        "passes": passes,
        "shots": shots,
        "duels": duels,
        "carries": carries,
        "recoveries": recoveries,
        "progression_x": round(prog, 3),
        "start_zone": z0,
        "end_zone": z1,
        "terminal_event_type": terminal_event_type,
        "boundary_reason": boundary_reason or "end_of_stream",
        "transition_flag": bool(transition_flag),
        "sequence_type": stype
    }


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        usage(0)
    if len(argv) < 3:
        usage(1)

    mid, inp, out = argv[:3]

    with open(inp, "r", encoding="utf-8") as f:
        d = json.load(f)

    events = d.get("events")
    if not isinstance(events, list) or not events:
        block("canonical input has no events[]")

    sequences_raw = []
    current = []
    cur_team = None

    for ev in events:
        team = norm_team(ev)

        if cur_team is None:
            cur_team = team

        reason = detect_boundary_reason(current[-1] if current else None, ev, cur_team)

        if reason == "team_switch" or reason == "team_switch_transition_gain":
            if current:
                sequences_raw.append((current, reason))
            current = [ev]
            cur_team = team
            continue

        current.append(ev)

        if reason and reason.startswith("break_event:"):
            sequences_raw.append((current, reason))
            current = []
            cur_team = None

    if current:
        sequences_raw.append((current, "end_of_stream"))

    sequences = [
        summarize(seq, i + 1, mid, boundary_reason=reason)
        for i, (seq, reason) in enumerate(sequences_raw)
    ]

    out_payload = {
        "schema": "HPFA_SEQUENCE_MODEL_V3",
        "mid": mid,
        "source": inp,
        "created_at_unix": int(time.time()),
        "stats": {
            "events_in": len(events),
            "sequences_out": len(sequences),
            "team_switch_boundaries": sum(1 for _, r in sequences_raw if str(r).startswith("team_switch")),
            "break_event_boundaries": sum(1 for _, r in sequences_raw if str(r).startswith("break_event:"))
        },
        "sequences": sequences
    }

    with open(out, "w", encoding="utf-8") as f:
        json.dump(out_payload, f, ensure_ascii=False, indent=2)

    print("OK: wrote", out)
    print("OK: events_in=", len(events))
    print("OK: sequences_out=", len(sequences))


if __name__ == "__main__":
    main()
