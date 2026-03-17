#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

usage() {
  cat <<'EOF'
KULLANIM:
  bash HP_ENGINE/coordinator/live/run_hpfa_stage_gate_v0_1.sh \
    --validation-runner /tam/yol/run_validation_bundle_v0_2_explicit.sh \
    --canonical /tam/yol/fused_canonical_events.jsonl \
    --sequences /tam/yol/sequences.jsonl \
    --sequence-summary /tam/yol/sequence_summary.json \
    --structures /tam/yol/structures.jsonl \
    --structure-summary /tam/yol/structure_summary.json \
    --patterns /tam/yol/patterns.jsonl \
    --pattern-summary /tam/yol/pattern_summary.json \
    --metrics /tam/yol/team_metrics.json \
    --claims /tam/yol/claims.jsonl \
    --claim-summary /tam/yol/claim_summary.json \
    --validation-output-dir /tam/yol/validation_output \
    --intelligence-output-dir /tam/yol/intelligence_output \
    --match-id MATCH123 \
    --team-id TEAM123

AÇIKLAMA:
  1) explicit validation runner'ı aynı nesil artefact'larla çağırır
  2) status PASS ise intelligence çalıştırır
  3) status WARN ise yalnız hafif warning seti varsa intelligence çalıştırır
  4) status FAIL ise durur

NOT:
  validation runner'ın en az bir status üreten json/txt/log çıktısı vermesi beklenir.
EOF
}

VALIDATION_RUNNER=""
CANONICAL=""
SEQUENCES=""
SEQUENCE_SUMMARY=""
STRUCTURES=""
STRUCTURE_SUMMARY=""
PATTERNS=""
PATTERN_SUMMARY=""
METRICS=""
CLAIMS=""
CLAIM_SUMMARY=""
VALIDATION_OUTPUT_DIR=""
INTELLIGENCE_OUTPUT_DIR=""
MATCH_ID=""
TEAM_ID=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --validation-runner) VALIDATION_RUNNER="$2"; shift 2 ;;
    --canonical) CANONICAL="$2"; shift 2 ;;
    --sequences) SEQUENCES="$2"; shift 2 ;;
    --sequence-summary) SEQUENCE_SUMMARY="$2"; shift 2 ;;
    --structures) STRUCTURES="$2"; shift 2 ;;
    --structure-summary) STRUCTURE_SUMMARY="$2"; shift 2 ;;
    --patterns) PATTERNS="$2"; shift 2 ;;
    --pattern-summary) PATTERN_SUMMARY="$2"; shift 2 ;;
    --metrics) METRICS="$2"; shift 2 ;;
    --claims) CLAIMS="$2"; shift 2 ;;
    --claim-summary) CLAIM_SUMMARY="$2"; shift 2 ;;
    --validation-output-dir) VALIDATION_OUTPUT_DIR="$2"; shift 2 ;;
    --intelligence-output-dir) INTELLIGENCE_OUTPUT_DIR="$2"; shift 2 ;;
    --match-id) MATCH_ID="$2"; shift 2 ;;
    --team-id) TEAM_ID="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Bilinmeyen argüman: $1" >&2; usage; exit 1 ;;
  esac
done

REQUIRED=(
  "$VALIDATION_RUNNER"
  "$CANONICAL"
  "$SEQUENCES"
  "$SEQUENCE_SUMMARY"
  "$STRUCTURES"
  "$STRUCTURE_SUMMARY"
  "$PATTERNS"
  "$PATTERN_SUMMARY"
  "$METRICS"
  "$CLAIMS"
  "$CLAIM_SUMMARY"
)

for req in "${REQUIRED[@]}"; do
  if [[ -z "$req" ]]; then
    echo "HATA: zorunlu argüman eksik." >&2
    usage
    exit 1
  fi
done

for f in "${REQUIRED[@]}"; do
  if [[ ! -f "$f" ]]; then
    echo "HATA: dosya bulunamadı: $f" >&2
    exit 1
  fi
done

mkdir -p "$VALIDATION_OUTPUT_DIR"
mkdir -p "$INTELLIGENCE_OUTPUT_DIR"

echo "[1/4] Explicit validation çalışıyor..."
bash "$VALIDATION_RUNNER" \
  --canonical "$CANONICAL" \
  --sequences "$SEQUENCES" \
  --sequence-summary "$SEQUENCE_SUMMARY" \
  --structures "$STRUCTURES" \
  --structure-summary "$STRUCTURE_SUMMARY" \
  --patterns "$PATTERNS" \
  --pattern-summary "$PATTERN_SUMMARY" \
  --metrics "$METRICS" \
  --claims "$CLAIMS" \
  --claim-summary "$CLAIM_SUMMARY" \
  --output-dir "$VALIDATION_OUTPUT_DIR"

VALIDATION_REPORT=""
for c in \
  "$VALIDATION_OUTPUT_DIR/validation_result.json" \
  "$VALIDATION_OUTPUT_DIR/validation_report.json" \
  "$VALIDATION_OUTPUT_DIR/validation_report.txt" \
  "$VALIDATION_OUTPUT_DIR/validation_result.txt" \
  "$VALIDATION_OUTPUT_DIR/validation.log"
do
  if [[ -f "$c" ]]; then
    VALIDATION_REPORT="$c"
    break
  fi
done

if [[ -z "$VALIDATION_REPORT" ]]; then
  echo "HATA: validation çıktısı bulunamadı. FAIL-CLOSED." >&2
  exit 1
