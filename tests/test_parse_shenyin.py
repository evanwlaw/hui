"""Tests for pipeline/parse_shenyin.py, using real lines of the 1985 审音表 (Wikisource revision 2550568)."""

from __future__ import annotations

import pytest

from pipeline.parse_shenyin import (
    clean_line,
    example_words,
    parse_entry_line,
    parse_shenyin,
    to_tone_number,
)

# Real lines, in file order, header shortened.
SAMPLE = """\
{{Header
| title = 普通话异读词审音表
| year = 1985 | month = 12
}}

==C==
场（一）chǎng<br />
　～合　～所　冷～　捧～<br />
　（二）cháng<br />
　外～　-{zh-hans:圩;zh-hant:墟}-～　～院　一～雨<br />
　（三）chang<br />
　排～<br />

==H==
和（一）hè<br />
　唱～　附～　曲高～寡<br />
　（二）huo<br />
　搀～　搅～　暖～　热～　软～<br />

==J==
结（除“～了个果子”、“开花～果”、“～巴”、“～实”念jiē之外，其他都念jié）<br />

==L==
络 luò～腮胡子<br />

==M==
脉（除“～～”念mòmò外，一律念mài）<br />

==N==
尿（一）niào<br />
　糖～症<br />
　（二）suī（只用于口语名词）<br />
尿（niào）　～<br />
　～脬<br />

==Q==
期 qī（统读）<br />
曲（-{麯}-<!--原文用繁體-->）qū<br />
　大～　红～　神～<br />

==S==
谁 shéi，又音shuí<br />

==X==
行 xíng<br />
　操～　德～　发～　品～<br />
血（一）xuè（文）用于复音词及成语，如“贫～”、“心～”、“呕心沥～”、“～泪史”、“狗～喷头”等。<br />
　（二）xiě（语）口语多单用，如“流了点儿～”及几个口语常用词，如：“鸡～”、“～晕”、“～块子”等。<br />

==Z==
-{着}-（一）zháo<br />
　～慌　～急　～家　～凉　～忙　～迷　～水　～雨<br />
　（二）zhuó<br />
　～落　～手　～眼　～意　～重　不～边际<br />
　（三）zhāo<br />
　失～<br />

{{PD-CN}}
[[Category:中华人民共和国政府文件]]
"""

ENTRIES = parse_shenyin(SAMPLE)


def readings(character: str) -> list[tuple[str, list[str]]]:
    """A character in, its (reading, example words) pairs out."""
    return [(r["reading"], r["words"]) for r in ENTRIES[character]["readings"]]


# --- small helpers ------------------------------------------------------


def test_clean_line_conversion_markup_and_comments() -> None:
    assert clean_line("　外～　-{zh-hans:圩;zh-hant:墟}-～<br />") == "　外～　圩～"
    assert clean_line("-{着}-（一）zháo<br />") == "着（一）zháo"
    assert clean_line("曲（-{麯}-<!--原文用繁體-->）qū<br />") == "曲（麯）qū"


@pytest.mark.parametrize(
    ("pinyin", "expected"),
    [("chǎng", "chang3"), ("chang", "chang5"), ("xíng", "xing2"), ("mòmò", "mo4"), ("lǜ", "lü4")],
)
def test_to_tone_number(pinyin: str, expected: str) -> None:
    assert to_tone_number(pinyin) == expected


def test_to_tone_number_rejects_other_multi_syllable_readings() -> None:
    with pytest.raises(ValueError):
        to_tone_number("túnwǎ")


def test_example_words() -> None:
    assert example_words("　外～　圩～　～院　一～雨", "场") == ["外场", "圩场", "场院", "一场雨"]
    # Quoted words count; text outside quotes without the character doesn't.
    assert example_words("口语多单用，如“流了点儿～”及", "血") == ["流了点儿血"]
    # Notes in brackets are dropped.
    assert example_words("　一～（曝）十寒", "暴") == ["一暴十寒"]


def test_parse_entry_line_uniform() -> None:
    assert parse_entry_line("期 qī（统读）") == {
        "character": "期",
        "kind": "uniform",
        "default_reading": "qi1",
        "readings": [{"reading": "qi1", "register": "", "words": []}],
    }


# --- whole table --------------------------------------------------------


def test_numbered_readings_with_examples_on_following_lines() -> None:
    assert readings("场") == [
        ("chang3", ["场合", "场所", "冷场", "捧场"]),
        ("chang2", ["外场", "圩场", "场院", "一场雨"]),
        ("chang5", ["排场"]),
    ]
    assert ENTRIES["场"]["kind"] == "listed"
    assert ENTRIES["场"]["default_reading"] is None


def test_he_neutral_tone_huo() -> None:
    assert readings("和") == [
        ("he4", ["唱和", "附和", "曲高和寡"]),
        ("huo5", ["搀和", "搅和", "暖和", "热和", "软和"]),
    ]


def test_xing_has_one_disputed_reading_not_uniform() -> None:
    # 行 has other readings (银行 hang2); the table only rules on 操行, 德行, ...
    assert readings("行") == [("xing2", ["操行", "德行", "发行", "品行"])]
    assert ENTRIES["行"]["kind"] == "listed"


def test_rule_entry_jie() -> None:
    assert (ENTRIES["结"]["kind"], ENTRIES["结"]["default_reading"]) == ("rule", "jie2")
    assert readings("结") == [("jie1", ["结了个果子", "开花结果", "结巴", "结实"]), ("jie2", [])]


def test_rule_entry_with_doubled_reading_mai() -> None:
    assert (ENTRIES["脉"]["kind"], ENTRIES["脉"]["default_reading"]) == ("rule", "mai4")
    assert readings("脉") == [("mo4", ["脉脉"]), ("mai4", [])]


def test_literary_and_colloquial_xue_xie() -> None:
    assert [r["register"] for r in ENTRIES["血"]["readings"]] == ["文", "语"]
    assert readings("血") == [
        ("xue4", ["贫血", "心血", "呕心沥血", "血泪史", "狗血喷头"]),
        ("xie3", ["流了点儿血", "鸡血", "血晕", "血块子"]),
    ]


def test_example_on_the_entry_line_luo() -> None:
    assert readings("络") == [("luo4", ["络腮胡子"])]


def test_also_read_shei_shui() -> None:
    assert readings("谁") == [("shei2", []), ("shui2", [])]


def test_conversion_markup_in_headword_zhe() -> None:
    assert [reading for reading, _ in readings("着")] == ["zhao2", "zhuo2", "zhao1"]


def test_note_before_reading_qu() -> None:
    assert readings("曲") == [("qu1", ["大曲", "红曲", "神曲"])]


def test_niao_suspicious_line_is_skipped() -> None:
    # 尿（niào）～ is the word 尿尿 (niào suī), not a second 尿 entry.
    assert readings("尿") == [("niao4", ["糖尿症"]), ("sui1", ["尿脬"])]


def test_every_character_once() -> None:
    assert sorted(ENTRIES) == sorted("场和结络脉尿期曲谁行血着")


def test_character_listed_twice_raises() -> None:
    with pytest.raises(ValueError, match="listed twice"):
        parse_shenyin("期 qī（统读）<br />\n期 qī（统读）<br />\n")


def test_example_line_before_any_entry_raises() -> None:
    with pytest.raises(ValueError, match="before the first entry"):
        parse_shenyin("　～合　～所<br />\n期 qī（统读）<br />\n")


def test_numbered_line_without_pinyin_raises() -> None:
    with pytest.raises(ValueError, match="without pinyin"):
        parse_shenyin("场（一）chǎng<br />\n　（二）<br />\n")
