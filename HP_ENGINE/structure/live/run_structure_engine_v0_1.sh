#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
CANON_JSON="${3:-}"
SEQ_JSON="${4:-}"

PREFIX="$ROOT/_diag/structure_v0_1_${MATCH_ID}_${TS}"
STRUCTURES="${PREFIX}_structures.jsonl"
SUMMARY="${PREFIX}_summary.json"
TRACE="${PREFIX}_trace.txt"
LOG="${PREFIX}_run.log"

if [ -z "$CANON_JSON" ]; then
  CANON_JSON="$ROOT/input/L0/$MATCH_ID/processed/fused_canonical/fused_canonical_events_v0_2_2_constitutional.jsonl"
fi

if [ -z "$SEQ_JSON" ]; then
  SEQ_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_SEQUENCE_V1_4_3_CONSTITUTIONAL_${MATCH_ID}_*_sequences.jsonl 2>/dev/null | head -n 1)"
fi

{
  echo "HPFA_STRUCTURE_V0_1"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "CANON_JSON=$CANON_JSON"
  echo "SEQ_JSON=$SEQ_JSON"
  echo
} > "$LOG"

if [ ! -f "$CANON_JSON" ]; then
  echo "[FAIL_CLOSED] missing canonical: $CANON_JSON" >> "$LOG"
  exit 1
fi

if [ ! -f "$SEQ_JSON" ]; then
  echo "[FAIL_CLOSED] missing sequence: $SEQ_JSON" >> "$LOG"
  exit 1
fi

python3 "$ROOT/HP_ENGINE/structure/live/structure_engine_v0_1.py" \
  "$CANON_JSON" "$SEQ_JSON" "$STRUCTURES" "$SUMMARY" "$TRACE" >> "$LOG" 2>&1

for P in "$STRUCTURES" "$SUMMARY" "$TRACE"; do
  [ -f "$P" ] || { echo "[FAIL_CLOSED] missing artifact: $P" >> "$LOG"; exit 1; }
done

cp -f "$STRUCTURES" "$HOME/storage/downloads/HPFA_STRUCTURE_V0_1_${MATCH_ID}_${TS}_structures.jsonl"
cp -f "$SUMMARY"    "$HOME/storage/downloads/HPFA_STRUCTURE_V0_1_${MATCH_ID}_${TS}_summary.json"
cp -f "$TRACE"      "$HOME/storage/downloads/HPFA_STRUCTURE_V0_1_${MATCH_ID}_${TS}_trace.txt"
cp -f "$LOG"        "$HOME/storage/downloads/HPFA_STRUCTURE_V0_1_${MATCH_ID}_${TS}_run.log"

printf '%s\n' \
  "$STRUCTURES" \
  "$SUMMARY" \
  "$TRACE" \
  "$LOG"
