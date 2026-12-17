"""Tests for pipeline/mvp.py, on real export records (tests/fixtures/mvp_export.json)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from pipeline.mvp import (
    MEANINGS_PATH,
    Settings,
    audio_choice,
    build_mvp,
    clean_definition,
    examples_by_pair,
    g2pw_problems,
    ineligible_reason,
    main,
    mvp_problems,
    parse_meanings,
    reading_pairs,
    short_meaning,
    taught_entries,
)

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "mvp_export.json").read_text("utf-8"))
WORDS: list[dict] = FIXTURE["words"]
CHARACTERS: list[dict] = FIXTURE["characters"]
BY_WORD = {word["simplified"]: word for word in WORDS}
BY_CHARACTER = {record["simplified"]: record for record in CHARACTERS}
MEANINGS = parse_meanings(MEANINGS_PATH.read_text("utf-8"))


def built(words: list[dict] = WORDS, settings: Settings = Settings()) -> tuple:
    return build_mvp(words, CHARACTERS, MEANINGS, settings)


def lessons_by_word(words: list[dict] = WORDS, settings: Settings = Settings()) -> dict[str, dict]:
    return {lesson["word"]: lesson for lesson in built(words, settings)[0]}


# --- meanings -----------------------------------------------------------


def test_parse_meanings_reads_the_curated_file() -> None:
    assert MEANINGS[("的", "de5")].startswith("particle marking possession or description")
    assert ("在", "zai4") in MEANINGS


@pytest.mark.parametrize(
    "text",
    [
        "word\tpinyin\tmeaning\n的\tde5\tx\n",  # wrong header
        "word\tpinyin\tmeaning\tsource\n的\tde5\tx\n",  # missing column
        "word\tpinyin\tmeaning\tsource\n的\tde5\tx\t\n",  # no source
        "word\tpinyin\tmeaning\tsource\n的\tde5\tx\ty\n的\tde5\tz\ty\n",  # twice
    ],
)
def test_parse_meanings_rejects_malformed_rows(text: str) -> None:
    with pytest.raises(ValueError):
        parse_meanings(text)


@pytest.mark.parametrize(
    ("definition", "cleaned"),
    [
        ("you (informal, as opposed to courteous 您[nin2])", "you"),
        ("to be (followed by substantives only)", "to be"),
        ("(completed action marker)", "completed action marker"),  # nothing would remain
        ("(joining two nouns) and; together with; with (Taiwan pr. [han4])", "and; together with; with"),
        ("bank", "bank"),
    ],
)
def test_clean_definition(definition: str, cleaned: str) -> None:
    assert clean_definition(definition) == cleaned


def test_short_meaning_skips_notes() -> None:
    assert short_meaning(["old variant of 和[he2]", "harmony"]) == "harmony"
    assert short_meaning(["CL:個|个[ge4]"]) == "CL:個|个[ge4]"  # only notes: keep one rather than nothing
    assert short_meaning([]) == ""


# --- words --------------------------------------------------------------


def test_taught_entries_put_the_common_meaning_first() -> None:
    """和 he2: CC-CEDICT lists 咊 "old variant" and the surname before "and"."""
    first = taught_entries(BY_WORD["和"])[0]
    assert first["traditional"] == "和" and first["definitions"][0].startswith("(joining two nouns) and")


def test_reading_pairs_are_specific_to_the_word() -> None:
    """不了 uses 了 le5; 了解 uses 了 liao3."""
    assert reading_pairs(BY_WORD["不了"]) == [("不", "bu4"), ("了", "le5")]
    assert reading_pairs(BY_WORD["了解"]) == [("了", "liao3"), ("解", "jie3")]


def test_ineligible_reasons() -> None:
    assert ineligible_reason(BY_WORD["很多"], Settings()) == "not in CC-CEDICT"
    assert ineligible_reason(BY_WORD["一"], Settings()) == "not in the top words"  # Shiberu has no rank for 一
    assert ineligible_reason(BY_WORD["苹果"], Settings(top=1000)) == "not in the top words"
    assert ineligible_reason(BY_WORD["苹果"], Settings()) is None
    flagged = {**BY_WORD["苹果"], "depends_on_g2pw": True}
    assert ineligible_reason(flagged, Settings()) == "depends on g2pW"
    assert ineligible_reason(flagged, Settings(exclude_g2pw=False)) is None


# --- lessons ------------------------------------------------------------


def test_lessons_follow_frequency_and_teach_each_reading_once() -> None:
    lessons = built()[0]
    assert [lesson["word"] for lesson in lessons[:5]] == ["的", "了", "是", "在", "不"]
    taught = [(new["character"], new["pinyin"]) for lesson in lessons for new in lesson["new"]]
    assert len(taught) == len(set(taught))


def test_unlocks_use_specific_readings() -> None:
    """不了 (了 le5) unlocks with 不; 了解 needs 了 liao3, so it is a lesson of its own."""
    lessons = lessons_by_word()
    assert lessons["不"]["unlocks"] == ["不是", "是不是", "不了"]
    assert {(new["character"], new["pinyin"]) for new in lessons["了解"]["new"]} == {("了", "liao3"), ("解", "jie3")}
    assert all("了解" not in lesson["unlocks"] for lesson in lessons.values())


def test_a_lesson_can_teach_two_readings_and_unlock_words_needing_earlier_lessons() -> None:
    """一个 teaches 一 yi1 and 个 ge4; 这个 also needs 这 (taught earlier), so 一个 unlocks it."""
    lesson = lessons_by_word()["一个"]
    assert lesson["new"] == [{"character": "一", "pinyin": "yi1"}, {"character": "个", "pinyin": "ge4"}]
    assert lesson["unlocks"] == ["这个", "个", "个人"]


def test_say_it_in_lists_other_words_with_the_same_reading() -> None:
    lessons = lessons_by_word()
    assert lessons["的"]["say_it_in"] == [{"character": "的", "pinyin": "de5", "words": ["真的"]}]
    assert lessons["进行"]["say_it_in"][1] == {"character": "行", "pinyin": "xing2", "words": []}  # 进行 itself is excluded


def test_audio_never_speaks_a_polyphonic_character_alone() -> None:
    examples = examples_by_pair([word for word in WORDS if ineligible_reason(word, Settings()) is None])
    assert audio_choice(BY_WORD["的"], BY_CHARACTER, examples) == "via:真的"
    assert audio_choice(BY_WORD["行"], BY_CHARACTER, examples) == "via:进行"
    assert audio_choice(BY_WORD["是"], BY_CHARACTER, examples) == "word"  # one reading
    assert audio_choice(BY_WORD["银行"], BY_CHARACTER, examples) == "word"
    assert audio_choice(BY_WORD["了"], BY_CHARACTER, {}) == "none"  # no stand-in available


# --- records ------------------------------------------------------------


def test_lesson_word_teaches_the_common_word_and_keeps_proper_names_for_browsing() -> None:
    words = {word["simplified"]: word for word in built()[1]}
    apple = words["苹果"]
    assert (apple["pinyin"], apple["display"], apple["meaning"], apple["traditional"]) == (
        "ping2 guo3",
        "píng guǒ",
        "apple",
        "蘋果",
    )
    assert [(entry["pinyin"], entry["proper_name"]) for entry in apple["entries"]] == [
        ("Ping2 guo3", True),
        ("ping2 guo3", False),
    ]
    assert apple["entries"][0]["definitions"] == ["Apple (American tech company)"]


def test_lesson_word_display_shows_spoken_tones_but_stores_dictionary_tones() -> None:
    words = {word["simplified"]: word for word in built()[1]}
    assert (words["不是"]["pinyin"], words["不是"]["display"]) == ("bu4 shi4", "bú shì")
    assert (words["一个"]["pinyin"], words["一个"]["display"]) == ("yi1 ge5", "yí ge")
    assert words["和"]["traditional"] == ""  # same as simplified: no line on the card


def test_curated_meaning_applies_to_word_and_character_reading() -> None:
    _, words, characters, _, _ = built()
    的_word = next(word for word in words if word["simplified"] == "的")
    的_reading = next(reading for record in characters if record["simplified"] == "的" for reading in record["readings"] if reading["pinyin"] == "de5")
    assert 的_word["meaning"] == 的_reading["meaning"] == MEANINGS[("的", "de5")]
    assert 的_reading["lesson"] == 1


# --- checks -------------------------------------------------------------


def test_real_records_pass_every_check() -> None:
    assert built()[4] == []


def test_g2pw_setting_and_check() -> None:
    """With g2pW excluded, a g2pW-dependent word is left out, and the check
    catches one that gets in anyway; --include-g2pw lets it in."""
    flagged = [{**word, "depends_on_g2pw": word["simplified"] == "苹果"} for word in WORDS]
    excluded = built(flagged)
    assert "苹果" not in {word["simplified"] for word in excluded[1]}
    assert excluded[3]["left_out_by_reason"]["depends on g2pW"] == 1
    included = built(flagged, Settings(exclude_g2pw=False))
    assert "苹果" in {word["simplified"] for word in included[1]} and included[4] == []
    problems = g2pw_problems(included[1], Settings())
    assert problems == ["苹果: depends on g2pW but g2pW is excluded"]
    assert problems[0] in mvp_problems(included[0], included[1], included[2], {w["simplified"]: w for w in flagged}, Settings())


def test_checks_catch_a_misplaced_unlock_and_a_proper_name_reading() -> None:
    lessons, words, characters, _, _ = built()
    exported = {word["simplified"]: word for word in WORDS}
    broken = copy.deepcopy(lessons)
    broken[0]["unlocks"].append("不是")  # 不是 isn't readable after lesson 1
    assert "lesson 1: 不是 isn't unlocked exactly here" in mvp_problems(broken, words, characters, exported, Settings())
    renamed = [{**word, "pinyin": "Ping2 guo3"} if word["simplified"] == "苹果" else word for word in words]
    assert "苹果: teaches the proper name Ping2 guo3 over a common word" in mvp_problems(
        lessons, renamed, characters, exported, Settings()
    )


def test_main_writes_reproducible_files(tmp_path: Path) -> None:
    source = tmp_path / "export"
    source.mkdir()
    (source / "words.json").write_text(json.dumps(WORDS, ensure_ascii=False), "utf-8")
    (source / "characters.json").write_text(json.dumps(CHARACTERS, ensure_ascii=False), "utf-8")
    for run in ("first", "second"):
        assert main(["--input", str(source), "--output", str(tmp_path / run)]) == 0
    for name in ("lessons.json", "lesson_words.json", "lesson_characters.json", "mvp_info.json", "LICENSE"):
        assert (tmp_path / "first" / name).read_bytes() == (tmp_path / "second" / name).read_bytes()
    info = json.loads((tmp_path / "first" / "mvp_info.json").read_text("utf-8"))
    assert info["settings"] == {"top": 5000, "exclude_g2pw": True}
    assert info["counts"]["lesson_words_depending_on_g2pw"] == 0


def test_curated_meaning_must_match_a_real_reading() -> None:
    from pipeline.mvp import meaning_problems

    assert meaning_problems({("在", "zai4"): "at"}, BY_WORD, BY_CHARACTER) == []
    assert meaning_problems({("在", "zai3"): "at"}, BY_WORD, BY_CHARACTER) == [
        "meanings.tsv: 在 zai3 matches no reading of a word or character"
    ]
