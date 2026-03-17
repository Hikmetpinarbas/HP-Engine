#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

FUSED="$ROOT/input/L0/${MATCH_ID}/processed/fused_canonical_events_v0_1.jsonl"
PREFIX="$ROOT/_diag/sequence_v1_fixed_${MATCH_ID}_${TS}"
LOG="${PREFIX}_run.log"

if [ ! -f "$FUSED" ]; then
  echo "missing fused file: $FUSED" > "$LOG"
  exit 1
fi

python "$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_fixed.py" "$FUSED" "$PREFIX" > "$LOG" 2>&1

cp -f "${PREFIX}_summary.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_${MATCH_ID}_${TS}_summary.json"
cp -f "${PREFIX}_trace.txt" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_${MATCH_ID}_${TS}_trace.txt"
cp -f "${PREFIX}_run.log" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_${MATCH_ID}_${TS}_run.log"

printf '%s\n' \
  "${PREFIX}_summary.json" \
  "${PREFIX}_trace.txt" \
  "${PREFIX}_run.log"
