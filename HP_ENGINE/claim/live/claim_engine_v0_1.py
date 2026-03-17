#!/usr/bin/env python3
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

structure_path = Path(sys.argv[1])
pattern_path = Path(sys.argv[2])
metric_team_path = Path(sys.argv[3])
claims_path = Path(sys.argv[4])
summary_path = Path(sys.argv[5])
trace_path = Path(sys.argv[6])

if not structure_path.exists():
    raise SystemExit(f"MISSING_STRUCTURE={structure_path}")
if not pattern_path.exists():
    raise SystemExit(f"MISSING_PATTERN={pattern_path}")
# metric_team_path opsiyonel olabilir
metric_available = metric_team_path.exists()

structures = []
with structure_path.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        structures.append(json.loads(s))

patterns = []
with pattern_path.open("r", encoding="utf-8") as f:
    for line in f:
        s = line.strip()
        if not s:
            continue
        patterns.append(json.loads(s))

metric_team = {}
if metric_available:
    try:
        metric_team = json.loads(metric_team_path.read_text(encoding="utf-8"))
    except Exception:
        metric_team = {}

team_structures = defaultdict(list)
team_patterns = defaultdict(list)

for s in structures:
    team_structures[str(s.get("team_id"))].append(s)

for p in patterns:
    team_patterns[str(p.get("team_id"))].append(p)

trace_lines = []
claims = []
claim_counter = Counter()

def pct(n, d):
    return round((n / d), 3) if d else 0.0

def build_claim(team_id, claim_type, claim_text, confidence, support_patterns, support_structures, support_metrics, counter_scenario, abstain, reason):
    return {
        "claim_id": f"CLAIM__{team_id}__{claim_type}",
        "team_id": team_id,
        "claim_type": claim_type,
        "claim_text": claim_text,
        "confidence": confidence,
        "supporting_patterns": support_patterns,
        "supporting_structures": support_structures,
        "supporting_metrics": support_metrics,
        "counter_scenario": counter_scenario,
        "abstain": abstain,
        "reason": reason,
    }

