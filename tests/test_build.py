"""Tests for pipeline/build.py: real CC-CEDICT lines, Shiberu ranks, curation rows and Unihan counts."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.build import (
    LICENSE_FILES,
    build_info,
    code_hash,
    common_words,
    components,
    default_reading,
    export_character,
    export_problems,
    export_word,
    export_words,
    to_json,
    write_outputs,
)
from pipeline.characters import build_characters
from pipeline.learning_use import apply_learning_uses, parse_learning_uses, spelling_redirects
from pipeline.match_readings import dictionary_character_readings, match_readings
from pipeline.merge import WordRecord, build_words
from pipeline.parse_cedict import parse_cedict
from pipeline.parse_mmah import parse_mmah
from pipeline.parse_shiberu import ShiberuWord
from pipeline.parse_unihan import parse_unihan
from pipeline.resolve_pronunciations import apply_correction

# Real CC-CEDICT lines (long definitions shortened).
CEDICT = parse_cedict(
    "還 还 [Huan2] /surname Huan/\n"
    "還 还 [hai2] /still/still in progress/\n"
    "還 还 [huan2] /to pay back/to return/\n"
    "還是 还是 [hai2 shi5] /still (as before)/had better/\n"
    "歸還 归还 [gui1 huan2] /to return sth/to revert/\n"
    "行 行 [hang2] /(bound form) row; line/\n"
    "行 行 [heng2] /used in 道行[dao4 heng2]/\n"
    "行 行 [xing2] /(bound form) to walk; to go; to travel/\n"
    "不行 不行 [bu4 xing2] /won't do/\n"
    "銀行 银行 [yin2 hang2] /bank/\n"
    "道行 道行 [dao4 heng2] /skills acquired through religious practice/\n"
    "的 的 [de5] /of; ~'s (possessive particle)/\n"
    "的 的 [di2] /really and truly/\n"
    "的確 的确 [di2 que4] /really/indeed/\n"
    "自己 自己 [zi4 ji3] /oneself/\n"
    "場 场 [chang2] /threshing floor/classifier for events/\n"
    "場 场 [chang3] /large place used for a specific purpose/\n"
    "一 一 [yi1] /one/\n"
    "段 段 [duan4] /paragraph; segment; section/\n"
)
# Real Shiberu ranks and frequencies per million.
SHIBERU: list[ShiberuWord] = [
    {"word": "的", "rank": 1, "per_million": 57864.859},
    {"word": "还", "rank": 30, "per_million": 2906.796},
    {"word": "自己", "rank": 58, "per_million": 1894.615},
    {"word": "还是", "rank": 104, "per_million": 1034.719},
    {"word": "行", "rank": 319, "per_million": 312.022},
    {"word": "不行", "rank": 362, "per_million": 277.234},
    {"word": "银行", "rank": 769, "per_million": 143.681},
    {"word": "一场", "rank": 854, "per_million": 130.292},
    {"word": "的确", "rank": 1751, "per_million": 64.006},
    {"word": "一段", "rank": 1990, "per_million": 55.202},
    {"word": "的的", "rank": 4340, "per_million": 22.0},
    {"word": "自已", "rank": 10934, "per_million": 6.778},
    {"word": "归还", "rank": 12331, "per_million": 5.796},
    {"word": "道行", "rank": 40913, "per_million": 1.113},
]
# Real rows of curation/fragments.tsv.
FRAGMENTS = (
    "word\trank\tkind\tvalid\tuse\tstandard_form\twhy\n"
    "的的\t4340\tdictionary word\tyes\treference\t\t汉典 dí dí 'clear, bright' (literary)\n"
    "一场\t854\tcontext reading\tyes\tcontextual\t\tclassifier 场: cháng for events, chǎng for matches\n"
    "自已\t10934\tmisspelling\tno\texcluded\t自己\tcommon typo for 自己 zì jǐ\n"
)
ROWS = parse_learning_uses(FRAGMENTS)
# Real kHanyuPinlu lines.
UNIHAN = parse_unihan("U+8FD8\tkHanyuPinlu\thái(5894) huán(103)\nU+884C\tkHanyuPinlu\txíng(2943) háng(218)\n")
# A real Make Me a Hanzi line ("matches" dropped).
MMAH = parse_mmah(
    '{"character":"行","definition":"to go, to walk, to move; professional","pinyin":["xíng"],'
    '"decomposition":"⿰彳亍","etymology":{"type":"ideographic","hint":"To take small steps 亍 with '
    "one's feet 彳\"},\"radical\":\"行\"}\n"
)


def settled_words() -> list[WordRecord]:
    """The sample as step 3 leaves it, with the hand-checked readings of 的的 and 一场."""
    words, _ = match_readings(build_words(SHIBERU, [], CEDICT, []), CEDICT, {})
    words = apply_learning_uses(words, ROWS)
    readings = dictionary_character_readings(CEDICT)
    corrections = {"的的": ["di2 di2"], "一场": ["yi1 chang2", "yi1 chang3"]}
    return [
        apply_correction(word, corrections[word["simplified"]], readings, {}, {})
        if word["simplified"] in corrections
        else word
        for word in words
    ]


def characters() -> list:
    return build_characters(settled_words(), CEDICT, MMAH, [], UNIHAN)


def exported() -> dict:
    return {word["simplified"]: word for word in export_words(settled_words(), ROWS, characters())}


def problems_for(words: list) -> list[str]:
    """export_problems for these exported words, with the sample's characters and redirects."""
    settled = settled_words()
    return export_problems(
        words,
        [export_character(record) for record in characters()],
        spelling_redirects(settled),
        {word["simplified"] for word in settled},
    )


