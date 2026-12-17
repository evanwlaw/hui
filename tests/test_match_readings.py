"""Tests for pipeline/match_readings.py, using real lines from each source."""

from __future__ import annotations

import pytest

from pipeline.match_readings import (
    added_readings,
    character_reading,
    dictionary_guess,
    dictionary_character_readings,
    dictionary_word_pinyin,
    guess_word,
    is_chinese,
    match_readings,
    match_syllable,
    match_word_reading,
    match_words,
    strip_tone,
)
from pipeline.merge import WordRecord, build_words
from pipeline.parse_cedict import parse_cedict
from pipeline.parse_shiberu import ShiberuWord
from pipeline.parse_unihan import parse_unihan

# Real CC-CEDICT lines (2026-12-15 release; long definitions shortened).
CEDICT = parse_cedict("""\
T恤 T恤 [T xu4] /(loanword) T-shirt/
一 一 [yi1] /one/
一個 一个 [yi1 ge5] /a; an; one/
一個勁 一个劲 [yi1 ge4 jin4] /continuously/persistently/incessantly/
不 不 [bu4] /no; not so/
不行 不行 [bu4 xing2] /won't do/
了 了 [le5] /(completed action marker)/
了 了 [liao3] /to finish/
個 个 [ge3] /used in 自個兒|自个儿[zi4 ge3 r5]/
個 个 [ge4] /(classifier used before a noun that has no specific classifier)/
勁 劲 [jin4] /strength/energy/Taiwan pr. [jing4]/
匙 匙 [chi2] /spoon/
單 单 [Shan4] /surname Shan/
單 单 [chan2] /used in 單于|单于[chan2 yu2]/
單 单 [dan1] /bill/list/form/single/only/
匙 匙 [shi5] /used in 鑰匙|钥匙[yao4 shi5]/
和 和 [He2] /surname He/
和 和 [he2] /(joining two nouns) and; together with/
和 和 [he4] /to compose a poem in reply/
和 和 [hu2] /to complete a set in mahjong or playing cards/
和 和 [huo2] /to combine a powdery substance with water/
和 和 [huo4] /to mix (ingredients) together/
多 多 [duo1] /many; much/
好 好 [hao3] /good/appropriate; proper/
好 好 [hao4] /to be fond of/
就 就 [jiu4] /(after a suppositional clause) in that case; then/
很 很 [hen3] /very; quite/
恤 恤 [xu4] /anxiety/sympathy/
暖 暖 [nuan3] /warm/to warm/
暖和 暖和 [nuan3 huo5] /warm/nice and warm/
更 更 [geng1] /to change or replace/
更 更 [geng4] /more/even more/
月 月 [yue4] /moon/month/monthly/
東 东 [Dong1] /surname Dong/
東 东 [dong1] /east/
東西 东西 [dong1 xi1] /east and west/
東西 东西 [dong1 xi5] /thing/stuff/
西 西 [Xi1] /the West/
西 西 [xi1] /west/
行 行 [hang2] /(bound form) row; line/
行 行 [heng2] /used in 道行[dao4 heng2]/
行 行 [xing2] /(bound form) to walk; to go/
銀 银 [yin2] /silver/
銀行 银行 [yin2 hang2] /bank/
鑰 钥 [yue4] /key/also pr. [yao4]/
鑰匙 钥匙 [yao4 shi5] /key/
""")

# Real lines from Unihan_Readings.txt (Unicode 18.0.0).
UNIHAN = parse_unihan("""\
U+4E2A\tkHanyuPinlu\tgè(11693) ge(1891) gě(18)
U+4E2A\tkXHC1983\t0373.090:gě 0373.120:gè
U+4E86\tkMandarin\tle
U+548C\tkHanyuPinlu\thé(9513) huo(38) he(24) hè(9)
U+548C\tkMandarin\thé
U+548C\tkXHC1983\t0517.020:hé 0525.030:hè 0546.010:hú 0567.040:huó 0569.020:huò
U+591A\tkHanyuPinlu\tduō(3027)
U+591A\tkMandarin\tduō
U+597D\tkMandarin\thǎo
U+5C31\tkMandarin\tjiù
U+6708\tkMandarin\tyuè
U+66F4\tkMandarin\tgèng
U+884C\tkMandarin\txíng
U+94A5\tkHanyuPinlu\tyào(13)
U+94A5\tkMandarin\tyào
U+94A5\tkXHC1983\t1344.020:yào 1430.040:yuè
""")

