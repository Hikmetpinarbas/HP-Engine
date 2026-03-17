from __future__ import annotations

from hpfa.sequence.segment import segment_possessions, summarize_possessions, SegPolicy


def test_seq01_basic_segmentation_rules() -> None:
    # minimal synthetic stream reflecting your CSV fields
    events = [
        {"ID": "1", "half": 1, "start": 1.0, "end": 2.0, "team": "A", "action": "Pass", "code": "", "pos_x": 10, "pos_y": 20},
        {"ID": "2", "half": 1, "start": 3.0, "end": 3.5, "team": "A", "action": "Carry", "code": "", "pos_x": 15, "pos_y": 25},
        # restart => new possession begins at this row
        {"ID": "3", "half": 1, "start": 10.0, "end": 10.0, "team": "A", "action": "Throw-in", "code": "", "pos_x": 0, "pos_y": 0},
        {"ID": "4", "half": 1, "start": 12.0, "end": 12.2, "team": "A", "action": "Pass", "code": "", "pos_x": 20, "pos_y": 30},
        # team switch => new possession
        {"ID": "5", "half": 1, "start": 13.0, "end": 13.5, "team": "B", "action": "Interception", "code": "", "pos_x": 50, "pos_y": 40},
        # period boundary => new possession
        {"ID": "6", "half": 2, "start": 1.0, "end": 1.5, "team": "B", "action": "Pass", "code": "", "pos_x": 60, "pos_y": 45},
    ]

    seg = segment_possessions(events, SegPolicy(gap_max_seconds=8.0))
    pids = [e["possession_id"] for e in seg]

    assert pids[0] == 1
    assert pids[1] == 1
    # restart row starts a new possession
    assert pids[2] == 2
    assert pids[3] == 2
    # team switch creates new possession
    assert pids[4] == 3
    # half change creates new possession
    assert pids[5] == 4

    sums = summarize_possessions(seg)
    assert len(sums) == 4
    assert sums[0]["team"] == "A"
    assert sums[2]["team"] == "B"


def test_seq01_teamless_mode_still_segments_on_restart_gap_half() -> None:
    events = [
        {"ID": "1", "half": 1, "start": 1.0, "action": "Pass"},
        {"ID": "2", "half": 1, "start": 2.0, "action": "Carry"},
        {"ID": "3", "half": 1, "start": 20.5, "action": "Pass"},  # gap => new possession
        {"ID": "4", "half": 1, "start": 30.0, "action": "Throw-in"},  # restart => new possession
        {"ID": "5", "half": 2, "start": 1.0, "action": "Pass"},  # half => new possession
    ]
    seg = segment_possessions(events)
    pids = [e["possession_id"] for e in seg]
    assert pids == [1, 1, 2, 3, 4]