for team_id in sorted(set(list(team_structures.keys()) + list(team_patterns.keys()))):
    if team_id in ("UNKNOWN_TEAM", "", "None"):
        continue

    srows = team_structures.get(team_id, [])
    prows = team_patterns.get(team_id, [])

    if not srows and not prows:
        continue

    dom_struct = Counter(x.get("dominant_structure") for x in srows)
    pat_types = Counter(x.get("pattern_type") for x in prows)

    total_struct = len(srows)
    total_pat = len(prows)

    pass_share = pct(dom_struct.get("PASS_CHAIN", 0), total_struct)
    prog_share = pct(dom_struct.get("PROGRESSION_CHAIN", 0), total_struct)
    regain_share = pct(dom_struct.get("REGAIN_CHAIN", 0), total_struct)
    restart_share = pct(dom_struct.get("RESTART_CHAIN", 0), total_struct)
    pressure_share = pct(dom_struct.get("PRESSURE_CHAIN", 0), total_struct)

    build_up_count = pat_types.get("sustained_build_up", 0)
    transition_count = pat_types.get("direct_transition", 0)
    counter_count = pat_types.get("counter_attack", 0)
    direct_count = pat_types.get("direct_attack", 0)
    restart_count = pat_types.get("set_piece_restart", 0)

    # 1) build-up reliance
    if build_up_count >= 3 and pass_share >= 0.35:
        claims.append(build_claim(
            team_id,
            "build_up_reliance",
            "Takım organize yerleşik hücum ve pas temelli kurulum eğilimi gösteriyor.",
            "high" if build_up_count >= 5 else "medium",
            {"sustained_build_up": build_up_count},
            {"PASS_CHAIN": dom_struct.get("PASS_CHAIN", 0)},
            {"pass_chain_share": pass_share},
            "Bu görünüm rakibin geride beklemesinden kaynaklanmış olabilir; tempo ve skor durumu ayrıca kontrol edilmelidir.",
            False,
            "pattern+structure threshold met"
        ))
        claim_counter["build_up_reliance"] += 1
        trace_lines.append(f"CLAIM\tteam={team_id}\ttype=build_up_reliance")

    # 2) transition reliance
    if transition_count >= 2 and regain_share >= 0.15:
        claims.append(build_claim(
            team_id,
            "transition_reliance",
            "Takım top kazanımı sonrası geçiş odaklı hücum sinyali veriyor.",
            "high" if transition_count >= 4 else "medium",
            {"direct_transition": transition_count, "counter_attack": counter_count},
            {"REGAIN_CHAIN": dom_struct.get("REGAIN_CHAIN", 0)},
            {"regain_chain_share": regain_share},
            "Bu görünüm rakibin top kaybı yoğunluğundan beslenmiş olabilir; farklı maç örnekleriyle doğrulanmalıdır.",
            False,
            "transition pattern + regain structure met"
        ))
        claim_counter["transition_reliance"] += 1
        trace_lines.append(f"CLAIM\tteam={team_id}\ttype=transition_reliance")

    # 3) direct attack tendency
    if direct_count >= 2 and prog_share >= 0.15:
        claims.append(build_claim(
            team_id,
            "direct_attack_tendency",
            "Takım kısa sekanslı, dikey ve erken sonlandırılan hücum eğilimi gösteriyor.",
            "medium",
            {"direct_attack": direct_count},
            {"PROGRESSION_CHAIN": dom_struct.get("PROGRESSION_CHAIN", 0)},
            {"progression_chain_share": prog_share},
            "Bu eğilim küçük örneklemli olabilir; terminal aksiyon kümeleri ayrıca gözden geçirilmelidir.",
            False,
            "direct attack threshold met"
        ))
        claim_counter["direct_attack_tendency"] += 1
        trace_lines.append(f"CLAIM\tteam={team_id}\ttype=direct_attack_tendency")

    # 4) restart orientation
    if restart_count >= 2 and restart_share >= 0.03:
        claims.append(build_claim(
            team_id,
            "restart_orientation",
            "Takımın bazı hücum girişleri yeniden başlatma anlarından organize oluyor.",
            "medium",
            {"set_piece_restart": restart_count},
            {"RESTART_CHAIN": dom_struct.get("RESTART_CHAIN", 0)},
            {"restart_chain_share": restart_share},
            "Bu görünüm maç içi restart yoğunluğuna bağlı olabilir; takım kimliği olarak genellemeden önce çok maçlı doğrulama gerekir.",
            False,
            "restart threshold met"
        ))
        claim_counter["restart_orientation"] += 1
        trace_lines.append(f"CLAIM\tteam={team_id}\ttype=restart_orientation")

    # 5) pressure signal
    if pressure_share >= 0.05:
        claims.append(build_claim(
            team_id,
            "pressure_signal",
            "Takımın baskı ve bozucu aksiyon sinyali mevcut, ancak bu aşamada yüksek pres iddiası için ek kanıt gerekir.",
            "low" if pressure_share < 0.10 else "medium",
            {"direct_transition": transition_count},
            {"PRESSURE_CHAIN": dom_struct.get("PRESSURE_CHAIN", 0)},
            {"pressure_chain_share": pressure_share},
            "Baskı sinyali bireysel duel/foul kümelerinden şişmiş olabilir; daha güçlü claim için çok maçlı pressure validation gerekir.",
            False,
            "pressure structure observed"
        ))
        claim_counter["pressure_signal"] += 1
        trace_lines.append(f"CLAIM\tteam={team_id}\ttype=pressure_signal")

    # abstain fallback
    if not any(c["team_id"] == team_id for c in claims):
        claims.append(build_claim(
            team_id,
            "abstain",
            "Bu takım için güvenilir futbol iddiası üretmek adına yeterli pattern-structure birleşimi oluşmadı.",
            "low",
            {},
            {},
            {},
            "Daha fazla maç, daha güçlü threshold veya richer context ile yeniden değerlendirilmelidir.",
            True,
            "insufficient joint evidence"
        ))
        claim_counter["abstain"] += 1
        trace_lines.append(f"CLAIM\tteam={team_id}\ttype=abstain")

with claims_path.open("w", encoding="utf-8") as f:
    for row in claims:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

summary = {
    "team_total": len(sorted(set(c["team_id"] for c in claims))),
    "claim_total": len(claims),
    "by_claim_type": dict(claim_counter),
    "metric_available": metric_available,
    "structure_path": str(structure_path),
    "pattern_path": str(pattern_path),
    "metric_team_path": str(metric_team_path),
}

with summary_path.open("w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

with trace_path.open("w", encoding="utf-8") as f:
    f.write("\n".join(trace_lines) + "\n")
