#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

PROJECT_ROOT="${PROJECT_ROOT:-$HOME/hpfa}"

SEQUENCES=""
PATTERNS=""
METRICS_BASE=""
METRICS_TEAM=""
METRICS_CONTEXT=""
MATCH_ID=""
TEAM_ID=""
OUTPUT_ROOT=""
HPFA_REPORT_SCRIPT=""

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
    --hpfa-report-script) HPFA_REPORT_SCRIPT="$2"; shift 2 ;;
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

TS="$(date +%Y%m%d_%H%M%S)"
if [[ -z "$OUTPUT_ROOT" ]]; then
  OUTPUT_ROOT="$PROJECT_ROOT/_diag/full_stack_${MATCH_ID}_${TS}"
fi

ENGINE_BUNDLE_DIR="$OUTPUT_ROOT/engine_bundle"
CLAIM_DIR="$ENGINE_BUNDLE_DIR/claim_runtime"
INTEL_DIR="$ENGINE_BUNDLE_DIR/intelligence_surface"
VALIDATION_DIR="$ENGINE_BUNDLE_DIR/validation"
HPFA_DIR="$OUTPUT_ROOT/hpfa_surface"
MANIFEST_JSON="$OUTPUT_ROOT/full_stack_manifest.json"
NOTE_TXT="$OUTPUT_ROOT/full_stack_note.txt"
FINAL_REPORT_TXT="$HPFA_DIR/hpfa_professional_report_v0_1.txt"

mkdir -p "$ENGINE_BUNDLE_DIR" "$HPFA_DIR"

echo "[1/5] HP-Engine bundle başlıyor..."
bash "$PROJECT_ROOT/HP_ENGINE/coordinator/live/run_hpfa_claim_to_intelligence_bundle_v0_1.sh" \
  --sequences "$SEQUENCES" \
  --patterns "$PATTERNS" \
  --metrics-base "$METRICS_BASE" \
  --metrics-team "$METRICS_TEAM" \
  --metrics-context "$METRICS_CONTEXT" \
  --match-id "$MATCH_ID" \
  --team-id "$TEAM_ID" \
  --output-root "$ENGINE_BUNDLE_DIR"

VALIDATION_JSON="$VALIDATION_DIR/validation_v0_3_result.json"
INTEL_JSON="$INTEL_DIR/intelligence_surface_v0_2.json"
CLAIM_SUMMARY_JSON="$CLAIM_DIR/claims_v2_summary.json"
CLAIMS_JSONL="$CLAIM_DIR/claims_v2_consolidated.jsonl"

for req in "$VALIDATION_JSON" "$INTEL_JSON" "$CLAIM_SUMMARY_JSON" "$CLAIMS_JSONL"; do
  [[ -f "$req" ]] || { echo "HATA: beklenen çıktı yok: $req" >&2; exit 1; }
done

echo "[2/5] Validation sonucu okunuyor..."
VALIDATION_STATUS="$(python3 - "$VALIDATION_JSON" <<'PY'
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as f:
    obj = json.load(f)
print(obj.get("summary", {}).get("status", "UNKNOWN"))
PY
)"

echo "Validation status: $VALIDATION_STATUS"

echo "[3/5] Full stack manifest üretiliyor..."
python3 - "$MATCH_ID" "$TEAM_ID" "$SEQUENCES" "$PATTERNS" "$METRICS_BASE" "$METRICS_TEAM" "$METRICS_CONTEXT" "$CLAIM_SUMMARY_JSON" "$INTEL_JSON" "$VALIDATION_JSON" "$MANIFEST_JSON" <<'PY'
import json
import os
import sys

match_id = sys.argv[1]
team_id = sys.argv[2]
sequences = sys.argv[3]
patterns = sys.argv[4]
metrics_base = sys.argv[5]
metrics_team = sys.argv[6]
metrics_context = sys.argv[7]
claim_summary_path = sys.argv[8]
intel_path = sys.argv[9]
validation_path = sys.argv[10]
manifest_path = sys.argv[11]

