"""Tests for pipeline/pinyin.py."""

from __future__ import annotations

import unicodedata

import pytest

from pipeline.pinyin import tone_marks_to_number


@pytest.mark.parametrize(
    ("marked", "expected"),
    [
        # the ten test characters
        ("men", "men5"),  # 们
        ("mén", "men2"),  # 门
        ("qǐng", "qing3"),  # 请
        ("qīng", "qing1"),  # 清, 青
        ("tā", "ta1"),  # 他, 她, 它
        # 行 and 长: every reading
        ("xíng", "xing2"),
        ("háng", "hang2"),
        ("héng", "heng2"),
        ("cháng", "chang2"),
        ("zhǎng", "zhang3"),
        # ü keeps its dots
        ("nǚ", "nü3"),  # 女
        ("lǜ", "lü4"),  # 绿
        ("lǘ", "lü2"),  # 驴
        ("lǖ", "lü1"),
        ("lü", "lü5"),
        # tone mark on each vowel, and on the second of two vowels
        ("ài", "ai4"),
        ("ōu", "ou1"),
        ("xué", "xue2"),
        ("guǒ", "guo3"),
        ("duì", "dui4"),
        ("ér", "er2"),
        # capitals (surnames, place names)
        ("Lǚ", "Lü3"),
        ("Ōu", "Ou1"),
    ],
)
def test_tone_marks_to_number(marked: str, expected: str) -> None:
    assert tone_marks_to_number(marked) == expected


def test_accepts_decomposed_input() -> None:
    # "qīng" typed as q + i + combining macron + ng
    decomposed = unicodedata.normalize("NFD", "qīng")
    assert len(decomposed) == 5
    assert tone_marks_to_number(decomposed) == "qing1"


def test_output_u_umlaut_is_single_code_point() -> None:
    result = tone_marks_to_number("nǚ")
    assert result == "nü3"
    assert len(result) == 3


def test_rejects_empty() -> None:
    with pytest.raises(ValueError, match="Empty"):
        tone_marks_to_number("")


def test_rejects_two_tone_marks() -> None:
    with pytest.raises(ValueError, match="More than one"):
        tone_marks_to_number("qīńg")