# --- default reading ----------------------------------------------------


def test_default_reading_one_character_word_follows_its_character() -> None:
    """CC-CEDICT lists 还's surname Huan2 first; 还 teaches hái (5,894) before huán (103)."""
    还 = next(record for record in characters() if record["simplified"] == "还")
    word = next(word for word in settled_words() if word["simplified"] == "还")
    assert [reading["pinyin"] for reading in word["readings"]] == ["Huan2", "hai2", "huan2"]
    assert default_reading(word, 还) == "hai2"


def test_default_reading_one_character_word_skips_a_bound_reading() -> None:
    """Real records: 似's teaching order puts shi4 (似的) first, but shi4 is only
    "used in 似的", so the word 似 alone is si4 "to seem". A variant spelling
    still has a meaning: 甚 shen2 "variant of 什" is not skipped. A hand-checked
    order wins over the character's: 佛 corrected to Fo2 "Buddha" first."""
    fixture = json.loads((Path(__file__).parent / "fixtures" / "merged_entries.json").read_text("utf-8"))
    words = {word["simplified"]: word for word in fixture["words"]}
    characters = {record["simplified"]: record for record in fixture["characters"]}
    assert [reading["pinyin"] for reading in characters["似"]["readings"]][0] == "shi4"
    assert default_reading(words["似"], characters["似"]) == "si4"
    assert default_reading(words["甚"], characters["甚"]) == "shen2"
    assert default_reading(words["佛"], characters["佛"]) == "fu2"  # 髴 "(female) head ornament" is a meaning
    checked = {**words["佛"], "pronunciation_status": "verified"}
    assert default_reading(checked, characters["佛"]) == "Fo2"


def test_default_reading_multiple_readings_of_行() -> None:
    assert exported()["行"]["default_reading"] == "xing2"


def test_default_reading_longer_word_takes_its_first_reading() -> None:
    """一场 is contextual: cháng by default; which one a sentence needs is the app's call."""
    assert exported()["一场"]["default_reading"] == "yi1 chang2"
    assert [reading["pinyin"] for reading in exported()["一场"]["readings"]] == ["yi1 chang2", "yi1 chang3"]


def longer_word(lines: str) -> WordRecord:
    """Real CC-CEDICT lines for one longer word in; that word as step 3 leaves it."""
    cedict = parse_cedict(lines)
    simplified = cedict[0]["simplified"]
    words, _ = match_readings(build_words([{"word": simplified, "rank": 1, "per_million": 1.0}], [], cedict, []), cedict, {})
    return words[0]


