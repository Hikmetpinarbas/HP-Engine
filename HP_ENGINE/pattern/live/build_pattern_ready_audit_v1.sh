#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

LATEST_SEQ_JSON="$(ls -1t "$ROOT"/_diag/sequence_v1_4_${MATCH_ID}_*_sequences.jsonl 2>/dev/null | head -n 1)"
OUT_PREFIX="$ROOT/_diag/pattern_ready_audit_${MATCH_ID}_${TS}"

if [ -z "$LATEST_SEQ_JSON" ] || [ ! -f "$LATEST_SEQ_JSON" ]; then
  echo "missing latest sequence jsonl" > "${OUT_PREFIX}_run.log"
  exit 1
fi

python3 - <<'PY' "$LATEST_SEQ_JSON" "$OUT_PREFIX"
import json
import sys
from pathlib import Path
from collections import Counter

seq_path = Path(sys.argv[1])
prefix = Path(sys.argv[2])

seqs = []
with seq_path.open("r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        try:
            seqs.append(json.loads(s))
        except Exception:
            pass

type_counter = Counter()
team_counter = Counter()
event_usage = Counter()
candidate_patterns = Counter()
samples = []

for seq in seqs:
    stype = seq.get("sequence_type", "unknown")
    team = seq.get("team_id", "UNKNOWN")
    event_count = seq.get("event_count", 0)
    duration = seq.get("duration_sec")
    progression = seq.get("progression_m")

    type_counter[stype] += 1
    team_counter[team] += 1

    if event_count <= 3:
        event_usage["short_1_3"] += 1
    elif event_count <= 8:
        event_usage["medium_4_8"] += 1
    elif event_count <= 15:
        event_usage["build_9_15"] += 1
    else:
        event_usage["long_16_plus"] += 1

    if stype == "transition" and event_count <= 8:
        candidate_patterns["direct_transition_candidate"] += 1

    if stype == "open_play" and event_count >= 9 and progression is not None and progression >= 20:
        candidate_patterns["sustained_build_up_candidate"] += 1

    if stype == "open_play" and event_count >= 4 and duration is not None and duration <= 12:
        candidate_patterns["direct_attack_candidate"] += 1

    if stype == "restart_attack":
        candidate_patterns["set_piece_restart_candidate"] += 1

    if len(samples) < 40:
        samples.append({
            "sequence_id": seq.get("sequence_id"),
            "team_id": team,
            "sequence_type": stype,
            "event_count": event_count,
            "duration_sec": duration,
            "progression_m": progression,
            "start_event_id": seq.get("start_event_id"),
            "end_event_id": seq.get("end_event_id"),
        })

summary = {
    "sequence_file": str(seq_path),
    "sequence_total": len(seqs),
    "by_type": dict(type_counter),
    "by_team": dict(team_counter),
    "pattern_candidate_families": dict(candidate_patterns),
}

(prefix.parent).mkdir(parents=True, exist_ok=True)

(prefix.parent / f"{prefix.name}_summary.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

(prefix.parent / f"{prefix.name}_sequence_types.tsv").write_text(
    "sequence_type\tcount\n" + "\n".join(f"{k}\t{v}" for k, v in type_counter.most_common()),
    encoding="utf-8"
)

(prefix.parent / f"{prefix.name}_event_usage.tsv").write_text(
    "bucket\tcount\n" + "\n".join(f"{k}\t{v}" for k, v in event_usage.most_common()),
    encoding="utf-8"
)

(prefix.parent / f"{prefix.name}_candidate_patterns.tsv").write_text(
    "candidate_pattern\tcount\n" + "\n".join(f"{k}\t{v}" for k, v in candidate_patterns.most_common()),
    encoding="utf-8"
)

(prefix.parent / f"{prefix.name}_sample_sequences.json").write_text(
    json.dumps(samples, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
PY

cp -f "${OUT_PREFIX}_summary.json" "$HOME/storage/downloads/HPFA_PATTERN_READY_SUMMARY_${MATCH_ID}_${TS}.json"
cp -f "${OUT_PREFIX}_candidate_patterns.tsv" "$HOME/storage/downloads/HPFA_PATTERN_READY_CANDIDATES_${MATCH_ID}_${TS}.tsv"

printf '%s\n' \
  "${OUT_PREFIX}_summary.json" \
  "${OUT_PREFIX}_candidate_patterns.tsv"
