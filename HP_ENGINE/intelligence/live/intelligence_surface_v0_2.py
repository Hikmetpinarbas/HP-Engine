#!/data/data/com.termux/files/usr/bin/python3
# -*- coding: utf-8 -*-

import json
import os
import sys
from collections import Counter, defaultdict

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
    return z if z else "unknown_zone"

def band_avg(values):
    if not values:
        return 0.0
    return round(sum(values) / len(values), 4)

def build_profile_summary(claims):
    family_counts = Counter(macro_family_label(c.get("claim_family")) for c in claims)
    zone_counts = Counter(zone_label(c.get("zone")) for c in claims)

    dominant_families = [x[0] for x in family_counts.most_common(2)]
    dominant_zones = [x[0] for x in zone_counts.most_common(3)]

    has_transition = "transition_attack" in family_counts
    has_build = "build_up" in family_counts
    has_progression = "progression" in family_counts

    if has_transition and has_build:
        summary = "Takım geçiş hücumu ağırlıklı görünüyor; buna kanal bazlı build-up tekrarları eşlik ediyor."
    elif has_build and has_progression:
        summary = "Takım build-up ve ilerleme hattı üzerinden yapı kuruyor gibi görünüyor."
    elif has_transition:
        summary = "Takımın baskın yüzeyi geçiş hücumu temelli görünüyor."
    elif has_build:
        summary = "Takımın baskın yüzeyi build-up temelli görünüyor."
    else:
        summary = "Takımın baskın yüzeyi karışık görünüyor."

    if dominant_zones:
        summary += f" Öne çıkan bölgeler: {', '.join(dominant_zones[:3])}."

    return summary, family_counts, zone_counts

def compress_strengths(claims):
    grouped = defaultdict(lambda: {
        "claim_ids": [],
        "zones": [],
        "confidences": [],
        "samples": []
    })

    for cl in claims:
        fam = macro_family_label(cl.get("claim_family"))
        grouped[fam]["claim_ids"].append(cl.get("claim_id"))
        grouped[fam]["zones"].append(zone_label(cl.get("zone")))
        grouped[fam]["confidences"].append(float(cl.get("confidence", 0.0)))
        grouped[fam]["samples"].append(int(cl.get("total_sample_size", 0)))

    strengths = []

    for fam, data in grouped.items():
        zones = sorted(set(data["zones"]))
        avg_conf = band_avg(data["confidences"])
        total_sample = sum(data["samples"])

        if fam == "build_up":
            text = f"Takım build-up fazında kanal bazlı kurulum tekrarları gösteriyor ({', '.join(zones)})."
            stype = "compressed_build_up_strength"
        elif fam == "transition_attack":
            text = f"Takım geçiş hücumunda çoklu çıkış hattı üretiyor ({', '.join(zones)})."
            stype = "compressed_transition_strength"
        elif fam == "progression":
            text = f"Takım belirli ilerleme hatlarını tekrar ediyor ({', '.join(zones)})."
            stype = "compressed_progression_strength"
        elif fam == "pressing":
            text = f"Takım baskı yönelimini belirli bölgelerde tekrar ediyor ({', '.join(zones)})."
            stype = "compressed_pressing_strength"
        else:
            text = f"Takım ilgili bağlamlarda tekrar eden sinyaller gösteriyor ({', '.join(zones)})."
            stype = "compressed_generic_strength"

        strengths.append({
            "type": stype,
            "text": text,
            "zones": zones,
            "confidence": avg_conf,
            "sample_size": total_sample,
            "supporting_claim_ids": [x for x in data["claim_ids"] if x]
        })

    strengths = sorted(strengths, key=lambda x: (x["confidence"], x["sample_size"]), reverse=True)
    return strengths[:4]