def test_default_reading_prefers_common_word_over_proper_name_with_same_syllables() -> None:
    """CC-CEDICT lists 苹果's "Apple (American tech company)" first; the learner is taught "apple".
    The proper-name reading stays in the record for dictionary browsing."""
    word = longer_word(
        "蘋果 苹果 [Ping2 guo3] /Apple (American tech company)/\n蘋果 苹果 [ping2 guo3] /apple/CL:個|个[ge4],顆|颗[ke1]/\n"
    )
    assert default_reading(word, None) == "ping2 guo3"
    assert [reading["pinyin"] for reading in word["readings"]] == ["Ping2 guo3", "ping2 guo3"]


def test_default_reading_keeps_proper_name_without_common_word_reading() -> None:
    """中国 is only a proper name; 南海's second reading is still capitalized."""
    assert default_reading(longer_word("中國 中国 [Zhong1 guo2] /China/\n"), None) == "Zhong1 guo2"
    nan_hai = longer_word(
        "南海 南海 [Nan2 Hai3] /South China Sea/\n南海 南海 [Nan2 hai3] /see 南海區|南海区[Nan2 hai3 Qu1]/\n"
    )
    assert default_reading(nan_hai, None) == "Nan2 Hai3"


def test_default_reading_without_character_record_or_readings() -> None:
    """Without a character record, 还's surname Huan2 still gives way to huan2."""
    word = next(word for word in settled_words() if word["simplified"] == "还")
    assert default_reading(word, None) == "huan2"
    assert default_reading({**word, "readings": []}, None) is None


# --- word records -------------------------------------------------------


def test_dictionary_word_exports_no_frequency() -> None:
    """的的's rank 4,340 belongs to the string (mostly doubled 的), not to dí dí 'bright'."""
    的的 = exported()["的的"]
    assert (的的["frequency_rank"], 的的["per_million"], 的的["traditional_frequency"]) == (None, None, [])
    assert (的的["reference_kind"], 的的["pronunciation_exercise"]) == ("dictionary word", "none")


def test_other_words_keep_their_frequency() -> None:
    assert (exported()["一场"]["frequency_rank"], exported()["一场"]["per_million"]) == (854, 130.292)
    assert exported()["一场"]["reference_kind"] is None


def test_excluded_words_are_not_exported() -> None:
    assert "自已" not in exported()


def test_exercises() -> None:
    words = exported()
    assert words["一场"]["pronunciation_exercise"] == "in a sentence"
    assert words["银行"]["pronunciation_exercise"] == "standalone"


def test_depends_on_g2pw() -> None:
    """Consensus means agreement with g2pW, and a 审音表 ruling picked one of two
    candidates, one of them g2pW's: both depend on it. CC-CEDICT and hand-checked
    readings don't; neither does our own guess."""
    word = next(word for word in settled_words() if word["simplified"] == "银行")
    expected = {
        "cc-cedict": False,
        "manual": False,
        "dictionary-guess": False,
        "consensus": True,
        "shenyin-1985": True,
        "g2pw": True,
    }
    for source, depends in expected.items():
        assert export_word({**word, "pronunciation_source": source}, None, None)["depends_on_g2pw"] is depends  # type: ignore[typeddict-item]


# --- character records --------------------------------------------------


def test_character_export_leaves_out_make_me_a_hanzi_fields() -> None:
    行 = next(record for record in characters() if record["simplified"] == "行")
    assert set(export_character(行)) == {
        "simplified", "traditional", "frequency_rank", "estimated_per_million",
        "hsk_level", "handwriting", "readings", "words",
    }
    assert components(characters()) == [
        {
            "simplified": "行",
            "decomposition": "⿰彳亍",
            "radical": "行",
            "etymology": {"type": "ideographic", "phonetic": None, "semantic": None, "hint": "To take small steps 亍 with one's feet 彳"},
        }
    ]


