#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

MID="${1:-GS_ALA_20260228}"
TS="${2:-$(date +%Y%m%d_%H%M%S)}"

STRUCT_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_STRUCTURE_V0_1_${MID}_*_structures.jsonl 2>/dev/null | head -n 1)"
PATTERN_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_PATTERN_V1_2_PATTERNS_${MID}_*.jsonl 2>/dev/null | head -n 1 || true)"
METRIC_TEAM_JSON="$(ls -1t "$HOME"/storage/downloads/HPFA_METRIC_V1_TEAM_${MID}_*.json 2>/dev/null | head -n 1 || true)"

"$HOME/hpfa/HP_ENGINE/claim/live/run_claim_engine_v0_1.sh" "$MID" "$TS" "$STRUCT_JSON" "$PATTERN_JSON" "${METRIC_TEAM_JSON:-}"
