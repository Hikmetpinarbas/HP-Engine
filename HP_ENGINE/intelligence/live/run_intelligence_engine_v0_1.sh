#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

usage() {
  cat <<'EOF'
KULLANIM:
  bash HP_ENGINE/intelligence/live/run_intelligence_engine_v0_1.sh \
    --claims /tam/yol/claims.jsonl \
    --claim-summary /tam/yol/claim_summary.json \
    --validation-report /tam/yol/validation_report.json \
    --metrics /tam/yol/team_metrics.json \
    --patterns /tam/yol/patterns.jsonl \
    --structures /tam/yol/structures.jsonl \
    --output-dir /tam/yol/output_dir \
    --match-id MATCH123 \
    --team-id TEAM123

Zorunlu:
  --claims
  --claim-summary
  --validation-report
  --output-dir

Opsiyonel:
  --metrics
  --patterns
  --structures
  --match-id
  --team-id
EOF
}

CLAIMS=""
CLAIM_SUMMARY=""
VALIDATION_REPORT=""
METRICS=""
PATTERNS=""
STRUCTURES=""
OUTPUT_DIR=""
MATCH_ID=""
TEAM_ID=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --claims) CLAIMS="$2"; shift 2 ;;
    --claim-summary) CLAIM_SUMMARY="$2"; shift 2 ;;
    --validation-report) VALIDATION_REPORT="$2"; shift 2 ;;
    --metrics) METRICS="$2"; shift 2 ;;
    --patterns) PATTERNS="$2"; shift 2 ;;
    --structures) STRUCTURES="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --match-id) MATCH_ID="$2"; shift 2 ;;
    --team-id) TEAM_ID="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Bilinmeyen argüman: $1" >&2; usage; exit 1 ;;
  esac
done
if [[ -z "$CLAIMS" || -z "$CLAIM_SUMMARY" || -z "$VALIDATION_REPORT" || -z "$OUTPUT_DIR" ]]; then
  echo "HATA: zorunlu argüman eksik." >&2
  usage
  exit 1
fi

for req in "$CLAIMS" "$CLAIM_SUMMARY" "$VALIDATION_REPORT"; do
  if [[ ! -f "$req" ]]; then
    echo "HATA: dosya bulunamadı: $req" >&2
    exit 1
  fi
done

mkdir -p "$OUTPUT_DIR"

python3 HP_ENGINE/intelligence/live/intelligence_engine_v0_1.py \
  --claims "$CLAIMS" \
  --claim-summary "$CLAIM_SUMMARY" \
  --validation-report "$VALIDATION_REPORT" \
  --metrics "${METRICS:-}" \
  --patterns "${PATTERNS:-}" \
  --structures "${STRUCTURES:-}" \
  --output-dir "$OUTPUT_DIR" \
  --match-id "${MATCH_ID:-}" \
  --team-id "${TEAM_ID:-}"

DOWNLOADS_DIR="$HOME/storage/downloads/HPFA"
mkdir -p "$DOWNLOADS_DIR"

cp -f "$OUTPUT_DIR/intelligence_report_v0_1.json" "$DOWNLOADS_DIR/" 2>/dev/null || true
cp -f "$OUTPUT_DIR/tactical_recommendation_report_v0_1.txt" "$DOWNLOADS_DIR/" 2>/dev/null || true

echo ""
echo "[OK] Intelligence engine tamamlandı."
echo "JSON : $OUTPUT_DIR/intelligence_report_v0_1.json"
echo "TXT  : $OUTPUT_DIR/tactical_recommendation_report_v0_1.txt"
echo "Downloads kopya dizini: $DOWNLOADS_DIR"
