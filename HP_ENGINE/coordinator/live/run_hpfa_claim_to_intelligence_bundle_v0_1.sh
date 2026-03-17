#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

SEQUENCES=""
PATTERNS=""
METRICS_BASE=""
METRICS_TEAM=""
METRICS_CONTEXT=""
MATCH_ID=""
TEAM_ID=""
OUTPUT_ROOT=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --sequences) SEQUENCES="$2"; shift 2 ;;
    --patterns) PATTERNS="$2"; shift 2 ;;
    --metrics-base) METRICS_BASE="$2"; shift 2 ;;
    --metrics-team) METRICS_TEAM="$2"; shift 2 ;;
    --metrics-context) METRICS_CONTEXT="$2"; shift 2 ;;
    --match-id) MATCH_ID="$2"; shift 2 ;;
    --team-id) TEAM_ID="$2"; shift 2 ;;
    --output-root) OUTPUT_ROOT="$2"; shift 2 ;;
    *) echo "Bilinmeyen argüman: $1" >&2; exit 1 ;;
  esac
done

[[ -n "$SEQUENCES" && -n "$PATTERNS" && -n "$METRICS_BASE" && -n "$METRICS_TEAM" && -n "$METRICS_CONTEXT" && -n "$MATCH_ID" && -n "$TEAM_ID" ]] || {
  echo "HATA: zorunlu argüman eksik." >&2
  exit 1
}

for req in "$SEQUENCES" "$PATTERNS" "$METRICS_BASE" "$METRICS_TEAM" "$METRICS_CONTEXT"; do
  [[ -f "$req" ]] || { echo "HATA: dosya bulunamadı: $req" >&2; exit 1; }
done

PROJECT_ROOT="$HOME/hpfa"
TS="$(date +%Y%m%d_%H%M%S)"

if [[ -z "$OUTPUT_ROOT" ]]; then
  OUTPUT_ROOT="$PROJECT_ROOT/_diag/bundle_${MATCH_ID}_${TS}"
fi

CLAIM_DIR="$OUTPUT_ROOT/claim_runtime"
INTEL_DIR="$OUTPUT_ROOT/intelligence_surface"
VALIDATION_DIR="$OUTPUT_ROOT/validation"
NOTE_TXT="$OUTPUT_ROOT/hpfa_bundle_note.txt"

mkdir -p "$CLAIM_DIR" "$INTEL_DIR" "$VALIDATION_DIR"

echo "[1/4] Claim runtime başlıyor..."
bash "$PROJECT_ROOT/HP_ENGINE/claim/live/run_claim_runtime_v2.sh" \
  --sequences "$SEQUENCES" \
  --patterns "$PATTERNS" \
  --metrics-base "$METRICS_BASE" \
  --metrics-team "$METRICS_TEAM" \
  --metrics-context "$METRICS_CONTEXT" \
  --output-dir "$CLAIM_DIR" \
  --match-id "$MATCH_ID" \
  --team-id "$TEAM_ID"

echo "[2/4] Intelligence surface başlıyor..."
bash "$PROJECT_ROOT/HP_ENGINE/intelligence/live/run_intelligence_surface_v0_2.sh" \
  --claims "$CLAIM_DIR/claims_v2_consolidated.jsonl" \
  --output-dir "$INTEL_DIR"

echo "[3/4] Validation v0.3 başlıyor..."
bash "$PROJECT_ROOT/HP_ENGINE/validation/live/run_validation_bundle_v0_3_explicit.sh" \
  --observations "$CLAIM_DIR/observations_v2.jsonl" \
  --mechanisms "$CLAIM_DIR/mechanisms_v2.jsonl" \
  --diagnoses "$CLAIM_DIR/diagnoses_v2.jsonl" \
  --claims "$CLAIM_DIR/claims_v2_consolidated.jsonl" \
  --intelligence "$INTEL_DIR/intelligence_surface_v0_2.json" \
  --output-dir "$VALIDATION_DIR"

echo "[4/4] Bundle note üretiliyor..."
python3 - "$CLAIM_DIR/claims_v2_summary.json" "$INTEL_DIR/intelligence_surface_v0_2.json" "$VALIDATION_DIR/validation_v0_3_result.json" "$NOTE_TXT" <<'PY'
import json
import sys

