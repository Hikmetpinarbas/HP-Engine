#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
IN_SEQ="${3:-}"

PREFIX="$ROOT/_diag/sequence_v1_4_4_micro_cleanup_${MID}_${TS}"
OUT_SEQ="${PREFIX}_sequences.jsonl"
OUT_SUM="${PREFIX}_summary.json"
OUT_TRACE="${PREFIX}_trace.txt"
LOG="${PREFIX}_run.log"

if [ -z "$IN_SEQ" ]; then
  IN_SEQ="$(ls -1t "$HOME"/storage/downloads/HPFA_SEQUENCE_V1_4_3_CONSTITUTIONAL_${MID}_*_sequences.jsonl 2>/dev/null | head -n 1)"
fi

{
  echo "HPFA_SEQUENCE_V1_4_4_MICRO_CLEANUP"
  echo "MATCH_ID=$MID"
  echo "TS=$TS"
  echo "IN_SEQ=$IN_SEQ"
  echo
} > "$LOG"

[ -f "$IN_SEQ" ] || { echo "[FAIL_CLOSED] missing input sequence jsonl: $IN_SEQ" >> "$LOG"; exit 1; }

python3 "$ROOT/HP_ENGINE/sequence/sprint_v1/sequence_engine_v1_4_4_micro_cleanup.py" \
  "$IN_SEQ" "$OUT_SEQ" "$OUT_SUM" "$OUT_TRACE" >> "$LOG" 2>&1

for P in "$OUT_SEQ" "$OUT_SUM" "$OUT_TRACE"; do
  [ -f "$P" ] || { echo "[FAIL_CLOSED] missing artifact: $P" >> "$LOG"; exit 1; }
done

cp -f "$OUT_SEQ" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_4_MICRO_CLEANUP_${MID}_${TS}_sequences.jsonl"
cp -f "$OUT_SUM" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_4_MICRO_CLEANUP_${MID}_${TS}_summary.json"
cp -f "$OUT_TRACE" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_4_MICRO_CLEANUP_${MID}_${TS}_trace.txt"
cp -f "$LOG" "$HOME/storage/downloads/HPFA_SEQUENCE_V1_4_4_MICRO_CLEANUP_${MID}_${TS}_run.log"

printf '%s\n' \
  "$OUT_SEQ" \
  "$OUT_SUM" \
  "$OUT_TRACE" \
  "$LOG"
