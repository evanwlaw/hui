"""Tests for pipeline/parse_cedict.py, using real CC-CEDICT lines (some definitions shortened)."""

from __future__ import annotations

import pytest

from pipeline.parse_cedict import (
    CedictEntry,
    normalize_pinyin,
    parse_cedict,
    parse_line,
    split_definitions,
)

SAMPLE = """\
# CC-CEDICT
#! date=2026-12-14T02:06:03Z
們 们 [men5] /plural marker for pronouns, and nouns referring to individuals/
門 门 [Men2] /surname Men/
門 门 [men2] /gate; door; doorway; gateway; opening (CL:扇[shan4])/
請 请 [qing3] /to ask/to invite/please (do sth)/to treat (to a meal etc)/to request/
清 清 [qing1] /(of water etc) clear; clean/quiet; still/pure; uncorrupted/
青 青 [qing1] /green/blue/black/youth/young (of people)/
他 他 [ta1] /he; him; his/other; another/
她 她 [ta1] /she/
它 它 [ta1] /it/
行 行 [hang2] /(bound form) row; line/classifier for rows or lines/
行 行 [heng2] /used in 道行[dao4 heng2]/
行 行 [xing2] /(bound form) to walk; to go; to travel/capable; competent/
長 长 [chang2] /long/(bound form) length/
長 长 [zhang3] /chief/head/elder/to grow/
女 女 [nu:3] /female/woman/daughter/
綠 绿 [lu4] /used in names/
綠 绿 [lu:4] /green/
呂 吕 [Lu:3] /surname Lü/
銀行 银行 [yin2 hang2] /bank/CL:家[jia1],個|个[ge4]/
北京 北京 [Bei3 jing1] /Beijing municipality, capital of the People's Republic of China/
"""


def readings(entries: list[CedictEntry], simplified: str) -> list[str]:
    """All pinyin readings recorded for one simplified headword, in order."""
    return [entry["pinyin"] for entry in entries if entry["simplified"] == simplified]


def definitions_for(
    entries: list[CedictEntry], simplified: str, pinyin: str
) -> list[str]:
    """Definitions of the one entry with this simplified form and pinyin."""
    [match] = [
        entry
        for entry in entries
        if entry["simplified"] == simplified and entry["pinyin"] == pinyin
    ]
    return match["definitions"]


# --- normalize_pinyin ---------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("nu:3", "nü3"),
        ("lu:4 mao4 zi5", "lü4 mao4 zi5"),
        ("Lu:3", "Lü3"),
        ("U:3", "Ü3"),
        ("qing3", "qing3"),
        ("men5", "men5"),
    ],
)
def test_normalize_pinyin(raw: str, expected: str) -> None:
    assert normalize_pinyin(raw) == expected


def test_normalize_pinyin_output_is_single_code_point() -> None:
    result = normalize_pinyin("nu:3")
    assert result == "nü3"
    assert len(result) == 3  # n, ü, 3: not n, u, combining mark, 3


# --- split_definitions --------------------------------------------------


def test_split_definitions_ordinary() -> None:
    assert split_definitions("to ask/to invite") == ["to ask", "to invite"]


def test_split_definitions_keeps_known_slash_phrase() -> None:
    raw = "mu, Chinese unit of area equal to 1/15 hectare (about 667 square meters)"
    assert split_definitions(raw) == [raw]


def test_split_definitions_digit_slash_digit_still_splits() -> None:
    assert split_definitions("the year 2000/2000 years") == [
        "the year 2000",
        "2000 years",
    ]


# --- parse_line ---------------------------------------------------------


def test_parse_line_simplified_differs_from_traditional() -> None:
    assert parse_line("請 请 [qing3] /to ask/to invite/") == {
        "traditional": "請",
        "simplified": "请",
        "pinyin": "qing3",
        "definitions": ["to ask", "to invite"],
    }


def test_parse_line_same_form() -> None:
    entry = parse_line("青 青 [qing1] /green/blue/")
    assert entry is not None
    assert entry["traditional"] == entry["simplified"] == "青"


def test_parse_line_keeps_neutral_tone() -> None:
    entry = parse_line("們 们 [men5] /plural marker/")
    assert entry is not None
    assert entry["pinyin"] == "men5"


def test_parse_line_multi_character_word() -> None:
    entry = parse_line("銀行 银行 [yin2 hang2] /bank/CL:家[jia1],個|个[ge4]/")
    assert entry == {
        "traditional": "銀行",
        "simplified": "银行",
        "pinyin": "yin2 hang2",
        "definitions": ["bank", "CL:家[jia1],個|个[ge4]"],
    }


def test_parse_line_keeps_proper_noun_capitals() -> None:
    entry = parse_line("北京 北京 [Bei3 jing1] /Beijing/")
    assert entry is not None
    assert entry["pinyin"] == "Bei3 jing1"


def test_parse_line_converts_u_colon() -> None:
    entry = parse_line("女 女 [nu:3] /female/woman/daughter/")
    assert entry is not None
    assert entry["pinyin"] == "nü3"


