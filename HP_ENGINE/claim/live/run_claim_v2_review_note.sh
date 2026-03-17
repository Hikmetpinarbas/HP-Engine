#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

RUN_DIR="${1:-}"
if [[ -z "$RUN_DIR" ]]; then
  echo "HATA: run klasörü vermelisin." >&2
  echo "KULLANIM: bash ~/hpfa/HP_ENGINE/claim/live/run_claim_v2_review_note.sh ~/hpfa/_diag/claim_v2_first_run" >&2
  exit 1
fi

SUMMARY_JSON="$RUN_DIR/claims_v2_summary.json"
SURFACE_JSON="$RUN_DIR/claims_v2_report_surface.json"

[[ -f "$SUMMARY_JSON" ]] || { echo "HATA: summary yok: $SUMMARY_JSON" >&2; exit 1; }
[[ -f "$SURFACE_JSON" ]] || { echo "HATA: report surface yok: $SURFACE_JSON" >&2; exit 1; }

TS="$(date +%Y%m%d_%H%M%S)"
OUT_TXT="$RUN_DIR/claim_v2_review_note_${TS}.txt"

python3 - "$SUMMARY_JSON" "$SURFACE_JSON" "$OUT_TXT" <<'PY'
import json
import sys

summary_path = sys.argv[1]
surface_path = sys.argv[2]
out_path = sys.argv[3]

with open(summary_path, "r", encoding="utf-8") as f:
    summary = json.load(f)

with open(surface_path, "r", encoding="utf-8") as f:
    surface = json.load(f)

top_obs = surface.get("top_observations", [])
top_diag = surface.get("top_diagnoses", [])
top_claims = surface.get("top_consolidated_claims", [])
suppressed = surface.get("suppressed_items", [])
contradictions = surface.get("contradiction_notes", [])
balance = surface.get("confidence_impact_balance", {})

lines = []
lines.append("HPFA CLAIM V2 REVIEW NOTE")
lines.append("========================")
lines.append("")

lines.append("GENEL DURUM")
lines.append("-----------")
lines.append(f"Observation toplamı: {summary.get('observation_total', 0)}")
lines.append(f"Diagnosis toplamı: {summary.get('diagnosis_total', 0)}")
lines.append(f"Consolidated claim toplamı: {summary.get('consolidated_claim_total', 0)}")
lines.append(f"Suppressed toplamı: {summary.get('suppressed_total', 0)}")
lines.append(f"Contradiction toplamı: {summary.get('contradiction_note_total', 0)}")
lines.append("")

lines.append("DENGE")
lines.append("-----")
lines.append(f"Ortalama confidence: {balance.get('avg_consolidated_confidence', 0)}")
lines.append(f"Ortalama impact: {balance.get('avg_consolidated_impact', 0)}")
lines.append("")

lines.append("USTTE KALAN ANA CLAIMLER")
lines.append("------------------------")
if not top_claims:
    lines.append("Final claim yok.")
else:
    for i, cl in enumerate(top_claims, start=1):
        phase = cl.get("phase", "")
        zone = cl.get("zone", "")
        family = cl.get("claim_family", "")
        conf = cl.get("confidence", "")
        imp = cl.get("impact", "")
        sample = cl.get("total_sample_size", "")
        text = cl.get("text", "")
        lines.append(f"{i}. phase={phase} | zone={zone} | family={family} | conf={conf} | impact={imp} | sample={sample}")
        lines.append(f"   {text}")

lines.append("")
lines.append("UST GÖZLEMLER")
lines.append("-------------")
if not top_obs:
    lines.append("Observation yok.")
else:
    for i, obs in enumerate(top_obs, start=1):
        phase = obs.get("phase", "")
        zone = obs.get("zone", "")
        otype = obs.get("observation_type", "")
        support = obs.get("support_score", "")
        sample = obs.get("sample_size", "")
        lines.append(f"{i}. phase={phase} | zone={zone} | type={otype} | support={support} | sample={sample}")

lines.append("")
lines.append("UST DIAGNOSISLER")
lines.append("----------------")
if not top_diag:
    lines.append("Diagnosis yok.")
else:
    for i, diag in enumerate(top_diag, start=1):
        phase = diag.get("phase", "")
        zone = diag.get("zone", "")
        dtype = diag.get("diagnosis_type", "")
        conf = diag.get("confidence", "")
        lines.append(f"{i}. phase={phase} | zone={zone} | type={dtype} | confidence={conf}")

lines.append("")
lines.append("SUPPRESSED ITEMS")
lines.append("----------------")
if not suppressed:
    lines.append("Suppressed item yok.")
else:
    for i, s in enumerate(suppressed, start=1):
        lines.append(f"{i}. {s}")

lines.append("")
lines.append("CONTRADICTION NOTES")
lines.append("-------------------")
if not contradictions:
    lines.append("Çelişki notu yok.")
else:
    for i, c in enumerate(contradictions, start=1):
        lines.append(f"{i}. {c}")

lines.append("")
lines.append("KOORDINATOR YORUMU")
lines.append("------------------")

obs_total = summary.get("observation_total", 0)
diag_total = summary.get("diagnosis_total", 0)
claim_total = summary.get("consolidated_claim_total", 0)
supp_total = summary.get("suppressed_total", 0)

if claim_total == 0:
    lines.append("Final claim üretilmedi. Önce observation/diagnosis hattı incelenmeli.")
else:
    lines.append("Claim zinciri çalışıyor.")

if obs_total > 12:
    lines.append("Observation hacmi yüksek. Gürültü kontrolü ve daha sert consolidation düşünülebilir.")

if claim_total > 8:
    lines.append("Final claim sayısı hâlâ yüksek. Report yüzeyi daha da sıkıştırılabilir.")

if supp_total > 0:
    lines.append("Suppression çalışıyor. Bu iyi; ama bastırılan claimler içerik açısından ayrıca gözden geçirilebilir.")

if contradictions:
    lines.append("Çelişki var. Conflict resolution katmanı güçlendirilmeli.")
else:
    lines.append("Bu koşuda çelişki görünmüyor.")

# Zone/phase değerlendirmesi
zones = {str(x.get("zone", "")) for x in top_obs}
phases = {str(x.get("phase", "")) for x in top_obs}

if "unknown_zone" in zones:
    lines.append("Zone recovery tam değil. Bağlam çıkarımı güçlendirilmeli.")
else:
    lines.append("Zone recovery çalışıyor.")

if "unknown_phase" in phases:
    lines.append("Phase normalization tam değil. Mapping genişletilmeli.")
else:
    lines.append("Phase normalization çalışıyor.")

lines.append("")
lines.append("SONRAKI ADIM")
lines.append("------------")
lines.append("Bir sonraki mantıklı iş: diagnosis quality pass.")
lines.append("Özellikle:")
lines.append("- falsifier başlangıcı")
lines.append("- invalidator başlangıcı")
lines.append("- mechanism hint kalitesini artırma")
lines.append("- pattern-only claim ile metric-backed claim ayrımı")

with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
PY

cp -f "$OUT_TXT" "$HOME/storage/downloads/" 2>/dev/null || true

echo "[OK] Review note üretildi:"
echo "$OUT_TXT"
echo "[OK] Telefona kopyalama denendi."
