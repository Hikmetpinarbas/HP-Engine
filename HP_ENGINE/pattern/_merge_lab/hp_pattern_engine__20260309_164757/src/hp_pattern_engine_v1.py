import json, sys, time

MID = sys.argv[1]
SEQ = sys.argv[2]
GRF = sys.argv[3]
OUT = sys.argv[4]

def main():
    seqd = json.load(open(SEQ, "r", encoding="utf-8"))
    grfd = json.load(open(GRF, "r", encoding="utf-8"))

    sequences = seqd.get("sequences") or []
    nodes = grfd.get("nodes") or []
    edges = grfd.get("edges") or []

    # Simple signals
    seq_count = len(sequences)
    direct = sum(1 for s in sequences if s.get("sequence_type") == "direct_attack")
    sustained = sum(1 for s in sequences if s.get("sequence_type") == "sustained_possession")
    to_shot = sum(1 for s in sequences if s.get("shots",0) > 0)

    # hub heuristic: if a few nodes dominate touches => side overload / fixed channel
    top_nodes = nodes[:6]
    top_touch = sum(n.get("touches",0) for n in top_nodes)
    all_touch = sum(n.get("touches",0) for n in nodes) or 1
    concentration = top_touch / all_touch

    patterns = []
    if seq_count > 0 and (direct / max(seq_count,1)) > 0.25:
        patterns.append({"pattern":"direct_play_bias", "strength": round(direct/seq_count, 3)})

    if seq_count > 0 and (sustained / max(seq_count,1)) > 0.30:
        patterns.append({"pattern":"positional_possession_bias", "strength": round(sustained/seq_count, 3)})

    if seq_count > 0 and (to_shot / max(seq_count,1)) > 0.12:
        patterns.append({"pattern":"shot_conversion_sequences", "strength": round(to_shot/seq_count, 3)})

    if concentration > 0.45:
        patterns.append({"pattern":"channel_concentration_overload", "strength": round(concentration, 3)})

    out = {
        "schema": "HPFA_PATTERN_SET_V1",
        "mid": MID,
        "created_at_unix": int(time.time()),
        "inputs": {"sequences": SEQ, "graph": GRF},
        "patterns": patterns
    }

    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("OK: wrote", OUT)
    print("OK: patterns=", len(patterns))

if __name__ == "__main__":
    main()