# Real rows from the Shiberu simplified list.
SIMPLIFIED: list[ShiberuWord] = [
    {"word": "和", "rank": 8, "per_million": 7235.89},
    {"word": "一个", "rank": 18, "per_million": 3592.741},
    {"word": "很", "rank": 32, "per_million": 2842.542},
    {"word": "多", "rank": 70, "per_million": 1524.109},
    {"word": "东西", "rank": 153, "per_million": 666.985},
    {"word": "很多", "rank": 191, "per_million": 555.402},
    {"word": "更好", "rank": 703, "per_million": 158.937},
    {"word": "不行", "rank": 362, "per_million": 277.234},
    {"word": "银行", "rank": 769, "per_million": 143.681},
    {"word": "就行了", "rank": 1525, "per_million": 73.084},
    {"word": "一个月", "rank": 2022, "per_million": 54.236},
    {"word": "钥匙", "rank": 3662, "per_million": 27.654},
    {"word": "T恤", "rank": 8163, "per_million": 9.859},
    {"word": "暖和", "rank": 14047, "per_million": 4.893},
]

READINGS = dictionary_character_readings(CEDICT)


def words_by_simplified(words: list[WordRecord]) -> dict[str, WordRecord]:
    """Word records in, the same records keyed by simplified form out."""
    return {word["simplified"]: word for word in words}


@pytest.fixture
def result() -> tuple[dict[str, WordRecord], list]:
    words = build_words(SIMPLIFIED, [], CEDICT, [])
    completed, report = match_readings(words, CEDICT, UNIHAN)
    return words_by_simplified(completed), report


# --- small helpers ------------------------------------------------------


@pytest.mark.parametrize(
    ("character", "expected"),
    [("行", True), ("们", True), ("𠀀", True), ("T", False), ("，", False), ("1", False)],
)
def test_is_chinese(character: str, expected: bool) -> None:
    assert is_chinese(character) is expected


@pytest.mark.parametrize(
    ("syllable", "expected"), [("xing2", "xing"), ("men5", "men"), ("nü3", "nü"), ("r", "r")]
)
def test_strip_tone(syllable: str, expected: str) -> None:
    assert strip_tone(syllable) == expected


def test_dictionary_character_readings_xing_and_surnames_lowercased() -> None:
    assert READINGS["行"] == ["hang2", "heng2", "xing2"]
    assert READINGS["和"] == ["he2", "he4", "hu2", "huo2", "huo4"]  # He2 merged into he2
    assert "一个" not in READINGS  # only single characters


# --- match_syllable: one rule each --------------------------------------


def test_exact() -> None:
    assert match_syllable("行", "hang2", READINGS["行"], None) == ("hang2", "exact")


def test_exact_ignores_capital_of_surname_or_name() -> None:
    assert match_syllable("西", "Xi1", READINGS["西"], None) == ("xi1", "exact")


def test_tone_differs_one_reading_with_that_sound() -> None:
    assert match_syllable("西", "xi5", READINGS["西"], None) == ("xi1", "tone_differs")


def test_unihan_count_picks_clearly_more_common() -> None:
    assert match_syllable("个", "ge5", READINGS["个"], UNIHAN["个"]) == ("ge4", "unihan_count")


def test_unihan_count_without_counts_is_unmatched() -> None:
    # 个 without Unihan: ge3 and ge4 both sound like ge5.
    assert match_syllable("个", "ge5", READINGS["个"], None) == (None, "unmatched")


def test_unihan_count_tie_is_unmatched() -> None:
    # 和 huo5: Unihan has no count for huo2 or huo4 (only for huo5 itself).
    assert match_syllable("和", "huo5", READINGS["和"], UNIHAN["和"]) == (None, "unmatched")


