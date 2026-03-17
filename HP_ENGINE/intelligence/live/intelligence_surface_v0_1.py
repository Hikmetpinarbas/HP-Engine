#!/data/data/com.termux/files/usr/bin/python3
# -*- coding: utf-8 -*-

import json
import os
import sys
from collections import Counter, defaultdict

def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def read_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def macro_family_label(claim_family):
    cf = str(claim_family or "").strip().lower()
    if cf == "build_up_structural_signal":
        return "build_up"
    if cf == "transition_attack_tendency":
        return "transition_attack"
    if cf == "progression_route_signal":
        return "progression"
    if cf == "pressing_bias_signal":
        return "pressing"
    return "other"

def zone_label(zone):
    z = str(zone or "").strip().lower()
    if not z:
        return "unknown_zone"
    return z

def build_profile_summary(claims):
    family_counts = Counter(macro_family_label(c.get("claim_family")) for c in claims)
    zone_counts = Counter(zone_label(c.get("zone")) for c in claims)

    dominant_family = family_counts.most_common(1)[0][0] if family_counts else "unknown"
    dominant_zone = zone_counts.most_common(1)[0][0] if zone_counts else "unknown_zone"

    if dominant_family == "build_up":
        summary = f"Takımın baskın yüzeyi build-up temelli görünüyor; en görünür kanal {dominant_zone}."
    elif dominant_family == "transition_attack":
        summary = f"Takımın baskın yüzeyi geçiş hücumu temelli görünüyor; en görünür kanal {dominant_zone}."
    elif dominant_family == "progression":
        summary = f"Takımın baskın yüzeyi ilerleme rotaları üzerinden şekilleniyor; öne çıkan bölge {dominant_zone}."
    elif dominant_family == "pressing":
        summary = f"Takımın baskın yüzeyi baskı davranışı üzerinden şekilleniyor; öne çıkan bölge {dominant_zone}."
    else:
        summary = f"Takımın baskın yüzeyi karışık görünüyor; öne çıkan bölge {dominant_zone}."

    return summary, family_counts, zone_counts

def build_strengths(claims):
    strengths = []

    for cl in claims:
        fam = macro_family_label(cl.get("claim_family"))
        zone = zone_label(cl.get("zone"))
        sample = cl.get("total_sample_size", 0)
        conf = cl.get("confidence", 0.0)

        if fam == "build_up":
            strengths.append({
                "type": "build_up_strength",
                "text": f"{zone} üzerinden build-up tekrarı görülüyor.",
                "confidence": conf,
                "sample_size": sample,
                "supporting_claim_ids": [cl.get("claim_id")]
            })

        elif fam == "transition_attack":
            strengths.append({
                "type": "transition_strength",
                "text": f"{zone} üzerinden geçiş hücumu tekrarı görülüyor.",
                "confidence": conf,
                "sample_size": sample,
                "supporting_claim_ids": [cl.get("claim_id")]
            })

        elif fam == "progression":
            strengths.append({
                "type": "progression_strength",
                "text": f"{zone} üzerinden ilerleme hattı tekrarı görülüyor.",
                "confidence": conf,
                "sample_size": sample,
                "supporting_claim_ids": [cl.get("claim_id")]
            })

    strengths = sorted(strengths, key=lambda x: (x["confidence"], x["sample_size"]), reverse=True)
    return strengths[:6]

def build_risk_signals(claims):
    risks = []

    transition_claims = [c for c in claims if macro_family_label(c.get("claim_family")) == "transition_attack"]
    build_claims = [c for c in claims if macro_family_label(c.get("claim_family")) == "build_up"]

    if len(transition_claims) >= 3:
        risks.append({
            "type": "transition_dependency_risk",
            "text": "Takımın geçiş hücumu yüzeyi belirgin; geçiş penceresi kapanırsa üretim daralabilir.",
            "supporting_claim_ids": [c.get("claim_id") for c in transition_claims[:4]]
        })

    if len(build_claims) >= 2:
        risks.append({
            "type": "channel_lock_risk",
            "text": "Build-up kanal bazlı çalışıyor; kanal bağlantısı erken baskıyla daraltılırsa kurulum kalitesi düşebilir.",
            "supporting_claim_ids": [c.get("claim_id") for c in build_claims[:3]]
        })

    if not risks:
        risks.append({
            "type": "limited_risk_surface",
            "text": "Bu koşuda belirgin ek risk yüzeyi sınırlı görünüyor.",
            "supporting_claim_ids": []
        })

    return risks

