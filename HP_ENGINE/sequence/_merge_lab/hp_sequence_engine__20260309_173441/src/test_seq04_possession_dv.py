from __future__ import annotations

from hpfa.sequence.possession_dv import summarize_possessions_dv

def test_seq04_summarize_basic() -> None:
    seg = [
        {"ID":"1","possession_id":"1","half":"1","team":"A","start":"1","action":"Pass","code":"","pos_x":"10","pos_y":"10"},
        {"ID":"2","possession_id":"1","half":"1","team":"A","start":"2","action":"Shot","code":"","pos_x":"60","pos_y":"50"},
        {"ID":"3","possession_id":"2","half":"1","team":"B","start":"3","action":"Pass","code":"","pos_x":"20","pos_y":"20"},
    ]
    dv = [
        {"ID":"1","dV":"0.1","half":"1","start":"1","action":"Pass","code":"","team":"A","pos_x":"10","pos_y":"10"},
        {"ID":"2","dV":"0.5","half":"1","start":"2","action":"Shot","code":"","team":"A","pos_x":"60","pos_y":"50"},
        {"ID":"3","dV":"-0.2","half":"1","start":"3","action":"Pass","code":"","team":"B","pos_x":"20","pos_y":"20"},
    ]
    rows = summarize_possessions_dv(seg, dv)
    assert len(rows) == 2
    r1 = [r for r in rows if r["possession_id"] == 1][0]
    assert float(r1["dv_net"]) > 0
    r2 = [r for r in rows if r["possession_id"] == 2][0]
    assert float(r2["dv_net"]) < 0