claim_summary_path = sys.argv[1]
intel_path = sys.argv[2]
validation_path = sys.argv[3]
note_path = sys.argv[4]

with open(claim_summary_path, "r", encoding="utf-8") as f:
    claim_summary = json.load(f)

with open(intel_path, "r", encoding="utf-8") as f:
    intel = json.load(f)

with open(validation_path, "r", encoding="utf-8") as f:
    validation = json.load(f)

lines = []
lines.append("HPFA CLAIM -> INTELLIGENCE BUNDLE NOTE V0.1")
lines.append("==========================================")
lines.append("")

lines.append("CLAIM SUMMARY")
lines.append("-------------")
lines.append(f"Observation toplamı: {claim_summary.get('observation_total', 0)}")
lines.append(f"Diagnosis toplamı: {claim_summary.get('diagnosis_total', 0)}")
lines.append(f"Consolidated claim toplamı: {claim_summary.get('consolidated_claim_total', 0)}")
lines.append(f"Suppressed toplamı: {claim_summary.get('suppressed_total', 0)}")
lines.append(f"Contradiction toplamı: {claim_summary.get('contradiction_note_total', 0)}")
lines.append("")

lines.append("INTELLIGENCE PROFILE")
lines.append("--------------------")
lines.append(intel.get("profile_summary", ""))
lines.append("")

lines.append("INTELLIGENCE STRENGTHS")
lines.append("----------------------")
for i, item in enumerate(intel.get("strengths", []), start=1):
    lines.append(f"{i}. {item.get('text', '')}")
lines.append("")

lines.append("INTELLIGENCE RISK SIGNALS")
lines.append("-------------------------")
for i, item in enumerate(intel.get("risk_signals", []), start=1):
    lines.append(f"{i}. {item.get('text', '')}")
lines.append("")

lines.append("OPPONENT ACTION SURFACE")
lines.append("-----------------------")
for i, item in enumerate(intel.get("opponent_action_surface", []), start=1):
    lines.append(f"{i}. {item.get('text', '')}")
lines.append("")

vsum = validation.get("summary", {})
lines.append("VALIDATION SUMMARY")
lines.append("------------------")
lines.append(f"STATUS: {vsum.get('status', 'UNKNOWN')}")
lines.append(f"PASS: {vsum.get('pass_total', 0)}")
lines.append(f"WARN: {vsum.get('warn_total', 0)}")
lines.append(f"FAIL: {vsum.get('fail_total', 0)}")
lines.append("")

warnings = validation.get("warnings", [])
errors = validation.get("errors", [])

if warnings:
    lines.append("WARNINGS")
    lines.append("--------")
    for w in warnings:
        lines.append(f"- {w}")
    lines.append("")

if errors:
    lines.append("ERRORS")
    lines.append("------")
    for e in errors:
        lines.append(f"- {e}")
    lines.append("")

lines.append("COORDINATOR NOTE")
lines.append("----------------")
status = vsum.get("status", "UNKNOWN")
if status == "PASS":
    lines.append("Bundle zinciri validation ile geçti. Claim -> intelligence hattı kullanılabilir durumda.")
elif status == "WARN":
    lines.append("Bundle zinciri çalıştı fakat uyarı var. Intelligence kullanılabilir ama watchlist gerekir.")
else:
    lines.append("Bundle zinciri fail-closed. Intelligence çıktısı güvenli kabul edilmemeli.")

with open(note_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
PY

DOWNLOADS="$HOME/storage/downloads"

cp -f "$CLAIM_DIR/claims_v2_summary.json" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$CLAIM_DIR/claims_v2_report_surface.json" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$CLAIM_DIR/claims_v2_consolidated.jsonl" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$INTEL_DIR/intelligence_surface_v0_2.json" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$INTEL_DIR/intelligence_surface_v0_2.txt" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$VALIDATION_DIR/validation_v0_3_result.json" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$VALIDATION_DIR/validation_v0_3_result.txt" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$NOTE_TXT" "$DOWNLOADS/" 2>/dev/null || true

echo "[OK] HPFA bundle tamamlandı."
echo "OUTPUT_ROOT=$OUTPUT_ROOT"
echo "CLAIM_DIR=$CLAIM_DIR"
echo "INTEL_DIR=$INTEL_DIR"
echo "VALIDATION_DIR=$VALIDATION_DIR"
echo "NOTE_TXT=$NOTE_TXT"