fi

echo "[2/4] Validation raporu bulundu: $VALIDATION_REPORT"

STATUS=$(python3 - "$VALIDATION_REPORT" <<'PY'
import json, os, re, sys
path = sys.argv[1]
if path.endswith(".json"):
    data = json.load(open(path, "r", encoding="utf-8"))
    status = str(data.get("status", data.get("STATUS", "FAIL"))).upper()
    print(status)
    raise SystemExit(0)
text = open(path, "r", encoding="utf-8", errors="ignore").read()
m = re.search(r"\bSTATUS\s*=\s*(PASS|WARN|FAIL)\b", text, re.I)
if m:
    print(m.group(1).upper())
else:
    if re.search(r"\bPASS\b", text): print("PASS")
    elif re.search(r"\bWARN\b", text): print("WARN")
    else: print("FAIL")
PY
)

LIGHT_WARN_OK=$(python3 - "$VALIDATION_REPORT" <<'PY'
import json, os, re, sys
LIGHT = {
    "sequence_low_event_count_line",
    "micro_residue_warning",
    "low_importance_warning",
    "boundary_orphan_micro",
}
path = sys.argv[1]
warnings = []
if path.endswith(".json"):
    data = json.load(open(path, "r", encoding="utf-8"))
    warnings = data.get("warnings", data.get("warning_codes", data.get("warning_list", [])))
    warnings = [str(x) for x in warnings]
else:
    text = open(path, "r", encoding="utf-8", errors="ignore").read()
    warnings = re.findall(r"\b([A-Za-z0-9_]*warning[A-Za-z0-9_]*|sequence_low_event_count_line|boundary_orphan_micro)\b", text, re.I)
    warnings = [str(x) for x in warnings]
unknown = sorted(set(warnings) - LIGHT)
print("YES" if len(unknown) == 0 else "NO")
PY
)

echo "[3/4] STATUS=$STATUS | LIGHT_WARN_OK=$LIGHT_WARN_OK"

COORDINATOR_NOTE="$INTELLIGENCE_OUTPUT_DIR/coordinator_note.txt"

if [[ "$STATUS" == "FAIL" ]]; then
  cat > "$COORDINATOR_NOTE" <<EOF
HPFA COORDINATOR NOTE
=====================
Karar: FAIL-CLOSED
Validation sonucu: FAIL
Intelligence engine çalıştırılmadı.

Hüküm:
- Önce minimal düzeltme gerekir.
- En olası odak: explicit artefact path eşleşmesi, summary/jsonl tutarlılığı, grounding kopukluğu.

Öneri:
- Önce validation çıktısındaki ilk fail sebebini çöz.
- Intelligence'a geçme.
EOF
  echo "[STOP] Validation FAIL. Intelligence çalıştırılmadı."
  cat "$COORDINATOR_NOTE"
  exit 2
fi

if [[ "$STATUS" == "WARN" && "$LIGHT_WARN_OK" != "YES" ]]; then
  cat > "$COORDINATOR_NOTE" <<EOF
HPFA COORDINATOR NOTE
=====================
Karar: FAIL-CLOSED
Validation sonucu: WARN
Ancak warning seti hafif kabul edilen sınıfta değil.

Hüküm:
- Intelligence engine çalıştırılmadı.
- Önce grounding veya artifact-level sorunu kapat.

Öneri:
- validation_v0_3 / claim-grounding odaklı küçük sertleştirme düşün.
EOF
  echo "[STOP] WARN ama hafif değil. Intelligence çalıştırılmadı."
  cat "$COORDINATOR_NOTE"
  exit 3
fi

echo "[4/4] Intelligence engine çalışıyor..."
bash HP_ENGINE/intelligence/live/run_intelligence_engine_v0_1.sh \
  --claims "$CLAIMS" \
  --claim-summary "$CLAIM_SUMMARY" \
  --validation-report "$VALIDATION_REPORT" \
  --metrics "$METRICS" \
  --patterns "$PATTERNS" \
  --structures "$STRUCTURES" \
  --output-dir "$INTELLIGENCE_OUTPUT_DIR" \
  --match-id "${MATCH_ID:-}" \
  --team-id "${TEAM_ID:-}"

if [[ "$STATUS" == "PASS" ]]; then
  DECISION="PASS -> intelligence_engine_v0_1"
  NEXT="Sonraki doğru yol: PATH A / validation_v0_3"
else
  DECISION="hafif WARN -> intelligence_engine_v0_1 + watchlist"
  NEXT="Sonraki doğru yol: PATH A öncelikli; sadece mikro orphan sürerse PATH B"
fi

cat > "$COORDINATOR_NOTE" <<EOF
HPFA COORDINATOR NOTE
=====================
Karar: $DECISION

Validation raporu:
$VALIDATION_REPORT

İstihbarat çıktıları:
- $INTELLIGENCE_OUTPUT_DIR/intelligence_report_v0_1.json
- $INTELLIGENCE_OUTPUT_DIR/tactical_recommendation_report_v0_1.txt

Sonraki öneri:
$NEXT
EOF

DOWNLOADS_DIR="$HOME/storage/downloads/HPFA"
mkdir -p "$DOWNLOADS_DIR"
cp -f "$COORDINATOR_NOTE" "$DOWNLOADS_DIR/" 2>/dev/null || true

echo "[OK] Stage gate tamamlandı."
echo "Coordinator note: $COORDINATOR_NOTE"
