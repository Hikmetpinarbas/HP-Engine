#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

SEQ_JSON="$(ls -1t "$ROOT"/_diag/sequence_v1_4_${MATCH_ID}_*_sequences.jsonl 2>/dev/null | head -n 1)"
REG="$ROOT/HP_ENGINE/pattern/live/pattern_registry_v1.json"

PREFIX="$ROOT/_diag/pattern_v1_${MATCH_ID}_${TS}"
PATTERNS="${PREFIX}_patterns.jsonl"
EVIDENCE="${PREFIX}_evidence.jsonl"
SUMMARY="${PREFIX}_summary.json"
LOG="${PREFIX}_run.log"

{
  echo "HPFA_PATTERN_V1"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "SEQ_JSON=$SEQ_JSON"
  echo "REGISTRY=$REG"
  echo
} > "$LOG"

if [ -z "$SEQ_JSON" ] || [ ! -f "$SEQ_JSON" ]; then
  echo "missing latest sequence jsonl" >> "$LOG"
  exit 1
fi

if [ ! -f "$REG" ]; then
  echo "missing registry json" >> "$LOG"
  exit 1
fi

python "$ROOT/HP_ENGINE/pattern/live/pattern_engine_v1.py" \
  "$SEQ_JSON" "$REG" "$PATTERNS" "$EVIDENCE" > "$SUMMARY" 2>> "$LOG"

cp -f "$SUMMARY" "$HOME/storage/downloads/HPFA_PATTERN_V1_SUMMARY_${MATCH_ID}_${TS}.json"
cp -f "$PATTERNS" "$HOME/storage/downloads/HPFA_PATTERN_V1_PATTERNS_${MATCH_ID}_${TS}.jsonl"
cp -f "$EVIDENCE" "$HOME/storage/downloads/HPFA_PATTERN_V1_EVIDENCE_${MATCH_ID}_${TS}.jsonl"

printf '%s\n' \
  "$SUMMARY" \
  "$PATTERNS" \
  "$EVIDENCE"
