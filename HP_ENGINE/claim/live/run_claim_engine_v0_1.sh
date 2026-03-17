#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"
STRUCT_JSON="${3:-}"
PATTERN_JSON="${4:-}"
METRIC_TEAM_JSON="${5:-}"

PREFIX="$ROOT/_diag/claim_v0_1_${MATCH_ID}_${TS}"
CLAIMS="${PREFIX}_claims.jsonl"
SUMMARY="${PREFIX}_summary.json"
TRACE="${PREFIX}_trace.txt"
LOG="${PREFIX}_run.log"

if [ -z "$STRUCT_JSON" ]; then
  STRUCT_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_STRUCTURE_V0_1_${MATCH_ID}_*_structures.jsonl 2>/dev/null | head -n 1)"
fi

if [ -z "$PATTERN_JSON" ]; then
  PATTERN_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_PATTERN_V1_2_PATTERNS_${MATCH_ID}_*.jsonl 2>/dev/null | head -n 1)"
fi

if [ -z "$METRIC_TEAM_JSON" ]; then
  METRIC_TEAM_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_METRIC_V1_TEAM_${MATCH_ID}_*.json 2>/dev/null | head -n 1)"
fi

{
  echo "HPFA_CLAIM_V0_1"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "STRUCT_JSON=$STRUCT_JSON"
  echo "PATTERN_JSON=$PATTERN_JSON"
  echo "METRIC_TEAM_JSON=$METRIC_TEAM_JSON"
  echo
} > "$LOG"

if [ -z "$STRUCT_JSON" ] || [ ! -f "$STRUCT_JSON" ]; then
  echo "[FAIL_CLOSED] missing structure jsonl: $STRUCT_JSON" >> "$LOG"
  exit 1
fi

if [ -z "$PATTERN_JSON" ] || [ ! -f "$PATTERN_JSON" ]; then
  echo "[FAIL_CLOSED] missing pattern jsonl: $PATTERN_JSON" >> "$LOG"
  exit 1
fi

python3 "$ROOT/HP_ENGINE/claim/live/claim_engine_v0_1.py" \
  "$STRUCT_JSON" "$PATTERN_JSON" "${METRIC_TEAM_JSON:-/tmp/not_found.json}" \
  "$CLAIMS" "$SUMMARY" "$TRACE" >> "$LOG" 2>&1

for P in "$CLAIMS" "$SUMMARY" "$TRACE"; do
  [ -f "$P" ] || { echo "[FAIL_CLOSED] missing artifact: $P" >> "$LOG"; exit 1; }
done

cp -f "$CLAIMS"  "$HOME/storage/downloads/HPFA_CLAIM_V0_1_${MATCH_ID}_${TS}_claims.jsonl"
cp -f "$SUMMARY" "$HOME/storage/downloads/HPFA_CLAIM_V0_1_${MATCH_ID}_${TS}_summary.json"
cp -f "$TRACE"   "$HOME/storage/downloads/HPFA_CLAIM_V0_1_${MATCH_ID}_${TS}_trace.txt"
cp -f "$LOG"     "$HOME/storage/downloads/HPFA_CLAIM_V0_1_${MATCH_ID}_${TS}_run.log"

printf '%s\n' \
  "$CLAIMS" \
  "$SUMMARY" \
  "$TRACE" \
  "$LOG"
