#!/usr/bin/env python3
import json
import sys
from pathlib import Path

def load_json(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return json.load(f)

def mk_claim(claim_id, team_id, claim_type, level, support_score, blocked, evidence_refs, text, counter_scenario, break_condition):
    return {
        "claim_id": claim_id,
        "team_id": team_id,
        "claim_type": claim_type,
        "level": level,
        "support_score": round(support_score, 3),
        "blocked": blocked,
        "evidence_refs": evidence_refs,
        "text": text,
        "counter_scenario": counter_scenario,
        "break_condition": break_condition
    }

def main():
    if len(sys.argv) != 5:
        print("usage: claim_runtime_v1.py <base_json> <team_json> <context_json> <claims_out>", file=sys.stderr)
        sys.exit(1)

    base = load_json(sys.argv[1])
    team = load_json(sys.argv[2])
    context = load_json(sys.argv[3])
    claims_out = Path(sys.argv[4])

    teams = list(team.keys())
    claims = []
    cid = 0

    def next_id():
        nonlocal cid
        cid += 1
        return f"cl_{cid:06d}"

    for t in teams:
        tm = team[t]
        pat = tm["pattern_mix"]
        rates = tm["style_rates"]

        build_share = rates["build_up_share_of_patterns"]
        direct_share = rates["direct_attack_share_of_patterns"]
        trans_share = rates["direct_transition_share_of_patterns"]
        avg_prog = tm["avg_sequence_progression_m"]
        avg_dur = tm["avg_sequence_duration_sec"]
        avg_evt = tm["avg_events_per_sequence"]

        # build-up control claim
        blocked = build_share < 0.55
        claims.append(
            mk_claim(
                next_id(),
                t,
                "build_up_control_claim",
                "DERIVED",
                build_share,
                blocked,
                [f"team:{t}:pattern_mix", f"team:{t}:style_rates"],
                f"{t} build-up ağırlıklı ve daha yapısal bir hücum profili gösterdi.",
                f"{t} içindeki build-up payı uzun ama düşük etkili sequence birikiminden şişmiş olabilir.",
                "build_up_share_of_patterns < 0.55 ise claim bloke edilir."
            )
        )

        # directness claim
        direct_combo = round((direct_share + trans_share), 3)
        blocked = direct_combo < 0.45
        claims.append(
            mk_claim(
                next_id(),
                t,
                "directness_claim",
                "DERIVED",
                direct_combo,
                blocked,
                [f"team:{t}:pattern_mix", f"team:{t}:style_rates"],
                f"{t} daha direkt ve geçiş odaklı bir aksiyon profiline sahipti.",
                f"{t} için direktlik sinyali kısa sequence bias’ından geliyor olabilir; gerçek tehdit etkisi ayrı doğrulanmalıdır.",
                "direct_attack_share_of_patterns + direct_transition_share_of_patterns < 0.45 ise claim bloke edilir."
            )
        )

        # progression claim
        prog_score = 0 if avg_prog is None else min(avg_prog / 40.0, 1.0)
        blocked = (avg_prog is None) or (avg_prog < 30)
        claims.append(
            mk_claim(
                next_id(),
                t,
                "progression_claim",
                "DERIVED",
                prog_score,
                blocked,
                [f"team:{t}:avg_sequence_progression_m"],
                f"{t} sequence başına anlamlı bir ilerleme hacmi üretti.",
                f"{t} progression metriği birkaç uzun sequence tarafından yukarı çekilmiş olabilir.",
                "avg_sequence_progression_m < 30 ise claim bloke edilir."
            )
        )

        # tempo claim
        # kısa süre + direkt yapı = hızlı tempo
        if avg_dur is None:
            tempo_score = 0
        else:
            tempo_score = min((25 - min(avg_dur, 25)) / 25.0, 1.0)
        blocked = avg_dur is None
        claims.append(
            mk_claim(
                next_id(),
                t,
                "tempo_claim",
                "DERIVED",
                tempo_score,
                blocked,
                [f"team:{t}:avg_sequence_duration_sec"],
                f"{t} tempo profili kısa sequence döngüleri üzerinden daha hızlı aktı.",
                f"{t} için tempo okuması sadece sequence süresine dayanıyor; ritim kırılmaları ayrıca ölçülmeli.",
                "avg_sequence_duration_sec yoksa claim bloke edilir."
            )
        )

    # comparative claims
    comp = context.get("comparison", {})
    a = comp.get("team_a")
    b = comp.get("team_b")

    if a and b:
        build_delta = comp.get("build_up_share_delta", 0)
        direct_delta = comp.get("direct_attack_share_delta", 0)
        prog_delta = comp.get("avg_sequence_progression_delta", 0)
        dur_delta = comp.get("avg_sequence_duration_delta", 0)

        claims.append(
            mk_claim(
                next_id(),
                f"{a}_vs_{b}",
                "comparative_build_up_claim",
                "DERIVED",
                abs(build_delta),
                abs(build_delta) < 0.10,
                ["context:comparison"],
                f"{b} {a}'ya göre daha build-up odaklı bir yapı gösterdi." if build_delta < 0 else f"{a} {b}'ye göre daha build-up odaklı bir yapı gösterdi.",
                "Build-up farkı pattern threshold seçiminden etkilenmiş olabilir.",
                "abs(build_up_share_delta) < 0.10 ise claim bloke edilir."
            )
        )

        claims.append(
            mk_claim(
                next_id(),
                f"{a}_vs_{b}",
                "comparative_directness_claim",
                "DERIVED",
                abs(direct_delta),
                abs(direct_delta) < 0.08,
                ["context:comparison"],
                f"{a} {b}'ye göre daha direct-attack eğilimliydi." if direct_delta > 0 else f"{b} {a}'ya göre daha direct-attack eğilimliydi.",
                "Directness farkı bazı overlap vakalarından etkilenmiş olabilir.",
                "abs(direct_attack_share_delta) < 0.08 ise claim bloke edilir."
            )
        )

        claims.append(
            mk_claim(
                next_id(),
                f"{a}_vs_{b}",
                "comparative_progression_claim",
                "DERIVED",
                min(abs(prog_delta) / 10.0, 1.0),
                abs(prog_delta) < 3.0,
                ["context:comparison"],
                f"{b} sequence başına ilerleme kalitesinde {a}'nın önündeydi." if prog_delta < 0 else f"{a} sequence başına ilerleme kalitesinde {b}'nin önündeydi.",
                "Progression farkı birkaç uzun possession tarafından taşınmış olabilir.",
                "abs(avg_sequence_progression_delta) < 3.0 ise claim bloke edilir."
            )
        )

    with open(claims_out, "w", encoding="utf-8") as f:
        for row in claims:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {
        "match_id": base.get("match_id"),
        "claim_total": len(claims),
        "blocked_total": sum(1 for c in claims if c["blocked"]),
        "open_total": sum(1 for c in claims if not c["blocked"])
    }

    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
