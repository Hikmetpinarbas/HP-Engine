#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
SEQ_JSON="${3:-}"

PREFIX="$ROOT/_diag/pattern_v1_2_${MATCH_ID}_${TS}"
PATTERNS="${PREFIX}_patterns.jsonl"
EVIDENCE="${PREFIX}_evidence.jsonl"
OVERLAP="${PREFIX}_overlap.jsonl"
SUMMARY="${PREFIX}_summary.json"
LOG="${PREFIX}_run.log"

if [ -z "$SEQ_JSON" ]; then
  SEQ_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_*_sequences.jsonl 2>/dev/null | head -n 1)"
fi

{
  echo "HPFA_PATTERN_V1_2"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "SEQ_JSON=$SEQ_JSON"
  echo
} > "$LOG"

if [ -z "$SEQ_JSON" ] || [ ! -f "$SEQ_JSON" ]; then
  echo "[FAIL_CLOSED] missing sequence jsonl: $SEQ_JSON" >> "$LOG"
  exit 1
fi

python3 "$ROOT/HP_ENGINE/pattern/live/pattern_engine_v1_2.py" \
  "$SEQ_JSON" "$PATTERNS" "$EVIDENCE" "$OVERLAP" > "$SUMMARY" 2>> "$LOG"

for P in "$PATTERNS" "$EVIDENCE" "$OVERLAP" "$SUMMARY"; do
  [ -f "$P" ] || { echo "[FAIL_CLOSED] missing artifact: $P" >> "$LOG"; exit 1; }
done

cp -f "$SUMMARY"  "$HOME/storage/downloads/HPFA_PATTERN_V1_2_SUMMARY_${MATCH_ID}_${TS}.json"
cp -f "$PATTERNS" "$HOME/storage/downloads/HPFA_PATTERN_V1_2_PATTERNS_${MATCH_ID}_${TS}.jsonl"
cp -f "$EVIDENCE" "$HOME/storage/downloads/HPFA_PATTERN_V1_2_EVIDENCE_${MATCH_ID}_${TS}.jsonl"
cp -f "$OVERLAP"  "$HOME/storage/downloads/HPFA_PATTERN_V1_2_OVERLAP_${MATCH_ID}_${TS}.jsonl"
cp -f "$LOG"      "$HOME/storage/downloads/HPFA_PATTERN_V1_2_RUNLOG_${MATCH_ID}_${TS}.txt"

printf '%s\n' \
  "$SUMMARY" \
  "$PATTERNS" \
  "$EVIDENCE" \
  "$OVERLAP" \
  "$LOG"
