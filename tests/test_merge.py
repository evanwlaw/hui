"""Tests for pipeline/merge.py, using real lines from each source."""

from __future__ import annotations

import pytest

from pipeline.merge import (
    WordRecord,
    build_word,
    build_words,
    group_cedict,
    hsk_word_levels,
    is_surname,
    traditional_frequencies,
    unique_in_order,
    word_readings,
)
from pipeline.parse_cedict import parse_cedict
from pipeline.parse_hsk import parse_hsk_words
from pipeline.parse_shiberu import ShiberuWord

# Real CC-CEDICT lines (2026-12-15 release; long definitions shortened).
CEDICT = parse_cedict("""\
們 们 [men5] /plural marker for pronouns, and nouns referring to individuals/
門 门 [Men2] /surname Men/
門 门 [men2] /gate; door; doorway; gateway; opening (CL:扇[shan4])/
請 请 [qing3] /to ask/to invite/please (do sth)/
清 清 [Qing1] /Qing (Wade-Giles: Ch'ing) dynasty of China (1644–1911)/surname Qing/
清 清 [qing1] /(of water etc) clear; clean/quiet; still/
青 青 [qing1] /green/blue/
他 他 [ta1] /he; him; his/
她 她 [ta1] /she/
它 它 [ta1] /it/
行 行 [hang2] /(bound form) row; line/(bound form) line of business; trade; profession/
行 行 [heng2] /used in 道行[dao4 heng2]/
行 行 [xing2] /(bound form) to walk; to go; to travel/capable; competent/
長 长 [chang2] /long/(bound form) length/
長 长 [zhang3] /chief/head/
發 发 [fa1] /to send out/
髮 发 [fa4] /hair/
銀行 银行 [yin2 hang2] /bank/CL:家[jia1],個|个[ge4]/
不行 不行 [bu4 xing2] /won't do; be out of the question/
一 一 [yi1] /one; single; a (article)/
T恤 T恤 [T xu4] /(loanword) T-shirt/
""")

# Real rows (ranks and frequencies) from the Shiberu simplified list.
SIMPLIFIED: list[ShiberuWord] = [
    {"word": "他", "rank": 13, "per_million": 5003.006},
    {"word": "们", "rank": 172, "per_million": 606.502},
    {"word": "很多", "rank": 191, "per_million": 555.402},
    {"word": "行", "rank": 319, "per_million": 312.022},
    {"word": "长", "rank": 342, "per_million": 291.353},
    {"word": "不行", "rank": 362, "per_million": 277.234},
    {"word": "银行", "rank": 769, "per_million": 143.681},
    {"word": "门", "rank": 834, "per_million": 133.293},
    {"word": "清", "rank": 2065, "per_million": 52.936},
    {"word": "T恤", "rank": 8163, "per_million": 9.859},
]

# Real rows from the Shiberu traditional (Taiwan) list.
TRADITIONAL: list[ShiberuWord] = [
    {"word": "長", "rank": 286, "per_million": 362.667},
    {"word": "行", "rank": 647, "per_million": 168.014},
    {"word": "銀行", "rank": 854, "per_million": 130.809},
    {"word": "門", "rank": 962, "per_million": 116.782},
]

HSK_WORDS = parse_hsk_words("""\
一级词汇表
55 长
238 门
416 行
550 不行
1 一
二级词汇表
673 银行
715 长
四级词汇表
283 行
七一九级词汇表
1 …极了
""")


def words_by_simplified(words: list[WordRecord]) -> dict[str, WordRecord]:
    """Word records in, the same records keyed by simplified form out."""
    return {word["simplified"]: word for word in words}


@pytest.fixture
def words() -> dict[str, WordRecord]:
    return words_by_simplified(build_words(SIMPLIFIED, TRADITIONAL, CEDICT, HSK_WORDS))


# --- small helpers ------------------------------------------------------


def test_unique_in_order() -> None:
    assert unique_in_order(["長", "長", "门", "長"]) == ["長", "门"]


def test_group_cedict_keeps_every_reading_in_file_order() -> None:
    grouped = group_cedict(CEDICT)
    assert [entry["pinyin"] for entry in grouped["行"]] == ["hang2", "heng2", "xing2"]
    assert [entry["pinyin"] for entry in grouped["长"]] == ["chang2", "zhang3"]


def test_hsk_word_levels_lowest_level_wins() -> None:
    levels = hsk_word_levels(HSK_WORDS)
    assert levels["行"] == 1  # listed at 1 and 4
    assert levels["长"] == 1  # listed at 1 and 2
    assert levels["银行"] == 2


def test_hsk_word_levels_skips_patterns() -> None:
    assert "…极了" not in hsk_word_levels(HSK_WORDS)


