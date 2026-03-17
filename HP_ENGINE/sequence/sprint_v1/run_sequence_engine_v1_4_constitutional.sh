#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
FUSED="${3:-}"

ENGINE="$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_4_constitutional.py"
MATCH_ROOT="$ROOT/input/L0/${MATCH_ID}"
PREFIX="$ROOT/_diag/sequence_v1_4_constitutional_${MATCH_ID}_${TS}"
LOG="${PREFIX}_run.log"

if [ -z "$FUSED" ]; then
  FUSED_CANDIDATES="$(find "$MATCH_ROOT" -maxdepth 5 -type f \
    \( -iname "*v0_2_2_constitutional*.jsonl" -o -iname "*fused*canonical*events*.jsonl" \) \
    2>/dev/null | sort || true)"
  FUSED="$(printf '%s\n' "$FUSED_CANDIDATES" | tail -n 1)"
else
  FUSED_CANDIDATES="$FUSED"
fi

{
  echo "HPFA_SEQUENCE_V1_4_CONSTITUTIONAL"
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

cp -f "${PREFIX}_summary.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_${TS}_summary.json"
cp -f "${PREFIX}_trace.txt" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_${TS}_trace.txt"
cp -f "${PREFIX}_run.log" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_${TS}_run.log"
cp -f "${PREFIX}_sequences.jsonl" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_${TS}_sequences.jsonl"
cp -f "${PREFIX}_possessions.jsonl" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_${TS}_possessions.jsonl"
cp -f "${PREFIX}_index.json" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_CONSTITUTIONAL_${MATCH_ID}_${TS}_index.json"

printf '%s\n' \
  "${PREFIX}_summary.json" \
  "${PREFIX}_trace.txt" \
  "${PREFIX}_run.log" \
  "${PREFIX}_sequences.jsonl" \
  "${PREFIX}_possessions.jsonl" \
  "${PREFIX}_index.json"
