#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

PREFIX="$ROOT/_diag/sequence_v1_autofind_${MATCH_ID}_${TS}"
LOG="${PREFIX}_run.log"
ENGINE="$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_fixed.py"

MATCH_ROOT="$ROOT/input/L0/${MATCH_ID}"

FUSED_CANDIDATES="$(find "$MATCH_ROOT" -maxdepth 5 -type f \
  \( -iname "*fused*canonical*events*.jsonl" -o -iname "*canonical*events*.jsonl" -o -iname "*fused*.jsonl" \) \
  2>/dev/null | sort || true)"

FUSED="$(printf '%s\n' "$FUSED_CANDIDATES" | head -n 1)"

{
  echo "HPFA_SEQUENCE_V1_AUTOFIND"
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

python "$ENGINE" "$FUSED" "$PREFIX" >> "$LOG" 2>&1

cp -f "${PREFIX}_summary.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_${MATCH_ID}_${TS}_summary.json"
cp -f "${PREFIX}_trace.txt" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_${MATCH_ID}_${TS}_trace.txt"
cp -f "$LOG" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_${MATCH_ID}_${TS}_run.log"

printf '%s\n' \
  "${PREFIX}_summary.json" \
  "${PREFIX}_trace.txt" \
  "$LOG"