def compress_risk_signals(claims):
    risks = []

    transition_claims = [c for c in claims if macro_family_label(c.get("claim_family")) == "transition_attack"]
    build_claims = [c for c in claims if macro_family_label(c.get("claim_family")) == "build_up"]

    if len(transition_claims) >= 2:
        zones = sorted(set(zone_label(c.get("zone")) for c in transition_claims))
        risks.append({
            "type": "transition_dependency_risk",
            "text": f"Geçiş yüzeyi belirgin. Geçiş penceresi ve ilk çıkış hattı kapanırsa üretim daralabilir ({', '.join(zones)}).",
            "supporting_claim_ids": [c.get("claim_id") for c in transition_claims if c.get("claim_id")]
        })

    if len(build_claims) >= 2:
        zones = sorted(set(zone_label(c.get("zone")) for c in build_claims))
        risks.append({
            "type": "channel_lock_risk",
            "text": f"Build-up kanal bazlı çalışıyor. Kanal bağlantıları baskıyla daraltılırsa kurulum kalitesi düşebilir ({', '.join(zones)}).",
            "supporting_claim_ids": [c.get("claim_id") for c in build_claims if c.get("claim_id")]
        })

    if not risks:
        risks.append({
            "type": "limited_risk_surface",
            "text": "Bu koşuda belirgin ek risk yüzeyi sınırlı görünüyor.",
            "supporting_claim_ids": []
        })

    return risks[:3]

def compress_opponent_actions(claims):
    family_groups = defaultdict(lambda: {
        "zones": [],
        "claim_ids": [],
        "hints": []
    })

    for cl in claims:
        fam = macro_family_label(cl.get("claim_family"))
        family_groups[fam]["zones"].append(zone_label(cl.get("zone")))
        family_groups[fam]["claim_ids"].append(cl.get("claim_id"))
        family_groups[fam]["hints"].extend(cl.get("treatment_hints", []) or [])

    actions = []

    if "transition_attack" in family_groups:
        zones = sorted(set(family_groups["transition_attack"]["zones"]))
        actions.append({
            "type": "compressed_transition_action",
            "family": "transition_attack",
            "zones": zones,
            "text": f"Geçişin ilk çıkış pasını ve kanal serbest bırakmasını geciktirmek değer üretebilir ({', '.join(zones)}).",
            "treatment_hints": sorted(set(family_groups["transition_attack"]["hints"])),
            "supporting_claim_ids": [x for x in family_groups["transition_attack"]["claim_ids"] if x]
        })

    if "build_up" in family_groups:
        zones = sorted(set(family_groups["build_up"]["zones"]))
        actions.append({
            "type": "compressed_build_up_action",
            "family": "build_up",
            "zones": zones,
            "text": f"Build-up kanal bağlantılarını erken daraltmak mantıklı görünüyor ({', '.join(zones)}).",
            "treatment_hints": sorted(set(family_groups["build_up"]["hints"])),
            "supporting_claim_ids": [x for x in family_groups["build_up"]["claim_ids"] if x]
        })

    if "progression" in family_groups:
        zones = sorted(set(family_groups["progression"]["zones"]))
        actions.append({
            "type": "compressed_progression_action",
            "family": "progression",
            "zones": zones,
            "text": f"İlerleme hattını daraltmak mantıklı görünüyor ({', '.join(zones)}).",
            "treatment_hints": sorted(set(family_groups["progression"]["hints"])),
            "supporting_claim_ids": [x for x in family_groups["progression"]["claim_ids"] if x]
        })

    return actions[:4]

def render_txt(surface):
    lines = []
    lines.append("HPFA INTELLIGENCE SURFACE V0.2")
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
    for cid in surface.get("supporting_claim_ids", []):
        lines.append(f"- {cid}")
    return "\n".join(lines)

def main():
    if len(sys.argv) != 3:
        print("KULLANIM: intelligence_surface_v0_2.py <claims_v2_consolidated.jsonl> <output_dir>", file=sys.stderr)
        return 1

    claims_path = sys.argv[1]
    output_dir = sys.argv[2]

    claims = read_jsonl(claims_path)
    os.makedirs(output_dir, exist_ok=True)

    profile_summary, family_counts, zone_counts = build_profile_summary(claims)
    strengths = compress_strengths(claims)
    risk_signals = compress_risk_signals(claims)
    opponent_action_surface = compress_opponent_actions(claims)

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

    json_path = os.path.join(output_dir, "intelligence_surface_v0_2.json")
    txt_path = os.path.join(output_dir, "intelligence_surface_v0_2.txt")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(surface, f, ensure_ascii=False, indent=2)

    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(render_txt(surface))

    print("[OK] Intelligence surface v0.2 üretildi.")
    print(json_path)
    print(txt_path)
    return 0

if __name__ == "__main__":
    sys.exit(main())
