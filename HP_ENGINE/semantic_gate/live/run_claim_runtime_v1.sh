#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/hpfa"
MATCH_ID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

BASE_JSON="$(ls -1t "$ROOT"/_diag/metric_v1_${MATCH_ID}_*_base.json 2>/dev/null | head -n 1)"
TEAM_JSON="$(ls -1t "$ROOT"/_diag/metric_v1_${MATCH_ID}_*_team.json 2>/dev/null | head -n 1)"
CONTEXT_JSON="$(ls -1t "$ROOT"/_diag/metric_v1_${MATCH_ID}_*_context.json 2>/dev/null | head -n 1)"

PREFIX="$ROOT/_diag/claim_runtime_v1_${MATCH_ID}_${TS}"
CLAIMS="${PREFIX}_claims.jsonl"
SUMMARY="${PREFIX}_summary.json"
LOG="${PREFIX}_run.log"

{
  echo "HPFA_CLAIM_RUNTIME_V1"
  echo "MATCH_ID=$MATCH_ID"
  echo "TS=$TS"
  echo "BASE_JSON=$BASE_JSON"
  echo "TEAM_JSON=$TEAM_JSON"
  echo "CONTEXT_JSON=$CONTEXT_JSON"
  echo
} > "$LOG"

for f in "$BASE_JSON" "$TEAM_JSON" "$CONTEXT_JSON"; do
  if [ -z "$f" ] || [ ! -f "$f" ]; then
    echo "missing metric dependency: $f" >> "$LOG"
    exit 1
  fi
done

python "$ROOT/HP_ENGINE/semantic_gate/live/claim_runtime_v1.py" \
  "$BASE_JSON" "$TEAM_JSON" "$CONTEXT_JSON" "$CLAIMS" > "$SUMMARY" 2>> "$LOG"

cp -f "$CLAIMS" "$HOME/storage/downloads/HPFA_CLAIM_RUNTIME_V1_CLAIMS_${MATCH_ID}_${TS}.jsonl"
cp -f "$SUMMARY" "$HOME/storage/downloads/HPFA_CLAIM_RUNTIME_V1_SUMMARY_${MATCH_ID}_${TS}.json"

printf '%s\n' \
  "$SUMMARY" \
  "$CLAIMS"