def test_parse_line_leaves_u_colon_in_definitions() -> None:
    entry = parse_line("綠 绿 [lu:4] /green/see 綠帽子|绿帽子[lu:4 mao4 zi5]/")
    assert entry is not None
    assert entry["pinyin"] == "lü4"
    assert entry["definitions"] == ["green", "see 綠帽子|绿帽子[lu:4 mao4 zi5]"]


def test_parse_line_mu_keeps_fraction() -> None:
    entry = parse_line(
        "畝 亩 [mu3] /mu, Chinese unit of area equal to 1/15 hectare "
        "(about 667 square meters)/"
    )
    assert entry is not None
    assert entry["definitions"] == [
        "mu, Chinese unit of area equal to 1/15 hectare (about 667 square meters)"
    ]


def test_parse_line_year_2000_splits() -> None:
    entry = parse_line("兩千年 两千年 [liang3 qian1 nian2] /the year 2000/2000 years/")
    assert entry is not None
    assert entry["definitions"] == ["the year 2000", "2000 years"]


def test_parse_line_strips_crlf() -> None:
    assert parse_line("它 它 [ta1] /it/\r\n") == {
        "traditional": "它",
        "simplified": "它",
        "pinyin": "ta1",
        "definitions": ["it"],
    }


@pytest.mark.parametrize("line", ["", "   ", "# comment", "#! date=2026-12-14"])
def test_parse_line_skips_comments_and_blanks(line: str) -> None:
    assert parse_line(line) is None


@pytest.mark.parametrize(
    "line",
    [
        "行 行 xing2 /to walk/",  # no brackets
        "行 行 [xing2] to walk",  # no slashes
        "行 [xing2] /to walk/",  # missing simplified
        "行 行 [xing2] //",  # empty definition
        "行 行 [xing2] /to walk//to go/",  # empty definition in the middle
    ],
)
def test_parse_line_rejects_malformed(line: str) -> None:
    with pytest.raises(ValueError, match="Malformed"):
        parse_line(line)


# --- parse_cedict -------------------------------------------------------


def test_parse_cedict_skips_header_and_keeps_every_line() -> None:
    entries = parse_cedict(SAMPLE)
    assert len(entries) == 20
    assert entries[0]["simplified"] == "们"


def test_parse_cedict_ten_test_characters_both_forms() -> None:
    entries = parse_cedict(SAMPLE)
    triples = {
        (entry["traditional"], entry["simplified"], entry["pinyin"])
        for entry in entries
    }
    expected = {
        ("們", "们", "men5"),
        ("門", "门", "men2"),
        ("請", "请", "qing3"),
        ("清", "清", "qing1"),
        ("青", "青", "qing1"),
        ("他", "他", "ta1"),
        ("她", "她", "ta1"),
        ("它", "它", "ta1"),
        ("行", "行", "xing2"),
        ("行", "行", "hang2"),
        ("長", "长", "chang2"),
        ("長", "长", "zhang3"),
    }
    assert expected <= triples


def test_parse_cedict_xing_has_three_readings() -> None:
    assert readings(parse_cedict(SAMPLE), "行") == ["hang2", "heng2", "xing2"]


def test_parse_cedict_xing_definitions_stay_with_reading() -> None:
    entries = parse_cedict(SAMPLE)
    assert any("to walk" in d for d in definitions_for(entries, "行", "xing2"))
    assert any("row" in d for d in definitions_for(entries, "行", "hang2"))
    assert not any("to walk" in d for d in definitions_for(entries, "行", "hang2"))


def test_parse_cedict_chang_has_two_readings() -> None:
    assert readings(parse_cedict(SAMPLE), "长") == ["chang2", "zhang3"]


def test_parse_cedict_chang_definitions_stay_with_reading() -> None:
    entries = parse_cedict(SAMPLE)
    assert "long" in definitions_for(entries, "长", "chang2")
    assert "chief" in definitions_for(entries, "长", "zhang3")
    assert "chief" not in definitions_for(entries, "长", "chang2")


def test_parse_cedict_lu_green_and_name_reading() -> None:
    assert readings(parse_cedict(SAMPLE), "绿") == ["lu4", "lü4"]


def test_parse_cedict_same_pinyin_different_characters() -> None:
    entries = parse_cedict(SAMPLE)
    assert (
        readings(entries, "他")
        == readings(entries, "她")
        == readings(entries, "它")
        == ["ta1"]
    )


def test_parse_cedict_handles_crlf_line_endings() -> None:
    entries = parse_cedict("它 它 [ta1] /it/\r\n她 她 [ta1] /she/\r\n")
    assert [entry["definitions"] for entry in entries] == [["it"], ["she"]]


def test_parse_cedict_reports_line_number() -> None:
    with pytest.raises(ValueError, match=r"^line 3:"):
        parse_cedict("# header\n們 们 [men5] /ok/\nbroken line\n")
