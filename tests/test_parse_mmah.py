"""Tests for pipeline/parse_mmah.py, using real Make Me a Hanzi lines ("matches" kept as in the file)."""

from __future__ import annotations

import pytest

from pipeline.parse_mmah import MmahEntry, entry_from_json, parse_line, parse_mmah

QING = '{"character":"清","definition":"clean, pure; clear, distinct; peaceful","pinyin":["qīng"],"decomposition":"⿰氵青","etymology":{"type":"pictophonetic","phonetic":"青","semantic":"氵","hint":"water"},"radical":"氵","matches":[[0],[0],[0],[1],[1],[1],[1],[1],[1],[1],[1]]}'
MEN_SIMPLIFIED = '{"character":"们","definition":"plural marker for pronouns and some nouns","pinyin":["men"],"decomposition":"⿰亻门","etymology":{"type":"pictophonetic","phonetic":"门","semantic":"亻","hint":"people"},"radical":"亻","matches":[[0],[0],[1],[1],[1]]}'
MEN_TRADITIONAL = '{"character":"們","definition":"plural marker for pronouns and some nouns","pinyin":["men"],"decomposition":"⿰亻門","etymology":{"type":"pictophonetic","phonetic":"門","semantic":"亻","hint":"people"},"radical":"亻","matches":[[0],[0],[1],[1],[1],[1],[1],[1],[1],[1]]}'
TA = '{"character":"他","definition":"other, another; he, she, it","pinyin":["tā"],"decomposition":"⿰亻也","etymology":{"type":"ideographic","hint":"An additional, \\"also\\" 也  person 亻"},"radical":"亻","matches":[[0],[0],[1],[1],[1]]}'
XING = '{"character":"行","definition":"to go, to walk, to move; professional","pinyin":["xíng"],"decomposition":"⿰彳亍","etymology":{"type":"ideographic","hint":"To take small steps 亍 with one\'s feet 彳"},"radical":"行","matches":[[0],[0],[0],[1],[1],[1]]}'
ZHANG = '{"character":"长","definition":"long, lasting; to excel in","pinyin":["zhǎng"],"decomposition":"⿻？一","etymology":{"type":"ideographic","hint":"Simplified form of 長; an old man with long hair and a cane"},"radical":"长","matches":[null,[1],null,null]}'
NU = '{"character":"女","definition":"woman, girl; female","pinyin":["nǚ"],"decomposition":"？","etymology":{"type":"pictographic","hint":"A woman turned to the side"},"radical":"女","matches":[null,null,null]}'
RADICAL_NO_DEFINITION = '{"character":"⺈","pinyin":[],"decomposition":"？","radical":"⺈","matches":[null,null]}'


# --- parse_line ---------------------------------------------------------


def test_parse_line_pictophonetic() -> None:
    assert parse_line(QING) == {
        "character": "清",
        "definition": "clean, pure; clear, distinct; peaceful",
        "pinyin": ["qing1"],
        "decomposition": "⿰氵青",
        "radical": "氵",
        "etymology_type": "pictophonetic",
        "phonetic": "青",
        "semantic": "氵",
        "hint": "water",
    }


def test_parse_line_neutral_tone() -> None:
    entry = parse_line(MEN_SIMPLIFIED)
    assert entry is not None
    assert entry["pinyin"] == ["men5"]
    assert entry["phonetic"] == "门"


def test_parse_line_traditional_is_its_own_entry() -> None:
    entry = parse_line(MEN_TRADITIONAL)
    assert entry is not None
    assert entry["character"] == "們"
    assert entry["phonetic"] == "門"
    assert entry["decomposition"] == "⿰亻門"


def test_parse_line_ideographic_has_no_phonetic_or_semantic() -> None:
    entry = parse_line(TA)
    assert entry is not None
    assert entry["etymology_type"] == "ideographic"
    assert entry["phonetic"] is None
    assert entry["semantic"] is None
    assert entry["hint"] == 'An additional, "also" 也  person 亻'


def test_parse_line_xing_has_only_one_reading_here() -> None:
    # CC-CEDICT has hang2/heng2/xing2; Make Me a Hanzi only lists xíng.
    entry = parse_line(XING)
    assert entry is not None
    assert entry["pinyin"] == ["xing2"]


def test_parse_line_zhang_keeps_unknown_component() -> None:
    # CC-CEDICT has chang2/zhang3; Make Me a Hanzi only lists zhǎng.
    entry = parse_line(ZHANG)
    assert entry is not None
    assert entry["pinyin"] == ["zhang3"]
    assert entry["decomposition"] == "⿻？一"


def test_parse_line_u_umlaut() -> None:
    entry = parse_line(NU)
    assert entry is not None
    assert entry["pinyin"] == ["nü3"]
    assert entry["etymology_type"] == "pictographic"


def test_parse_line_missing_optional_fields_become_none() -> None:
    assert parse_line(RADICAL_NO_DEFINITION) == {
        "character": "⺈",
        "definition": None,
        "pinyin": [],
        "decomposition": "？",
        "radical": "⺈",
        "etymology_type": None,
        "phonetic": None,
        "semantic": None,
        "hint": None,
    }


def test_parse_line_drops_matches() -> None:
    entry = parse_line(QING)
    assert entry is not None
    assert "matches" not in entry


@pytest.mark.parametrize("line", ["", "   ", "\r\n"])
def test_parse_line_skips_blank(line: str) -> None:
    assert parse_line(line) is None


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("{oops", "Not valid JSON"),
        ('["清"]', "Not a JSON object"),
        ('{"pinyin":["qīng"],"decomposition":"⿰氵青","radical":"氵"}', "'character'"),
        ('{"character":"清","pinyin":["qīng"],"radical":"氵"}', "'decomposition'"),
        ('{"character":"清","pinyin":["qīng"],"decomposition":"⿰氵青"}', "'radical'"),
    ],
)
def test_parse_line_rejects_bad_lines(line: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_line(line)


# --- entry_from_json ----------------------------------------------------


def test_entry_from_json_multiple_readings_in_order() -> None:
    data = {
        "character": "长",
        "pinyin": ["cháng", "zhǎng"],
        "decomposition": "⿻？一",
        "radical": "长",
    }
    assert entry_from_json(data)["pinyin"] == ["chang2", "zhang3"]


def test_entry_from_json_null_etymology() -> None:
    data = {"character": "女", "decomposition": "？", "radical": "女", "etymology": None}
    assert entry_from_json(data)["etymology_type"] is None


# --- parse_mmah ---------------------------------------------------------


def test_parse_mmah_keeps_file_order_and_skips_blanks() -> None:
    text = "\n".join([MEN_SIMPLIFIED, "", MEN_TRADITIONAL, QING]) + "\n"
    entries = parse_mmah(text)
    assert [entry["character"] for entry in entries] == ["们", "們", "清"]


def test_parse_mmah_handles_crlf() -> None:
    entries = parse_mmah(TA + "\r\n" + XING + "\r\n")
    assert [entry["pinyin"] for entry in entries] == [["ta1"], ["xing2"]]


def test_parse_mmah_reports_line_number() -> None:
    with pytest.raises(ValueError, match=r"^line 2:"):
        parse_mmah(QING + "\n{oops\n")


def test_parse_mmah_phonetic_family_of_qing() -> None:
    # The data the phonetic-families step will use: 清 points to 青 as its sound part.
    entries: list[MmahEntry] = parse_mmah(QING + "\n" + MEN_SIMPLIFIED + "\n")
    assert {entry["character"]: entry["phonetic"] for entry in entries} == {
        "清": "青",
        "们": "门",
    }
