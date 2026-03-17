#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
FUSED="${3:-}"

ENGINE="$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_4_1_constitutional.py"
PREFIX="$ROOT/_diag/sequence_v1_4_1_constitutional_${MATCH_ID}_${TS}"
LOG="${PREFIX}_run.log"

if [ -z "$FUSED" ]; then
  FUSED="$HOME/hpfa/input/L0/$MATCH_ID/processed/fused_canonical/fused_canonical_events_v0_2_2_constitutional.jsonl"
fi

{
  echo "HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "ENGINE=$ENGINE"
  echo "FUSED=$FUSED"
  echo
} > "$LOG"

[ -f "$ENGINE" ] || { echo "missing engine: $ENGINE" >> "$LOG"; exit 1; }
[ -f "$FUSED" ] || { echo "missing fused: $FUSED" >> "$LOG"; exit 1; }
[ -s "$FUSED" ] || { echo "empty fused: $FUSED" >> "$LOG"; exit 1; }

python3 "$ENGINE" "$FUSED" "$PREFIX" >> "$LOG" 2>&1

for P in \
  "${PREFIX}_summary.json" \
  "${PREFIX}_trace.txt" \
  "${PREFIX}_run.log" \
  "${PREFIX}_sequences.jsonl" \
  "${PREFIX}_possessions.jsonl" \
  "${PREFIX}_index.json"
do
  [ -f "$P" ] || { echo "[FAIL_CLOSED] missing artifact: $P" >> "$LOG"; exit 1; }
done

cp -f "${PREFIX}_summary.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL_${MATCH_ID}_${TS}_summary.json"
cp -f "${PREFIX}_trace.txt" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL_${MATCH_ID}_${TS}_trace.txt"
cp -f "${PREFIX}_run.log" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL_${MATCH_ID}_${TS}_run.log"
cp -f "${PREFIX}_sequences.jsonl" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL_${MATCH_ID}_${TS}_sequences.jsonl"
cp -f "${PREFIX}_possessions.jsonl" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL_${MATCH_ID}_${TS}_possessions.jsonl"
cp -f "${PREFIX}_index.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_1_CONSTITUTIONAL_${MATCH_ID}_${TS}_index.json"

printf '%s\n' \
  "${PREFIX}_summary.json" \
  "${PREFIX}_trace.txt" \
  "${PREFIX}_run.log" \
  "${PREFIX}_sequences.jsonl" \
  "${PREFIX}_possessions.jsonl" \
  "${PREFIX}_index.json"
