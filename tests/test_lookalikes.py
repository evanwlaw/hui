"""Lookalikes (pipeline/lookalikes.py) and their evaluation, on real characters.

Decompositions and radicals are copied from Make Me a Hanzi.
"""

from typing import Any

import pytest

from pipeline.evaluate_lookalikes import nearest_lessons, parse_eval, recall
from pipeline.lookalikes import LOOKALIKES_PATH, decompositions, parse, parse_lookalikes, radicals_of, score, similar

RECORDS = {
    "请": ("⿰讠青", "讠"),
    "清": ("⿰氵青", "氵"),
    "情": ("⿰忄青", "忄"),
    "语": ("⿰讠吾", "讠"),
    "青": ("⿱龶月", "青"),
    "根": ("⿰木艮", "木"),
    "银": ("⿰钅艮", "钅"),
    "树": ("⿰木对", "木"),
    "们": ("⿰亻门", "亻"),
    "门": ("⿰⿱丶丨？", "门"),
    "他": ("⿰亻也", "亻"),
    "她": ("⿰女也", "女"),
    "大": ("⿻一人", "大"),
    "太": ("⿵大丶", "大"),
    "因": ("⿴囗大", "囗"),
    "困": ("⿴囗木", "囗"),
    "未": ("⿻一木", "木"),
    "末": ("⿻木一", "木"),
    "日": ("⿴口一", "日"),
    "曰": ("⿴口一", "曰"),
    "人": ("？", "人"),
    "入": ("？", "入"),
    "行": ("⿰彳亍", "行"),
}
COMPONENTS: dict[str, dict[str, Any]] = {
    character: {"simplified": character, "decomposition": decomposition, "radical": radical, "etymology": None}
    for character, (decomposition, radical) in RECORDS.items()
}
TREES = decompositions(COMPONENTS)
RADICALS = radicals_of(COMPONENTS)


def alike(first: str, second: str) -> float:
    return score(first, second, TREES, radicals=RADICALS)


def test_parse_reads_nested_layouts_and_rejects_malformed_ones():
    assert parse("⿰讠青") == ("⿰", ["讠", "青"])
    assert parse("⿱⺈⿻口儿") == ("⿱", ["⺈", ("⿻", ["口", "儿"])])
    assert parse("？") == "？"
    assert parse("⿰讠") is None
    assert parse("⿰讠青月") is None


def test_same_large_part_beats_same_radical():
    assert alike("请", "清") > alike("请", "语")  # 青 is the distinctive part
    assert alike("根", "银") > alike("根", "树")
    assert alike("请", "清") == alike("清", "请")


def test_containment_identical_layouts_and_rearranged_parts():
    assert alike("大", "太") == pytest.approx(0.8)  # a dot added
    assert alike("们", "门") == pytest.approx(0.75)  # a radical added
    assert alike("因", "大") < 0.75  # but not inside an enclosing frame
    assert alike("日", "曰") == pytest.approx(0.95)
    assert alike("未", "末") == pytest.approx(0.8)  # same parts, other layout
    assert alike("因", "困") >= 0.6  # the frame dominates
    assert alike("人", "入") == 0.0  # no decomposition to compare
    assert alike("请", "行") == 0.0


def test_similar_ranks_curated_pairs_first_and_only_taught_characters():
    taught = ["他", "她", "们", "门", "请", "清", "情", "语", "人", "入", "大", "太", "根", "银", "树"]
    ranked = similar(taught, TREES, [("人", "入"), ("己", "已")], radicals=RADICALS)
    assert ranked["人"][0] == "入" and ranked["入"][0] == "人"  # curated, both directions
    assert ranked["请"][:2] == ["清", "情"]
    assert ranked["们"][0] == "门"
    assert ranked["根"][0] == "银"
    assert all(other in taught for others in ranked.values() for other in others)
    assert "己" not in ranked  # curated pairs of untaught characters are ignored


def test_curated_lookalikes_file_parses_and_never_overlaps_the_evaluation_set():
    from pipeline.evaluate_lookalikes import EVAL_PATH

    curated = parse_lookalikes(LOOKALIKES_PATH.read_text("utf-8"))
    evaluation = parse_eval(EVAL_PATH.read_text("utf-8"))
    assert ("人", "入") in curated
    assert len(evaluation) >= 100
    assert not {frozenset(pair) for pair in curated} & {frozenset(pair) for pair in evaluation}
    with pytest.raises(ValueError):
        parse_lookalikes("char\tother\n")


def test_recall_counts_both_directions_and_the_nearest_lesson_baseline():
    ranked = {"请": ["清", "情"], "清": ["情"]}
    assert recall(ranked, [("请", "清")]) == (1, 2)  # 清 → 请 missed
    records = [
        {"simplified": character, "readings": [{"lesson": lesson}]}
        for character, lesson in [("的", 1), ("了", 2), ("我", 3), ("是", 4)]
    ]
    assert nearest_lessons(records, count=2)["了"] == ["的", "我"]