def build_opponent_action_surface(claims):
    actions = []
    seen = set()

    for cl in claims:
        fam = macro_family_label(cl.get("claim_family"))
        zone = zone_label(cl.get("zone"))
        hints = cl.get("treatment_hints", []) or []

        for hint in hints:
            key = (fam, zone, hint)
            if key in seen:
                continue
            seen.add(key)

            if fam == "build_up":
                text = f"{zone} bağlantısını erken daraltmak mantıklı görünüyor."
            elif fam == "transition_attack":
                text = f"{zone} geçiş çıkışını geciktirmek değer üretebilir."
            elif fam == "progression":
                text = f"{zone} ilerleme hattını kapatmak mantıklı görünüyor."
            elif fam == "pressing":
                text = f"{zone} baskı yönlendirmesini terslemek denenebilir."
            else:
                text = f"{zone} bağlamında kontrollü kısıtlama denenebilir."

            actions.append({
                "type": "bounded_opponent_action",
                "zone": zone,
                "family": fam,
                "text": text,
                "treatment_hint": hint,
                "supporting_claim_ids": [cl.get("claim_id")]
            })

    return actions[:6]

def render_txt(surface):
    lines = []
    lines.append("HPFA INTELLIGENCE SURFACE V0.1")
    lines.append("=============================")
    lines.append("")
    lines.append("PROFILE SUMMARY")
    lines.append("---------------")
    lines.append(surface.get("profile_summary", ""))
    lines.append("")
    lines.append("STRENGTHS")
    lines.append("---------")
    for i, item in enumerate(surface.get("strengths", []), start=1):
        lines.append(f"{i}. {item.get('text')}")
    lines.append("")
    lines.append("RISK SIGNALS")
    lines.append("------------")
    for i, item in enumerate(surface.get("risk_signals", []), start=1):
        lines.append(f"{i}. {item.get('text')}")
    lines.append("")
    lines.append("OPPONENT ACTION SURFACE")
    lines.append("-----------------------")
    for i, item in enumerate(surface.get("opponent_action_surface", []), start=1):
        lines.append(f"{i}. {item.get('text')}")
    lines.append("")
    lines.append("SUPPORTING CLAIM IDS")
    lines.append("--------------------")
    claim_ids = surface.get("supporting_claim_ids", [])
    if claim_ids:
        for cid in claim_ids:
            lines.append(f"- {cid}")
    else:
        lines.append("Yok")
    return "\n".join(lines)

def main():
    if len(sys.argv) != 3:
        print("KULLANIM: intelligence_surface_v0_1.py <claims_v2_consolidated.jsonl> <output_dir>", file=sys.stderr)
        return 1

    claims_path = sys.argv[1]
    output_dir = sys.argv[2]

    claims = read_jsonl(claims_path)
    os.makedirs(output_dir, exist_ok=True)

    profile_summary, family_counts, zone_counts = build_profile_summary(claims)
    strengths = build_strengths(claims)
    risk_signals = build_risk_signals(claims)
    opponent_action_surface = build_opponent_action_surface(claims)

    supporting_claim_ids = []
    for cl in claims:
        cid = cl.get("claim_id")
        if cid and cid not in supporting_claim_ids:
            supporting_claim_ids.append(cid)

    surface = {
        "profile_summary": profile_summary,
        "strengths": strengths,
        "risk_signals": risk_signals,
        "opponent_action_surface": opponent_action_surface,
        "supporting_claim_ids": supporting_claim_ids,
        "family_counts": dict(family_counts),
        "zone_counts": dict(zone_counts)
    }

    json_path = os.path.join(output_dir, "intelligence_surface_v0_1.json")
    txt_path = os.path.join(output_dir, "intelligence_surface_v0_1.txt")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(surface, f, ensure_ascii=False, indent=2)

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(render_txt(surface))

    print("[OK] Intelligence surface üretildi.")
    print(json_path)
    print(txt_path)
    return 0

if __name__ == "__main__":
    sys.exit(main())
