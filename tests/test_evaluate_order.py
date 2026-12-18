"""Tests for pipeline/evaluate_order.py."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.evaluate_order import evaluate, frequency_order_steps, readable_curve, share_at

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "mvp_export.json").read_text("utf-8"))
WORDS: list[dict] = FIXTURE["words"]


def test_readable_curve_counts_a_word_once_all_its_readings_are_taught() -> None:
    words = [([("银", "yin2"), ("行", "hang2")], 10.0), ([("行", "xing2")], 5.0), ([], 7.0)]  # the last is never readable
    curve = readable_curve([[("行", "xing2")], [("银", "yin2")], [("行", "hang2")]], words)
    assert curve == [(1, 5.0), (2, 5.0), (3, 15.0)]


def test_share_at_counts_a_two_reading_lesson_only_when_both_fit() -> None:
    curve = [(1, 5.0), (3, 15.0)]  # the second step teaches two readings
    assert share_at(curve, 2, 20.0) == 0.25
    assert share_at(curve, 3, 20.0) == 0.75


def test_frequency_order_puts_the_most_used_reading_first() -> None:
    steps = frequency_order_steps([word for word in WORDS if word["simplified"] in ("的", "真的", "了")])
    assert steps[0] == [("的", "de5")]  # 的 alone plus 真的


def test_evaluate_on_real_records() -> None:
    result = evaluate(WORDS)
    assert result["every_reading_taught_once"]
    assert [pinyin for pinyin, _, _ in result["polyphones"]["了"]] == ["le5", "liao3"]
    assert [pinyin for pinyin, _, _ in result["polyphones"]["行"]] == ["xing2", "hang2"]
    shares = result["rows"]["HUIYI (word frequency)"]["lesson words"]
    assert shares == sorted(shares) and abs(shares[-1] - 1.0) < 1e-9  # float sums