with open(claim_summary_path, "r", encoding="utf-8") as f:
    claim_summary = json.load(f)
with open(intel_path, "r", encoding="utf-8") as f:
    intelligence = json.load(f)
with open(validation_path, "r", encoding="utf-8") as f:
    validation = json.load(f)

manifest = {
    "match_id": match_id,
    "team_id": team_id,
    "stack_version": "full_stack_v0_1",
    "motor_contract": {
        "sequences_path": sequences,
        "patterns_path": patterns,
        "metrics_base_path": metrics_base,
        "metrics_team_path": metrics_team,
        "metrics_context_path": metrics_context
    },
    "engine_outputs": {
        "claim_summary_path": claim_summary_path,
        "intelligence_surface_path": intel_path,
        "validation_path": validation_path
    },
    "claim_summary": claim_summary,
    "intelligence_profile_summary": intelligence.get("profile_summary"),
    "validation_status": validation.get("summary", {}).get("status", "UNKNOWN"),
    "supporting_claim_count": len(intelligence.get("supporting_claim_ids", []))
}

with open(manifest_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
PY

echo "[4/5] HPFA profesyonel rapor yüzeyi üretiliyor..."
python3 - "$CLAIM_SUMMARY_JSON" "$INTEL_JSON" "$VALIDATION_JSON" "$FINAL_REPORT_TXT" <<'PY'
import json
import sys

claim_summary_path = sys.argv[1]
intel_path = sys.argv[2]
validation_path = sys.argv[3]
report_path = sys.argv[4]

with open(claim_summary_path, "r", encoding="utf-8") as f:
    claim_summary = json.load(f)
with open(intel_path, "r", encoding="utf-8") as f:
    intel = json.load(f)
with open(validation_path, "r", encoding="utf-8") as f:
    validation = json.load(f)

status = validation.get("summary", {}).get("status", "UNKNOWN")

lines = []
lines.append("HPFA PROFESSIONAL REPORT SURFACE V0.1")
lines.append("====================================")
lines.append("")
lines.append("GENEL OKUMA")
lines.append("-----------")
lines.append(intel.get("profile_summary", "Profil özeti yok."))
lines.append("")
lines.append("GÜÇLÜ YÖNLER")
lines.append("------------")
for i, item in enumerate(intel.get("strengths", []), start=1):
    lines.append(f"{i}. {item.get('text', '')}")
lines.append("")
lines.append("RİSK YÜZEYİ")
lines.append("-----------")
for i, item in enumerate(intel.get("risk_signals", []), start=1):
    lines.append(f"{i}. {item.get('text', '')}")
lines.append("")
lines.append("RAKİP AKSİYON YÜZEYİ")
lines.append("-------------------")
for i, item in enumerate(intel.get("opponent_action_surface", []), start=1):
    lines.append(f"{i}. {item.get('text', '')}")
lines.append("")
lines.append("ANALİTİK SAYIM")
lines.append("--------------")
lines.append(f"Observation toplamı: {claim_summary.get('observation_total', 0)}")
lines.append(f"Diagnosis toplamı: {claim_summary.get('diagnosis_total', 0)}")
lines.append(f"Consolidated claim toplamı: {claim_summary.get('consolidated_claim_total', 0)}")
lines.append("")
lines.append("VALIDATION")
lines.append("----------")
lines.append(f"STATUS: {status}")
lines.append(f"PASS: {validation.get('summary', {}).get('pass_total', 0)}")
lines.append(f"WARN: {validation.get('summary', {}).get('warn_total', 0)}")
lines.append(f"FAIL: {validation.get('summary', {}).get('fail_total', 0)}")
lines.append("")
if status == "PASS":
    lines.append("YAYIN NOTU")
    lines.append("----------")
    lines.append("Bu rapor yüzeyi validation ile geçti. Profesyonel yüzey olarak kullanılabilir.")
elif status == "WARN":
    lines.append("YAYIN NOTU")
    lines.append("----------")
    lines.append("Bu rapor yüzeyi uyarı ile geçti. Kullanılabilir ama dikkat notu gerekir.")
else:
    lines.append("YAYIN NOTU")
    lines.append("----------")
    lines.append("Bu rapor yüzeyi fail-closed. Profesyonel release olarak kullanılmamalı.")

with open(report_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
PY

if [[ -n "$HPFA_REPORT_SCRIPT" ]]; then
  if [[ -x "$HPFA_REPORT_SCRIPT" ]]; then
    echo "[4.5/5] Harici HPFA report script çağrılıyor..."
    bash "$HPFA_REPORT_SCRIPT" \
      --claims "$CLAIMS_JSONL" \
      --intelligence "$INTEL_JSON" \
      --validation "$VALIDATION_JSON" \
      --manifest "$MANIFEST_JSON" \
      --output-dir "$HPFA_DIR" \
      --match-id "$MATCH_ID" \
      --team-id "$TEAM_ID" || true
  fi
fi

echo "[5/5] Full stack note üretiliyor..."
python3 - "$MANIFEST_JSON" "$NOTE_TXT" <<'PY'
import json
import sys

manifest_path = sys.argv[1]
note_path = sys.argv[2]

with open(manifest_path, "r", encoding="utf-8") as f:
    m = json.load(f)

lines = []
lines.append("HPFA FULL STACK NOTE V0.1")
lines.append("========================")
lines.append("")
lines.append(f"match_id: {m.get('match_id')}")
lines.append(f"team_id: {m.get('team_id')}")
lines.append(f"validation_status: {m.get('validation_status')}")
lines.append(f"supporting_claim_count: {m.get('supporting_claim_count')}")
lines.append("")
lines.append("FLOW")
lines.append("----")
lines.append("HP-Motor artifact contract -> HP-Engine bundle -> HPFA professional surface")
lines.append("")
lines.append("PROFILE")
lines.append("-------")
lines.append(str(m.get("intelligence_profile_summary", "")))
lines.append("")
if m.get("validation_status") == "PASS":
    lines.append("COORDINATOR DECISION")
    lines.append("-------------------")
    lines.append("Full stack zinciri PASS. Release-ready yüzey üretildi.")
elif m.get("validation_status") == "WARN":
    lines.append("COORDINATOR DECISION")
    lines.append("-------------------")
    lines.append("Full stack zinciri WARN. Watchlist ile kullanılabilir.")
else:
    lines.append("COORDINATOR DECISION")
    lines.append("-------------------")
    lines.append("Full stack zinciri FAIL. Release yapılmamalı.")

with open(note_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
PY

DOWNLOADS="$HOME/storage/downloads"

cp -f "$MANIFEST_JSON" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$NOTE_TXT" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$FINAL_REPORT_TXT" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$CLAIM_SUMMARY_JSON" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$INTEL_JSON" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$VALIDATION_JSON" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$VALIDATION_DIR/validation_v0_3_result.txt" "$DOWNLOADS/" 2>/dev/null || true
cp -f "$INTEL_DIR/intelligence_surface_v0_2.txt" "$DOWNLOADS/" 2>/dev/null || true

echo "[OK] HPFA full stack tamamlandı."
echo "OUTPUT_ROOT=$OUTPUT_ROOT"
echo "ENGINE_BUNDLE_DIR=$ENGINE_BUNDLE_DIR"
echo "HPFA_DIR=$HPFA_DIR"
echo "MANIFEST_JSON=$MANIFEST_JSON"
echo "FINAL_REPORT_TXT=$FINAL_REPORT_TXT"
echo "NOTE_TXT=$NOTE_TXT"

if [[ "$VALIDATION_STATUS" == "FAIL" ]]; then
  exit 2
fi
