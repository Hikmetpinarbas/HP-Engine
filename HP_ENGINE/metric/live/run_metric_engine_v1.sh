#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
SEQ_JSON="${3:-}"
PAT_JSON="${4:-}"

if [ -z "$SEQ_JSON" ]; then
  SEQ_JSON="$(ls -1t "$ROOT"/_diag/sequence_v1_3_${MATCH_ID}_*_sequences.jsonl 2>/dev/null | head -n 1)"
fi

if [ -z "$PAT_JSON" ]; then
  PAT_JSON="$(ls -1t "$ROOT"/_diag/pattern_v1_1_${MATCH_ID}_*_patterns.jsonl 2>/dev/null | head -n 1)"
fi

PREFIX="$ROOT/_diag/metric_v1_${MATCH_ID}_${TS}"
BASE="${PREFIX}_base.json"
TEAM="${PREFIX}_team.json"
CONTEXT="${PREFIX}_context.json"
LOG="${PREFIX}_run.log"

{
  echo "HPFA_METRIC_V1"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "SEQ_JSON=$SEQ_JSON"
  echo "PAT_JSON=$PAT_JSON"
  echo
} > "$LOG"

if [ -z "$SEQ_JSON" ] || [ ! -f "$SEQ_JSON" ]; then
  echo "missing sequence jsonl" >> "$LOG"
  exit 1
fi

if [ -z "$PAT_JSON" ] || [ ! -f "$PAT_JSON" ]; then
  echo "missing pattern jsonl" >> "$LOG"
  exit 1
fi

python "$ROOT/HP_ENGINE/metric/live/metric_engine_v1.py" \
  "$SEQ_JSON" "$PAT_JSON" "$BASE" "$TEAM" "$CONTEXT" >> "$LOG" 2>&1

cp -f "$BASE" "$HOME/storage/downloads/HPFA_METRIC_V1_BASE_${MATCH_ID}_${TS}.json"
cp -f "$TEAM" "$HOME/storage/downloads/HPFA_METRIC_V1_TEAM_${MATCH_ID}_${TS}.json"
cp -f "$CONTEXT" "$HOME/storage/downloads/HPFA_METRIC_V1_CONTEXT_${MATCH_ID}_${TS}.json"

printf '%s\n' \
  "$BASE" \
  "$TEAM" \
  "$CONTEXT"
