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


# --- tone numbers to tone marks and spoken tone changes ----------------------

from pipeline.pinyin import display_pinyin, number_to_tone_marks, spoken_tones  # noqa: E402


@pytest.mark.parametrize(
    ("numbered", "marked"),
    [
        ("men5", "men"),  # 们
        ("men2", "mén"),  # 门
        ("qing3", "qǐng"),  # 请
        ("qing1", "qīng"),  # 清, 青
        ("ta1", "tā"),  # 他, 她, 它
        ("xing2", "xíng"),  # 行
        ("hang2", "háng"),
        ("chang2", "cháng"),  # 长
        ("zhang3", "zhǎng"),
        ("nü3", "nǚ"),
        ("lü4", "lǜ"),
        ("guo3", "guǒ"),  # mark on the last vowel
        ("dui4", "duì"),
        ("liu2", "liú"),
        ("xue2", "xué"),  # e wins
        ("ou1", "ōu"),  # o of ou
        ("Zhong1", "Zhōng"),  # capitals kept
        ("r5", "r"),  # 儿化
        ("m2", "ḿ"),  # 呣, no vowel
        ("hng5", "hng"),
        ("T", "T"),  # T恤's letter
    ],
)
def test_number_to_tone_marks(numbered: str, marked: str) -> None:
    assert number_to_tone_marks(numbered) == marked


@pytest.mark.parametrize("marked", ["qǐng", "nǚ", "Zhōng", "men", "lǜ", "guǒ"])
def test_tone_marks_round_trip(marked: str) -> None:
    assert number_to_tone_marks(tone_marks_to_number(marked)) == marked


@pytest.mark.parametrize(
    ("word", "pinyin", "lexical", "shown"),
    [
        ("不是", "bu4 shi4", ["bu4", "shi4"], "bú shì"),
        ("不行", "bu4 xing2", ["bu4", "xing2"], "bù xíng"),  # only before a 4th tone
        ("是不是", "shi4 bu5 shi4", ["shi4", "bu4", "shi4"], "shì bu shì"),  # neutral 不 untouched
        ("不了", "bu4 le5", ["bu4", "le5"], "bù le"),  # 了 has no full tone here
        ("一个", "yi1 ge5", ["yi1", "ge4"], "yí ge"),  # 个's own tone decides
        ("一样", "yi1 yang4", ["yi1", "yang4"], "yí yàng"),
        ("一起", "yi1 qi3", ["yi1", "qi3"], "yì qǐ"),
        ("一百", "yi1 bai3", ["yi1", "bai3"], "yì bǎi"),
        ("统一", "tong3 yi1", ["tong3", "yi1"], "tǒng yī"),  # word-final
        ("第一", "di4 yi1", ["di4", "yi1"], "dì yī"),  # ordinal
        ("一一", "yi1 yi1", ["yi1", "yi1"], "yī yī"),  # counting
        ("一月", "yi1 yue4", ["yi1", "yue4"], "yī yuè"),  # date
        ("银行", "yin2 hang2", ["yin2", "hang2"], "yín háng"),
    ],
)
def test_display_pinyin_applies_spoken_tones_of_一_and_不(word: str, pinyin: str, lexical: list, shown: str) -> None:
    assert display_pinyin(word, pinyin, lexical) == shown


def test_spoken_tones_leave_mismatched_syllables_alone() -> None:
    assert spoken_tones("T恤", ["T", "xu4"], [None, "xu4"]) == ["T", "xu4"]
    assert spoken_tones("不是", ["bu4"], ["bu4"]) == ["bu4"]
