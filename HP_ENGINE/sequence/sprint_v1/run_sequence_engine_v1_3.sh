#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
FUSED="${3:-}"

ENGINE="$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_3.py"
MATCH_ROOT="$ROOT/input/L0/${MATCH_ID}"
PREFIX="$ROOT/_diag/sequence_v1_3_${MATCH_ID}_${TS}"
LOG="${PREFIX}_run.log"

if [ -z "$FUSED" ]; then
  FUSED_CANDIDATES="$(find "$MATCH_ROOT" -maxdepth 5 -type f \
    \( -iname "*fused*canonical*events*.jsonl" -o -iname "*canonical*events*.jsonl" -o -iname "*fused*.jsonl" \) \
    2>/dev/null | sort || true)"
  FUSED="$(printf '%s\n' "$FUSED_CANDIDATES" | tail -n 1)"
else
  FUSED_CANDIDATES="$FUSED"
fi

{
  echo "HPFA_SEQUENCE_V1_3"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "MATCH_ROOT=$MATCH_ROOT"
  echo "ENGINE=$ENGINE"
  echo
  echo "== FUSED CANDIDATES =="
  printf '%s\n' "$FUSED_CANDIDATES"
  echo
  echo "== SELECTED FUSED =="
  echo "$FUSED"
  echo
} > "$LOG"

if [ ! -f "$ENGINE" ]; then
  echo "missing engine: $ENGINE" >> "$LOG"
  exit 1
fi

if [ -z "$FUSED" ] || [ ! -f "$FUSED" ]; then
  echo "no fused canonical jsonl found under: $MATCH_ROOT" >> "$LOG"
  exit 1
fi

if [ ! -s "$FUSED" ]; then
  echo "[FAIL_CLOSED] fused file missing or empty: $FUSED" >> "$LOG"
  exit 1
fi

python "$ENGINE" "$FUSED" "$PREFIX" >> "$LOG" 2>&1

SUMMARY="${PREFIX}_summary.json"
TRACE="${PREFIX}_trace.txt"

SEQ_JSON=""
for CAND in \
  "${PREFIX}_sequences.jsonl" \
  "${PREFIX}.sequences.jsonl" \
  "${PREFIX}.jsonl" \
  "${PREFIX}_sequence.jsonl"
do
  if [ -f "$CAND" ] && [ -s "$CAND" ]; then
    SEQ_JSON="$CAND"
    break
  fi
done

if [ ! -f "$SUMMARY" ]; then
  echo "[FAIL_CLOSED] summary missing: $SUMMARY" >> "$LOG"
  exit 1
fi

if [ ! -f "$TRACE" ]; then
  echo "[FAIL_CLOSED] trace missing: $TRACE" >> "$LOG"
  exit 1
fi

if [ -z "$SEQ_JSON" ]; then
  echo "[FAIL_CLOSED] sequence artifact missing. expected one of:" >> "$LOG"
  echo "  ${PREFIX}_sequences.jsonl" >> "$LOG"
  echo "  ${PREFIX}.sequences.jsonl" >> "$LOG"
  echo "  ${PREFIX}.jsonl" >> "$LOG"
  echo "  ${PREFIX}_sequence.jsonl" >> "$LOG"
  exit 1
fi

cp -f "$SUMMARY" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_3_${MATCH_ID}_${TS}_summary.json"
cp -f "$TRACE" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_3_${MATCH_ID}_${TS}_trace.txt"
cp -f "$LOG" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_3_${MATCH_ID}_${TS}_run.log"
cp -f "$SEQ_JSON" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_3_${MATCH_ID}_${TS}_sequences.jsonl"

printf '%s\n' \
  "$SUMMARY" \
  "$TRACE" \
  "$LOG" \
  "$SEQ_JSON"
