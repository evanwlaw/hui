"""Tests for pipeline/parse_unihan.py, using real lines from Unihan 18.0.0."""

from __future__ import annotations

import pytest

from pipeline.parse_unihan import (
    code_point_to_character,
    parse_located_readings,
    parse_reading_counts,
    parse_unihan,
)

# Real lines from Unihan_Readings.txt (Unicode 18.0.0), plus one field
# (kCantonese) the parser must ignore.
SAMPLE = """\
# Unihan_Readings.txt
# Unicode Version 18.0.0

U+4E2A\tkHanyuPinlu\tgè(11693) ge(1891) gě(18)
U+4E2A\tkHanyuPinyin\t10103.010:gè,gàn
U+4E2A\tkMandarin\tgè
U+4E2A\tkXHC1983\t0373.090:gě 0373.120:gè
U+4EEC\tkCantonese\tmun4
U+4EEC\tkHanyuPinlu\tmen(14950)
U+4EEC\tkMandarin\tmen
U+4EEC\tkXHC1983\t0777.030:men
U+5206\tkXHC1983\t0318.040:fēn 0324.040,0324.071:fèn
U+74F2\tkMandarin\ttúnwǎ
U+884C\tkHanyuPinlu\txíng(2943) háng(218)
U+884C\tkHanyuPinyin\t20811.060:háng,xìng,xíng,hàng,héng
U+884C\tkMandarin\txíng
U+884C\tkXHC1983\t0442.080:háng 0443.050:hàng 0460.010:héng 1290.030:xíng
U+94A5\tkHanyuPinlu\tyào(13)
U+94A5\tkMandarin\tyào
U+94A5\tkXHC1983\t1344.020:yào 1430.040:yuè
U+957F\tkHanyuPinlu\tzhǎng(1879) cháng(1179)
U+957F\tkMandarin\tzhǎng
U+957F\tkXHC1983\t0121.040:cháng 1456.020:zhǎng
"""


@pytest.fixture
def entries() -> dict:
    return parse_unihan(SAMPLE)


# --- small helpers ------------------------------------------------------


@pytest.mark.parametrize(
    ("code_point", "character"),
    [("U+884C", "行"), ("U+957F", "长"), ("U+4EEC", "们"), ("U+20000", "𠀀")],
)
def test_code_point_to_character(code_point: str, character: str) -> None:
    assert code_point_to_character(code_point) == character


@pytest.mark.parametrize("bad", ["884C", "U+88", "U+884g", "u+884C", ""])
def test_code_point_to_character_rejects_bad(bad: str) -> None:
    with pytest.raises(ValueError):
        code_point_to_character(bad)


def test_parse_reading_counts_neutral_tone_is_5() -> None:
    assert parse_reading_counts("gè(11693) ge(1891) gě(18)") == {
        "ge4": 11693,
        "ge5": 1891,
        "ge3": 18,
    }


def test_parse_reading_counts_rejects_missing_count() -> None:
    with pytest.raises(ValueError, match="malformed"):
        parse_reading_counts("xíng háng(218)")


def test_parse_located_readings_xing_all_five() -> None:
    assert parse_located_readings("20811.060:háng,xìng,xíng,hàng,héng") == [
        "hang2", "xing4", "xing2", "hang4", "heng2",
    ]


def test_parse_located_readings_comma_separated_locations() -> None:
    assert parse_located_readings("0318.040:fēn 0324.040,0324.071:fèn") == ["fen1", "fen4"]


def test_parse_located_readings_drops_repeats() -> None:
    assert parse_located_readings("1.1:xíng 2.2:xíng") == ["xing2"]


def test_parse_located_readings_rejects_missing_location() -> None:
    with pytest.raises(ValueError, match="location"):
        parse_located_readings("xíng")


# --- parse_unihan -------------------------------------------------------


def test_xing_has_every_reading_and_counts(entries: dict) -> None:
    xing = entries["行"]
    assert xing["mandarin"] == ["xing2"]
    assert xing["reading_counts"] == {"xing2": 2943, "hang2": 218}
    assert xing["xiandai_readings"] == ["hang2", "hang4", "heng2", "xing2"]


def test_chang_both_readings_with_counts(entries: dict) -> None:
    chang = entries["长"]
    assert chang["reading_counts"] == {"zhang3": 1879, "chang2": 1179}
    assert chang["xiandai_readings"] == ["chang2", "zhang3"]
    assert chang["hanyu_da_zidian_readings"] == []  # no such line in the sample


def test_ge_counts_settle_neutral_tone(entries: dict) -> None:
    counts = entries["个"]["reading_counts"]
    assert max(counts, key=counts.get) == "ge4"


def test_yao_reading_missing_from_cedict_is_here(entries: dict) -> None:
    assert entries["钥"]["xiandai_readings"] == ["yao4", "yue4"]


def test_men_neutral_tone_and_other_fields_ignored(entries: dict) -> None:
    assert entries["们"] == {
        "character": "们",
        "mandarin": ["men5"],
        "reading_counts": {"men5": 14950},
        "xiandai_readings": ["men5"],
        "hanyu_da_zidian_readings": [],
    }


def test_known_two_syllable_reading_is_skipped(entries: dict) -> None:
    assert entries["瓲"]["mandarin"] == []


def test_unknown_two_syllable_reading_still_raises() -> None:
    with pytest.raises(ValueError, match="line 1"):
        parse_unihan("U+884C\tkMandarin\txíngháng\n")


def test_error_names_line_number() -> None:
    broken = SAMPLE.replace("U+957F\tkMandarin\tzhǎng", "U+957F\tkMandarin")
    with pytest.raises(ValueError, match="line 22: expected 3"):
        parse_unihan(broken)


def test_character_with_only_other_fields_is_left_out() -> None:
    assert parse_unihan("U+4EEC\tkCantonese\tmun4\n") == {}