def test_unihan_added_reading_missing_from_cedict() -> None:
    assert match_syllable("钥", "yao4", READINGS["钥"], UNIHAN["钥"]) == ("yao4", "unihan_added")


def test_unihan_main_reading_counts() -> None:
    # 嫲 'grandma' has no CC-CEDICT entry; Unihan's only reading is kMandarin mā.
    grandma = parse_unihan("U+5AF2\tkMandarin\tmā\n")["嫲"]
    assert match_syllable("嫲", "ma1", [], grandma) == ("ma1", "unihan_added")


def test_no_evidence_is_unmatched() -> None:
    assert match_syllable("钥", "yao4", READINGS["钥"], None) == (None, "unmatched")


def test_letter_is_not_chinese() -> None:
    assert match_syllable("T", "T", [], None) == (None, "not_chinese")


# --- match_word_reading / match_words -----------------------------------


def test_match_word_reading_yinhang() -> None:
    assert match_word_reading("银行", "yin2 hang2", READINGS, UNIHAN) == [
        ("yin2", "exact"),
        ("hang2", "exact"),
    ]


def test_match_word_reading_buxing_uses_other_reading_of_xing() -> None:
    assert match_word_reading("不行", "bu4 xing2", READINGS, UNIHAN)[1] == ("xing2", "exact")


def test_match_word_reading_syllable_count_differs() -> None:
    assert match_word_reading("银行", "yin2", READINGS, UNIHAN) == [
        (None, "syllable_count_differs"),
        (None, "syllable_count_differs"),
    ]


def test_match_words_does_not_change_its_input() -> None:
    words = build_words(SIMPLIFIED, [], CEDICT, [])
    match_words(words, READINGS, UNIHAN)
    assert all(reading["character_readings"] == [] for word in words for reading in word["readings"])


def test_match_words_reports_only_rows_worth_checking() -> None:
    words = build_words(SIMPLIFIED, [], CEDICT, [])
    _, report = match_words(words, READINGS, UNIHAN)
    assert {(row["word"], row["character"], row["method"], row["reading"]) for row in report} == {
        ("一个", "个", "unihan_count", "ge4"),
        ("钥匙", "钥", "unihan_added", "yao4"),
        ("暖和", "和", "unmatched", None),
    }


def test_added_readings() -> None:
    words = build_words(SIMPLIFIED, [], CEDICT, [])
    _, report = match_words(words, READINGS, UNIHAN)
    assert added_readings(report) == {"钥": ["yao4"]}


# --- match_readings: whole step on real words ---------------------------


def test_every_reading_of_dongxi_matched(result: tuple) -> None:
    words, _ = result
    assert [r["character_readings"] for r in words["东西"]["readings"]] == [
        ["dong1", "xi1"],
        ["dong1", "xi1"],
    ]


def test_yige_and_yaoshi(result: tuple) -> None:
    words, _ = result
    assert words["一个"]["readings"][0]["character_readings"] == ["yi1", "ge4"]
    assert words["钥匙"]["readings"][0]["character_readings"] == ["yao4", "shi5"]


def test_latin_letter_gets_none(result: tuple) -> None:
    words, _ = result
    assert words["T恤"]["readings"][0]["character_readings"] == [None, "xu4"]


def test_unmatched_character_gets_none(result: tuple) -> None:
    words, _ = result
    assert words["暖和"]["readings"][0]["character_readings"] == ["nuan3", None]


def test_word_not_in_dictionary_gets_guessed_pinyin(result: tuple) -> None:
    words, _ = result
    henduo = words["很多"]
    assert henduo["pronunciation_status"] == "unverified"
    assert henduo["pronunciation_source"] == "dictionary-guess"
    assert henduo["in_dictionary"] is False
    assert henduo["readings"] == [
        {
            "pinyin": "hen3 duo1",
            "traditional": "",
            "definitions": [],
            "is_surname": False,
            "character_readings": ["hen3", "duo1"],
        }
    ]


def test_dictionary_words_are_not_guessed(result: tuple) -> None:
    words, _ = result
    assert words["银行"]["pronunciation_status"] == "dictionary"
    assert words["银行"]["pronunciation_source"] == "cc-cedict"


