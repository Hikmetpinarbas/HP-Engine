import json, sys, time, math

MID = sys.argv[1]
CAN = sys.argv[2]
SEQ = sys.argv[3]
OUT = sys.argv[4]

def etype(ev):
    return (ev.get("event_type") or ev.get("type") or ev.get("action") or "").strip().lower()

def main():
    canon = json.load(open(CAN, "r", encoding="utf-8"))
    seqd = json.load(open(SEQ, "r", encoding="utf-8"))

    events = canon.get("events") or []
    sequences = seqd.get("sequences") or []

    total_events = len(events)
    total_sequences = len(sequences)

    passes = sum(1 for e in events if etype(e) == "pass")
    shots = sum(1 for e in events if etype(e) == "shot")

    seq_dur = [s.get("duration",0.0) for s in sequences if isinstance(s.get("duration"), (int,float))]
    avg_seq_dur = (sum(seq_dur)/len(seq_dur)) if seq_dur else 0.0

    prog = [abs(s.get("progression_x",0.0)) for s in sequences if isinstance(s.get("progression_x"), (int,float))]
    avg_prog = (sum(prog)/len(prog)) if prog else 0.0

    direct = sum(1 for s in sequences if s.get("sequence_type") == "direct_attack")
    sustained = sum(1 for s in sequences if s.get("sequence_type") == "sustained_possession")

    out = {
        "schema": "HPFA_METRICS_V2",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "metrics": {
            "events_total": total_events,
            "sequences_total": total_sequences,
            "passes_total": passes,
            "shots_total": shots,
            "avg_sequence_duration": round(avg_seq_dur, 3),
            "avg_sequence_progression_x": round(avg_prog, 3),
            "direct_attack_sequence_rate": round(direct / max(total_sequences,1), 4),
            "sustained_possession_sequence_rate": round(sustained / max(total_sequences,1), 4),
            "shots_per_sequence": round(shots / max(total_sequences,1), 4),
            "passes_per_sequence": round(passes / max(total_sequences,1), 4),
        }
    }

    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("OK: wrote", OUT)
    print("OK: metrics=", len(out["metrics"]))

if __name__ == "__main__":
    main()
