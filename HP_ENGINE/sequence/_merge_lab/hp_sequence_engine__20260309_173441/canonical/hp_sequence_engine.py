import json, sys, math, time

MID = sys.argv[1]
INP = sys.argv[2]
OUT = sys.argv[3]

BREAK_TYPES = {
    "shot","foul","out","offside","corner","throw_in","goal_kick","free_kick","penalty",
    "kick_off","half_end","full_end"
}

def block(msg):
    print("BLOCK:", msg)
    raise SystemExit(2)

def norm_type(ev):
    t = (ev.get("event_type") or ev.get("type") or ev.get("action") or "").strip().lower()
    return t

def norm_team(ev):
    return (ev.get("team_id") or ev.get("team") or "").strip()

def fnum(x):
    if x is None: return None
    s = str(x).strip()
    if s == "": return None
    try: return float(s)
    except: return None

def xy(ev):
    x = fnum(ev.get("x"))
    y = fnum(ev.get("y"))
    return x, y

def ts(ev):
    # timestamp could be numeric or string; keep raw + float if possible
    v = ev.get("timestamp")
    if v is None: return None
    try: return float(str(v).strip())
    except: return None

def is_break(ev):
    t = norm_type(ev)
    if t in BREAK_TYPES:
        return True
    # defensive clearance heuristic if qualifiers contain something like "clear" / "clearance"
    q = ev.get("qualifiers") or {}
    qtxt = json.dumps(q, ensure_ascii=False).lower()
    if t == "pass" and ("clear" in qtxt or "clearance" in qtxt):
        return True
    return False

def zone_id(x, y, gx=6, gy=4):
    # 0..100 => grid zones (gx*gy). If missing, return -1
    if x is None or y is None: return -1
    if not (0.0 <= x <= 100.0 and 0.0 <= y <= 100.0): return -1
    ix = min(gx-1, int((x/100.0)*gx))
    iy = min(gy-1, int((y/100.0)*gy))
    return iy*gx + ix

def progression(seq):
    # simple progression: end_x - start_x (team-agnostic; later invert for away if needed)
    xs = [xy(e)[0] for e in seq]
    xs = [v for v in xs if v is not None]
    if len(xs) < 2: return 0.0
    return float(xs[-1] - xs[0])

def duration(seq):
    ts_list = [ts(e) for e in seq]
    ts_list = [v for v in ts_list if v is not None]
    if len(ts_list) < 2: return 0.0
    return float(max(ts_list) - min(ts_list))

def summarize(seq, sid):
    team = norm_team(seq[0])
    types = [norm_type(e) for e in seq]
    passes = sum(1 for t in types if t == "pass")
    shots = sum(1 for t in types if t == "shot")
    duels = sum(1 for t in types if t == "duel")
    prog = progression(seq)
    dur = duration(seq)

    x0,y0 = xy(seq[0]); x1,y1 = xy(seq[-1])
    z0 = zone_id(x0,y0); z1 = zone_id(x1,y1)

    # coarse classification (v1): refine later with triggers
    if shots > 0 and prog > 15:
        stype = "attack_to_shot"
    elif prog > 20 and dur < 12:
        stype = "direct_attack"
    elif passes >= 4 and dur >= 10:
        stype = "sustained_possession"
    elif duels >= 2 and dur < 8:
        stype = "contested_phase"
    else:
        stype = "build_up_or_recycle"

    return {
        "sequence_id": sid,
        "match_id": MID,
        "team_id": team,
        "start_event_id": seq[0].get("event_id"),
        "end_event_id": seq[-1].get("event_id"),
        "event_count": len(seq),
        "duration": round(dur, 3),
        "passes": passes,
        "shots": shots,
        "progression_x": round(prog, 3),
        "start_zone": z0,
        "end_zone": z1,
        "sequence_type": stype
    }

def main():
    d = json.load(open(INP, "r", encoding="utf-8"))
    events = d.get("events")
    if not isinstance(events, list) or len(events) == 0:
        block("canonical input has no events[]")

    sequences = []
    cur = []
    cur_team = None
    sid = 0

    for ev in events:
        team = norm_team(ev)
        if cur_team is None:
            cur_team = team

        # boundary on possession change
        if team != cur_team and len(cur) > 0:
            sequences.append(cur)
            cur = []
            cur_team = team

        cur.append(ev)

        # boundary on break event
        if is_break(ev) and len(cur) > 0:
            sequences.append(cur)
            cur = []
            cur_team = None

    if len(cur) > 0:
        sequences.append(cur)

    out = {
        "schema": "HPFA_SEQUENCE_MODEL_V2",
        "mid": MID,
        "source": INP,
        "created_at_unix": int(time.time()),
        "stats": {
            "events_in": len(events),
            "sequences_out": len(sequences)
        },
        "sequences": [summarize(seq, i+1) for i,seq in enumerate(sequences)]
    }

    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("OK: wrote", OUT)
    print("OK: events_in=", len(events))
    print("OK: sequences_out=", len(sequences))

if __name__ == "__main__":
    main()
