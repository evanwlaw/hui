"""Tests for pipeline/parse_hsk.py, using real lines from elkmovie/hsk30."""

from __future__ import annotations

import pytest

from pipeline.parse_hsk import (
    HskWord,
    expand_forms,
    parse_hsk_characters,
    parse_hsk_words,
    parse_word_entry,
    split_end_note,
    split_sense,
)

HEADER = """\
# HSK 3.0 word list
# OCR'ed but not extensively proofread (yet)
# Copyright (c) 2021 Pleco Inc.
# Distributed under MIT license, see https://github.com/elkmovie/hsk30/ for details

"""

WORDS_SAMPLE = HEADER + """\
一级词汇表
55 长
238 门
241 们（朋友们）
296 请
354 他
356 她
416 行
550 不行

二级词汇表
515 它
673 银行
715 长

三级词汇表
600 青

四级词汇表
283 行

五级词汇表
662 清

六级词汇表
1 爸爸｜爸

七一九级词汇表
1043 长（秘书长）
"""

CHARACTERS_SAMPLE = """\
# HSK 3.0 character list

一级汉字表
148\t门
149\t们
180\t请
216\t他
217\t她
253\t行
二级汉字表
22\t长
167\t青
169\t清
203\t它
七一九级汉字表
1\t鬣
初等手写字表
149\t门
150\t们
中等手写字表
232\t青
高等手写字表
23\t长
1\t门
"""


def levels(words: list[HskWord], simplified: str) -> list[int]:
    """Every HSK level a word appears at, in file order."""
    return [word["hsk_level"] for word in words if word["simplified"] == simplified]


# --- split_end_note -----------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ("门", ("门", [], None)),
        ("白（形）", ("白", ["形"], None)),
        ("分（名、量）", ("分", ["名", "量"], None)),
        ("们（朋友们）", ("们", [], "朋友们")),
        ("长（秘书长）", ("长", [], "秘书长")),
        ("第（第二）", ("第", [], "第二")),
        ("面¹（名、量）", ("面¹", ["名", "量"], None)),
    ],
)
def test_split_end_note(entry: str, expected: tuple[str, list[str], str | None]) -> None:
    assert split_end_note(entry) == expected


def test_split_end_note_ignores_middle_bracket() -> None:
    assert split_end_note("有（一）些") == ("有（一）些", [], None)


# --- split_sense --------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "expected"),
    [("面¹", ("面", 1)), ("面²", ("面", 2)), ("称¹", ("称", 1)), ("门", ("门", None))],
)
def test_split_sense(word: str, expected: tuple[str, int | None]) -> None:
    assert split_sense(word) == expected


# --- expand_forms -------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("门", ["门"]),
        ("爸爸｜爸", ["爸爸", "爸"]),
        ("零｜〇", ["零", "〇"]),
        ("有（一）些", ["有些", "有一些"]),
        ("差（一）点儿", ["差点儿", "差一点儿"]),
        ("好（不）容易", ["好容易", "好不容易"]),
    ],
)
def test_expand_forms(word: str, expected: list[str]) -> None:
    assert expand_forms(word) == expected


# --- parse_word_entry ---------------------------------------------------


def test_parse_word_entry_plain() -> None:
    assert parse_word_entry("请", 1) == [
        {
            "simplified": "请",
            "hsk_level": 1,
            "parts_of_speech": [],
            "example": None,
            "sense": None,
            "is_pattern": False,
            "original": "请",
        }
    ]


def test_parse_word_entry_example_keeps_original() -> None:
    [word] = parse_word_entry("长（秘书长）", 7)
    assert word["simplified"] == "长"
    assert word["example"] == "秘书长"
    assert word["original"] == "长（秘书长）"


def test_parse_word_entry_sense_and_parts_of_speech() -> None:
    [word] = parse_word_entry("面¹（名、量）", 2)
    assert (word["simplified"], word["sense"], word["parts_of_speech"]) == (
        "面",
        1,
        ["名", "量"],
    )


def test_parse_word_entry_alternatives_share_level_and_original() -> None:
    words = parse_word_entry("爸爸｜爸", 1)
    assert [word["simplified"] for word in words] == ["爸爸", "爸"]
    assert {word["original"] for word in words} == {"爸爸｜爸"}
    assert {word["hsk_level"] for word in words} == {1}