@pytest.mark.parametrize(
    ("simplified", "pinyin", "expected"),
    [("门", "Men2", True), ("门", "men2", False), ("清", "Qing1", True), ("行", "xing2", False)],
)
def test_is_surname(simplified: str, pinyin: str, expected: bool) -> None:
    [entry] = [e for e in group_cedict(CEDICT)[simplified] if e["pinyin"] == pinyin]
    assert is_surname(entry) is expected


def test_word_readings_keep_traditional_per_reading() -> None:
    readings = word_readings(group_cedict(CEDICT)["发"])
    assert [(r["pinyin"], r["traditional"]) for r in readings] == [
        ("fa1", "發"),
        ("fa4", "髮"),
    ]


def test_traditional_frequencies_only_forms_found() -> None:
    index = {row["word"]: row for row in TRADITIONAL}
    assert traditional_frequencies(["長", "髮"], index) == [
        {"traditional": "長", "rank": 286, "per_million": 362.667}
    ]


# --- build_word ---------------------------------------------------------


def test_build_word_full_record() -> None:
    index = {row["word"]: row for row in TRADITIONAL}
    record = build_word("银行", group_cedict(CEDICT)["银行"], SIMPLIFIED[6], index, 2)
    assert record == {
        "simplified": "银行",
        "traditional": ["銀行"],
        "readings": [
            {
                "pinyin": "yin2 hang2",
                "traditional": "銀行",
                "definitions": ["bank", "CL:家[jia1],個|个[ge4]"],
                "is_surname": False,
                "character_readings": [],
            }
        ],
        "frequency_rank": 769,
        "per_million": 143.681,
        "traditional_frequency": [{"traditional": "銀行", "rank": 854, "per_million": 130.809}],
        "hsk_level": 2,
        "in_dictionary": True,
        "pronunciation_status": "dictionary",
        "pronunciation_source": "cc-cedict",
        "learning_use": "standalone",
        "standard_form": None,
    }


def test_build_word_not_in_dictionary() -> None:
    record = build_word("很多", [], SIMPLIFIED[2], {}, None)
    assert record["in_dictionary"] is False
    assert record["readings"] == []
    assert record["traditional"] == []
    assert record["frequency_rank"] == 191


# --- build_words --------------------------------------------------------


def test_build_words_order_frequency_then_hsk_extras() -> None:
    words = build_words(SIMPLIFIED, TRADITIONAL, CEDICT, HSK_WORDS)
    assert [word["simplified"] for word in words] == [
        "他", "们", "很多", "行", "长", "不行", "银行", "门", "清", "T恤", "一",
    ]


def test_build_words_xing_three_readings_one_hsk_level(words: dict[str, WordRecord]) -> None:
    xing = words["行"]
    assert [r["pinyin"] for r in xing["readings"]] == ["hang2", "heng2", "xing2"]
    assert xing["hsk_level"] == 1
    assert xing["traditional"] == ["行"]
    assert xing["traditional_frequency"] == [{"traditional": "行", "rank": 647, "per_million": 168.014}]


def test_build_words_chang_both_readings_and_traditional(words: dict[str, WordRecord]) -> None:
    chang = words["长"]
    assert [r["pinyin"] for r in chang["readings"]] == ["chang2", "zhang3"]
    assert chang["traditional"] == ["長"]
    assert chang["traditional_frequency"][0]["rank"] == 286


def test_build_words_surname_reading_marked(words: dict[str, WordRecord]) -> None:
    men = words["门"]
    assert [(r["pinyin"], r["is_surname"]) for r in men["readings"]] == [
        ("Men2", True),
        ("men2", False),
    ]


def test_build_words_phrase_missing_from_cedict_is_kept(words: dict[str, WordRecord]) -> None:
    assert words["很多"]["in_dictionary"] is False
    assert words["很多"]["frequency_rank"] == 191


def test_build_words_hsk_word_missing_from_shiberu_is_kept(words: dict[str, WordRecord]) -> None:
    yi = words["一"]
    assert yi["frequency_rank"] is None
    assert yi["per_million"] is None
    assert yi["hsk_level"] == 1
    assert yi["in_dictionary"] is True


def test_build_words_word_not_in_hsk(words: dict[str, WordRecord]) -> None:
    assert words["他"]["hsk_level"] is None  # not in this HSK sample


def test_build_words_each_word_once(words: dict[str, WordRecord]) -> None:
    all_words = build_words(SIMPLIFIED, TRADITIONAL, CEDICT, HSK_WORDS)
    assert len(all_words) == len({word["simplified"] for word in all_words})


def test_build_words_no_traditional_frequency_when_form_missing(words: dict[str, WordRecord]) -> None:
    assert words["他"]["traditional_frequency"] == []  # 他 not in this traditional sample


def test_build_words_keeps_words_with_latin_letters(words: dict[str, WordRecord]) -> None:
    tee = words["T恤"]
    assert tee["in_dictionary"] is True
    assert [r["pinyin"] for r in tee["readings"]] == ["T xu4"]
    assert tee["frequency_rank"] == 8163
