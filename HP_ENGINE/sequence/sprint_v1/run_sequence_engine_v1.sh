#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

ROOT="$HOME/hpfa"
ENGINE="$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1.py"
FUSED="$ROOT/input/L0/${MATCH_ID}/processed/fused_canonical_events_v0_1.jsonl"
OUT="$ROOT/_diag/sequence_engine_v1_${MATCH_ID}_${TS}"
EXPORT="$HOME/storage/downloads/HPFA_EXPORTS/sequence_engine_v1_${MATCH_ID}_${TS}"

mkdir -p "$OUT" "$EXPORT"

if [ ! -f "$FUSED" ]; then
  echo "missing fused file: $FUSED" > "$OUT/run.log"
  echo "$OUT"
  exit 1
fi

python "$ENGINE" "$FUSED" "$OUT" > "$OUT/run.log" 2>&1

cp -f "$OUT"/* "$EXPORT"/ 2>/dev/null || true

echo "$OUT"
echo "$EXPORT"