def test_parse_word_entry_pattern() -> None:
    [word] = parse_word_entry("…分之…", 4)
    assert word["is_pattern"] is True
    assert word["simplified"] == "…分之…"


# --- parse_hsk_words ----------------------------------------------------


def test_parse_hsk_words_all_ten_test_characters() -> None:
    words = parse_hsk_words(WORDS_SAMPLE)
    assert {word["simplified"] for word in words} >= set("们门请清青他她它行长")


def test_parse_hsk_words_levels() -> None:
    words = parse_hsk_words(WORDS_SAMPLE)
    assert levels(words, "门") == [1]
    assert levels(words, "它") == [2]
    assert levels(words, "清") == [5]


def test_parse_hsk_words_xing_at_two_levels() -> None:
    assert levels(parse_hsk_words(WORDS_SAMPLE), "行") == [1, 4]


def test_parse_hsk_words_chang_at_three_levels() -> None:
    # Level 1, level 2, and levels 7-9 (stored as 7) as in 秘书长.
    assert levels(parse_hsk_words(WORDS_SAMPLE), "长") == [1, 2, 7]


def test_parse_hsk_words_multi_character_words() -> None:
    words = parse_hsk_words(WORDS_SAMPLE)
    assert levels(words, "银行") == [2]
    assert levels(words, "不行") == [1]


def test_parse_hsk_words_ignores_header_and_blank_lines() -> None:
    assert len(parse_hsk_words(WORDS_SAMPLE)) == 17  # 16 entries, 爸爸｜爸 gives 2


def test_parse_hsk_words_handles_crlf() -> None:
    words = parse_hsk_words("一级词汇表\r\n238 门\r\n296 请\r\n")
    assert [word["simplified"] for word in words] == ["门", "请"]


def test_parse_hsk_words_rejects_word_before_heading() -> None:
    with pytest.raises(ValueError, match=r"^line 1: word before"):
        parse_hsk_words("238 门\n")


@pytest.mark.parametrize("bad", ["门 238", "八级词汇表", "238\t门", "238 门 请"])
def test_parse_hsk_words_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError, match=r"^line 2: malformed"):
        parse_hsk_words(f"一级词汇表\n{bad}\n")


# --- parse_hsk_characters -----------------------------------------------


def test_parse_hsk_characters_levels_and_handwriting() -> None:
    characters = {c["character"]: c for c in parse_hsk_characters(CHARACTERS_SAMPLE)}
    assert characters["门"] == {"character": "门", "hsk_level": 1, "handwriting": "elementary"}
    assert characters["青"] == {"character": "青", "hsk_level": 2, "handwriting": "intermediate"}
    assert characters["长"] == {"character": "长", "hsk_level": 2, "handwriting": "advanced"}
    assert characters["请"]["handwriting"] is None
    assert characters["鬣"]["hsk_level"] == 7


def test_parse_hsk_characters_all_ten_test_characters() -> None:
    characters = {c["character"] for c in parse_hsk_characters(CHARACTERS_SAMPLE)}
    assert characters >= set("们门请清青他她它行长")


def test_parse_hsk_characters_earliest_handwriting_stage_wins() -> None:
    # 门 is in the elementary list, and again (in this sample) in the advanced one.
    characters = {c["character"]: c for c in parse_hsk_characters(CHARACTERS_SAMPLE)}
    assert characters["门"]["handwriting"] == "elementary"


def test_parse_hsk_characters_one_record_each_in_level_order() -> None:
    characters = parse_hsk_characters(CHARACTERS_SAMPLE)
    assert [c["character"] for c in characters] == list("门们请他她行长青清它鬣")


def test_parse_hsk_characters_rejects_duplicate_level() -> None:
    with pytest.raises(ValueError, match="listed twice"):
        parse_hsk_characters("一级汉字表\n1\t门\n二级汉字表\n2\t门\n")


def test_parse_hsk_characters_rejects_handwriting_without_level() -> None:
    with pytest.raises(ValueError, match="has no HSK level"):
        parse_hsk_characters("一级汉字表\n1\t门\n初等手写字表\n1\t青\n")


@pytest.mark.parametrize("bad", ["1 门", "1\t门们", "门"])
def test_parse_hsk_characters_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError, match=r"^line 2: malformed"):
        parse_hsk_characters(f"一级汉字表\n{bad}\n")
