#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from statistics import mean

in_seq = Path(sys.argv[1])
out_seq = Path(sys.argv[2])
out_sum = Path(sys.argv[3])
out_trace = Path(sys.argv[4])

if not in_seq.exists():
    raise SystemExit(f"MISSING_INPUT={in_seq}")

rows = []
with in_seq.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        rows.append(json.loads(s))

def is_micro(seq):
    ec = int(seq.get("event_count", 0) or 0)
    dur = float(seq.get("duration_sec", 0) or 0)
    return ec < 2 or dur <= 1.5

def protected(seq):
    st = seq.get("sequence_type")
    sf = seq.get("constitutional_start_family")
    ef = seq.get("constitutional_end_family")
    if st in {"direct_attack", "direct_transition"}:
        return True
    if sf in {"BALL_REGAIN", "RESTART_INITIATION", "TERMINAL_ATTEMPT"}:
        return True
    if ef in {"TERMINAL_ATTEMPT"}:
        return True
    return False

def merge_compatible(a, b):
    if a is None or b is None:
        return False
    ta = str(a.get("team_id"))
    tb = str(b.get("team_id"))
    if ta != tb:
        return False

    sa = a.get("sequence_type")
    sb = b.get("sequence_type")
    allowed = {
        ("open_play", "open_play"),
        ("restart_attack", "open_play"),
        ("open_play", "restart_attack"),
        ("transition", "open_play"),
        ("open_play", "transition"),
    }
    if (sa, sb) not in allowed and sa != sb:
        return False

    return True

def absorb(base, extra, reason):
    base["end_event_id"] = extra.get("end_event_id")
    base["end_sec"] = extra.get("end_sec")
    base["duration_sec"] = round(
        float(base.get("end_sec", base.get("duration_sec", 0)) or 0) -
        float(base.get("start_sec", 0) or 0), 3
    )
    base["event_count"] = int(base.get("event_count", 0) or 0) + int(extra.get("event_count", 0) or 0)
    base["family_chain"] = list(base.get("family_chain", [])) + list(extra.get("family_chain", []))
    base["event_ids"] = list(base.get("event_ids", [])) + list(extra.get("event_ids", []))
    base["constitutional_end_family"] = extra.get("constitutional_end_family")
    bt = base.get("boundary_trigger", "")
    base["boundary_trigger"] = f"{bt}|MICRO_CLEANUP:{reason}".strip("|")
    return base

trace = []
alive = [dict(r) for r in rows]
removed = set()

for idx, seq in enumerate(alive):
    if idx in removed:
        continue
    if not is_micro(seq):
        continue
    if protected(seq):
        trace.append(f"KEEP_PROTECTED_MICRO\tseq={seq.get('sequence_id')}")
        continue

    prev_idx = idx - 1 if idx - 1 >= 0 and (idx - 1) not in removed else None
    next_idx = idx + 1 if idx + 1 < len(alive) and (idx + 1) not in removed else None

    prev_seq = alive[prev_idx] if prev_idx is not None else None
    next_seq = alive[next_idx] if next_idx is not None else None

    merged = False

    if prev_seq is not None and not protected(prev_seq) and merge_compatible(prev_seq, seq):
        absorb(prev_seq, seq, "MERGED_INTO_PREV")
        removed.add(idx)
        trace.append(f"MERGE_PREV\tmicro_seq={seq.get('sequence_id')}\tinto={prev_seq.get('sequence_id')}")
        merged = True

    if not merged and next_seq is not None and not protected(next_seq) and merge_compatible(seq, next_seq):
        # seq absorbs into next; keep next and remove current
        next_seq["start_event_id"] = seq.get("start_event_id")
        next_seq["start_sec"] = seq.get("start_sec")
        next_seq["duration_sec"] = round(
            float(next_seq.get("end_sec", 0) or 0) - float(next_seq.get("start_sec", 0) or 0), 3
        )
        next_seq["event_count"] = int(next_seq.get("event_count", 0) or 0) + int(seq.get("event_count", 0) or 0)
        next_seq["family_chain"] = list(seq.get("family_chain", [])) + list(next_seq.get("family_chain", []))
        next_seq["event_ids"] = list(seq.get("event_ids", [])) + list(next_seq.get("event_ids", []))
        next_seq["constitutional_start_family"] = seq.get("constitutional_start_family")
        bt = next_seq.get("boundary_trigger", "")
        next_seq["boundary_trigger"] = f"{bt}|MICRO_CLEANUP:MERGED_INTO_NEXT".strip("|")
        removed.add(idx)
        trace.append(f"MERGE_NEXT\tmicro_seq={seq.get('sequence_id')}\tinto={next_seq.get('sequence_id')}")
        merged = True

    if not merged:
        trace.append(f"UNRESOLVED_MICRO\tseq={seq.get('sequence_id')}")

clean = [r for i, r in enumerate(alive) if i not in removed]

# resequence IDs for consistency
for n, seq in enumerate(clean, start=1):
    seq["sequence_id"] = n
    seq["possession_id"] = n

with out_seq.open("w", encoding="utf-8") as f:
    for row in clean:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

by_team = {}
by_type = {}
durations = []
counts = []

for s in clean:
    by_team[str(s.get("team_id"))] = by_team.get(str(s.get("team_id")), 0) + 1
    by_type[s.get("sequence_type")] = by_type.get(s.get("sequence_type"), 0) + 1
    durations.append(float(s.get("duration_sec", 0) or 0))
    counts.append(int(s.get("event_count", 0) or 0))

summary = {
    "sequence_total": len(clean),
    "by_team": by_team,
    "by_type": by_type,
    "avg_events_per_sequence": round(mean(counts), 3) if counts else 0,
    "avg_duration_sec": round(mean(durations), 3) if durations else 0,
    "duration_known_sequences": len(durations),
    "cleanup_removed_sequences": len(removed),
}

out_sum.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
out_trace.write_text("\n".join(trace) + "\n", encoding="utf-8")
print(out_seq)
print(out_sum)
print(out_trace)