def test_common_words_skip_reference_and_unranked_words() -> None:
    """的: 的的 (a reference word) never shows, even if it had a top-5,000 rank."""
    的 = export_character(next(record for record in characters() if record["simplified"] == "的"))
    words = exported()
    assert common_words(的, words) == ["的", "的确"]
    ranked = {**words, "的的": {**words["的的"], "frequency_rank": 4340}}
    assert common_words(的, ranked) == ["的", "的确"]  # type: ignore[arg-type]


def test_common_words_fall_back_to_the_first_non_reference_word() -> None:
    道 = export_character(next(record for record in characters() if record["simplified"] == "道"))
    assert common_words(道, exported()) == ["道行"]  # rank 40,913: none in the top 5,000


# --- checks -------------------------------------------------------------


def test_export_problems_none_on_a_correct_export() -> None:
    assert problems_for(list(exported().values())) == []


def test_export_problems_find_each_broken_rule() -> None:
    words = exported()
    broken = [
        *(word for name, word in words.items() if name not in ("一场", "的的", "银行")),
        {**words["一场"], "pronunciation_exercise": "standalone"},
        {**words["的的"], "frequency_rank": 4340, "pronunciation_exercise": "standalone"},
        {**words["银行"], "default_reading": "yin2 xing2"},
        {**words["一段"], "readings": [{**words["一段"]["readings"][0], "pinyin": "yi2 duan4"}], "default_reading": "yi2 duan4"},
        {**words["自己"], "simplified": "自已", "learning_use": "excluded"},
    ]
    problems = problems_for(broken)
    assert "一场: contextual word practiced alone" in problems
    assert "的的: graded although reference, verified" in problems
    assert "的的: misleading frequency exported" in problems
    assert "银行: default reading yin2 xing2 is not one of its readings" in problems
    assert "一段: stores the spoken tone 一 yi2" in problems
    assert "自已: excluded word exported" in problems


def test_redirect_must_reach_an_exported_word() -> None:
    words = [word for name, word in exported().items() if name != "自己"]
    assert "redirect 自已 -> 自己: target not exported" in problems_for(words)


# --- files --------------------------------------------------------------


def test_to_json_one_record_per_line() -> None:
    assert to_json([{"word": "银行"}, {"word": "行"}]) == '[\n{"word":"银行"},\n{"word":"行"}\n]\n'.encode()
    assert to_json({"自已": "自己"}) == '{\n"自已":"自己"\n}\n'.encode()
    assert json.loads(to_json(list(exported().values()))) == json.loads(json.dumps(list(exported().values())))


def test_build_info_is_deterministic_and_has_no_clock() -> None:
    words = list(exported().values())
    arguments = ({"cc-cedict": {"sha256": "030a"}}, {"fragments.tsv": FRAGMENTS.encode()}, "abc", words, {"words.json": b"[]"})
    first, second = build_info(*arguments), build_info(*arguments)
    assert first == second
    assert first["inputs"]["curation"]["fragments.tsv"] == __import__("hashlib").sha256(FRAGMENTS.encode()).hexdigest()
    assert first["words_depending_on_g2pw"] == 0
    assert not {"built_at", "date", "time", "commit"} & set(first)


def test_code_hash_ignores_listing_order(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "b.py").write_text("y = 2\n")
    files = [tmp_path / "a.py", tmp_path / "b.py"]
    before = code_hash(files)
    assert code_hash(files[::-1]) == before
    (tmp_path / "b.py").write_text("y = 3\n")
    assert code_hash(files) != before


def test_write_outputs_copies_license_files(tmp_path: Path) -> None:
    licenses = tmp_path / "licenses"
    licenses.mkdir()
    for name in LICENSE_FILES:
        (licenses / name).write_text(f"{name} text\n")
    out = tmp_path / "out"
    write_outputs({"words.json": b"[]\n"}, out, licenses)
    assert (out / "words.json").read_bytes() == b"[]\n"
    assert all((out / name).read_text() == f"{name} text\n" for name in LICENSE_FILES)
    # building into the license folder itself leaves the license files alone
    write_outputs({"words.json": b"[]\n"}, licenses, licenses)
    assert (licenses / "LICENSE").read_text() == "LICENSE text\n"