# --- guessing -----------------------------------------------------------
# Word frequency plays no part: pronunciation comes from dictionaries only.

WORD_PINYIN = dictionary_word_pinyin(CEDICT)


def test_dictionary_word_pinyin_first_reading_but_not_surname() -> None:
    assert WORD_PINYIN["一个"] == "yi1 ge5"
    assert WORD_PINYIN["东西"] == "dong1 xi1"  # first of its two readings
    assert WORD_PINYIN["和"] == "he2"  # not the surname He2 listed before it
    assert WORD_PINYIN["行"] == "hang2"
    # 单: the surname Shan4 comes first, so the first everyday reading wins.
    assert WORD_PINYIN["单"] == "chan2"


def test_character_reading_unihan_first_then_dictionary() -> None:
    assert character_reading("更", WORD_PINYIN, UNIHAN) == "geng4"  # CC-CEDICT lists geng1 first
    assert character_reading("行", WORD_PINYIN, {}) == "hang2"
    assert character_reading("们", WORD_PINYIN, UNIHAN) is None


def test_dictionary_guess_genghao_and_jiuxingle() -> None:
    # The two errors the old frequency-based guess made (geng1, liao3).
    assert dictionary_guess("更好", WORD_PINYIN, UNIHAN) == ["geng4", "hao3"]
    assert dictionary_guess("就行了", WORD_PINYIN, UNIHAN) == ["jiu4", "xing2", "le5"]


def test_dictionary_guess_uses_longest_dictionary_word() -> None:
    # 一个 is a CC-CEDICT word (yi1 ge5); 月 is left on its own.
    assert dictionary_guess("一个月", WORD_PINYIN, UNIHAN) == ["yi1", "ge5", "yue4"]
    # 不行 is a word, so 行 is xing2 even without Unihan.
    assert dictionary_guess("很不行", WORD_PINYIN, {}) == ["hen3", "bu4", "xing2"]
    # 一个劲 (yi1 ge4 jin4) beats the shorter 一个 (yi1 ge5).
    assert dictionary_guess("一个劲很", WORD_PINYIN, {}) == ["yi1", "ge4", "jin4", "hen3"]


def test_dictionary_guess_keeps_letters_as_written() -> None:
    assert dictionary_guess("A很", WORD_PINYIN, UNIHAN) == ["A", "hen3"]
    assert dictionary_guess("T恤很多", WORD_PINYIN, UNIHAN) == ["T", "xu4", "hen3", "duo1"]


def test_dictionary_guess_character_with_no_reading_is_none() -> None:
    assert dictionary_guess("很们", WORD_PINYIN, UNIHAN) is None


def test_guess_word_matches_each_character() -> None:
    word = build_words([{"word": "一个月", "rank": 2022, "per_million": 54.236}], [], CEDICT, [])[0]
    guessed = guess_word(word, WORD_PINYIN, READINGS, UNIHAN)
    assert guessed["pronunciation_source"] == "dictionary-guess"
    assert guessed["readings"][0]["pinyin"] == "yi1 ge5 yue4"
    assert guessed["readings"][0]["character_readings"] == ["yi1", "ge4", "yue4"]


def test_guess_word_keeps_letters_as_written() -> None:
    word = build_words([{"word": "A很", "rank": 1, "per_million": 1.0}], [], CEDICT, [])[0]
    guessed = guess_word(word, WORD_PINYIN, READINGS, UNIHAN)
    assert guessed["readings"][0]["pinyin"] == "A hen3"
    assert guessed["readings"][0]["character_readings"] == [None, "hen3"]


def test_guess_word_character_with_no_reading_leaves_word_unchanged() -> None:
    word = build_words([{"word": "很们", "rank": 1, "per_million": 1.0}], [], CEDICT, [])[0]
    assert guess_word(word, WORD_PINYIN, READINGS, UNIHAN) == word


def test_genghao_and_jiuxingle_in_whole_step(result: tuple) -> None:
    words, _ = result
    assert words["更好"]["readings"][0]["pinyin"] == "geng4 hao3"
    assert words["就行了"]["readings"][0]["character_readings"] == ["jiu4", "xing2", "le5"]
