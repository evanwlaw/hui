"""Tests for pipeline/resolve_pronunciations.py: real source lines, real g2pW answers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline import resolve_pronunciations as resolver
from pipeline.learning_use import apply_learning_uses, parse_learning_uses

from pipeline.match_readings import dictionary_character_readings, match_readings
from pipeline.merge import WordRecord, build_words
from pipeline.parse_cedict import parse_cedict
from pipeline.parse_shenyin import parse_shenyin
from pipeline.parse_shiberu import ShiberuWord
from pipeline.parse_unihan import parse_unihan
from pipeline.resolve_pronunciations import (
    apply_correction,
    consensus_sample,
    dictionary_tones,
    difference_kind,
    neutral_tone_only,
    parse_corrections,
    resolve_pronunciations,
    taiwan_readings,
    to_tsv,
)

# Real CC-CEDICT lines (2026-12-15 release; long definitions shortened,
# Taiwan pronunciation notes kept as written).
CEDICT_TEXT = """\
一 一 [yi1] /one/
一個 一个 [yi1 ge5] /a; an; one/
下 下 [xia4] /down/
個 个 [ge3] /used in 自個兒|自个儿[zi4 ge3 r5]/
個 个 [ge4] /(classifier used before a noun that has no specific classifier)/
兩 两 [liang3] /two/
合 合 [he2] /to close/
場 场 [chang2] /threshing floor/
場 场 [chang3] /large place used for a specific purpose/
好 好 [hao3] /good/
時 时 [shi2] /(bound form) time; hour; period; season/
示 示 [shi4] /to show/to reveal/
結 结 [jie1] /(of a plant) to produce (fruit or seeds)/Taiwan pr. [jie2]/
結 结 [jie2] /knot/sturdy/bond/to tie/to bind/
結果 结果 [jie1 guo3] /to bear fruit/
結果 结果 [jie2 guo3] /outcome; result; consequence/
顯 显 [xian3] /to make visible/to reveal/
顯示 显示 [xian3 shi4] /to show; to display; to demonstrate/
時間 时间 [shi2 jian1] /(concept of) time/
間 间 [jian1] /between/among/
間 间 [jian4] /gap/to separate/
更 更 [geng1] /to change or replace/
更 更 [geng4] /more/
會 会 [hui4] /can; to have the skill/(bound form) a moment (Taiwan pr. [hui3])/
段 段 [duan4] /paragraph/section/
樹 树 [shu4] /tree/
樹蔭 树荫 [shu4 yin1] /shade of a tree/Taiwan pr. [shu4yin4]/
研 研 [yan2] /to grind/
研究 研究 [yan2 jiu1] /research/
究 究 [jiu1] /after all/to investigate/to study carefully/Taiwan pr. [jiu4]/
綜 综 [zong1] /(bound form) to synthesize; to combine/Taiwan pr. [zong4]/
綜合 综合 [zong1 he2] /comprehensive/
蔭 荫 [yin1] /(bound form) shade (of a tree)/
蔭 荫 [yin4] /shade/
長 长 [chang2] /long/
長 长 [zhang3] /chief/
體 体 [ti1] /used in 體己|体己[ti1 ji5]/Taiwan pr. [ti3]/
體 体 [ti3] /body/
"""
CEDICT = parse_cedict(CEDICT_TEXT)

# Real lines from Unihan_Readings.txt (Unicode 18.0.0).
UNIHAN_TEXT = """\
U+4E00\tkMandarin\tyī
U+4E2A\tkHanyuPinlu\tgè(11693) ge(1891) gě(18)
U+4E2A\tkMandarin\tgè
U+4E24\tkMandarin\tliǎng
U+4F1A\tkMandarin\thuì
U+4F53\tkMandarin\ttǐ
U+573A\tkMandarin\tchǎng
U+597D\tkMandarin\thǎo
U+66F4\tkMandarin\tgèng
U+6BB5\tkMandarin\tduàn
U+7A76\tkMandarin\tjiū
U+7EFC\tkMandarin\tzōng
U+836B\tkMandarin\tyīn
U+957F\tkMandarin\tzhǎng
"""
UNIHAN = parse_unihan(UNIHAN_TEXT)

# Real lines of the 1985 审音表 (Wikisource revision 2550568).
SHENYIN_TEXT = """\
场（一）chǎng<br />
　～合　～所　冷～　捧～<br />
　（二）cháng<br />
　外～　-{zh-hans:圩;zh-hant:墟}-～　～院　一～雨<br />
究 jiū（统读）<br />
结（除“～了个果子”、“开花～果”、“～巴”、“～实”念jiē之外，其他都念jié）<br />
荫 yìn（统读）<br />
　（“树～”、“林～道”应作“树阴”、“林阴道”）<br />
综 zōng<br />
　～合<br />
"""
SHENYIN = parse_shenyin(SHENYIN_TEXT)

# Real Shiberu rows.
SIMPLIFIED: list[ShiberuWord] = [
    {"word": "两个", "rank": 211, "per_million": 490.294},
    {"word": "更好", "rank": 703, "per_million": 158.937},
    {"word": "一场", "rank": 854, "per_million": 130.292},
    {"word": "研究", "rank": 1000, "per_million": 105.0},
    {"word": "一段时间", "rank": 2045, "per_million": 49.0},
    {"word": "长时间", "rank": 2642, "per_million": 39.774},
    {"word": "研究会", "rank": 8414, "per_million": 9.477},
    {"word": "结果显示", "rank": 10074, "per_million": 8.0},
    {"word": "综合体", "rank": 11879, "per_million": 6.062},
    {"word": "树荫下", "rank": 60698, "per_million": 0.602},
]

# Real answers from data/raw/g2pw_readings.json.
G2PW = {
    "两个": ["liang3", "ge5"],
    "更好": ["geng4", "hao3"],
    "一场": ["yi1", "chang2"],
    "一段时间": ["yi2", "duan4", "shi2", "jian1"],
    "长时间": ["chang2", "shi2", "jian1"],
    "研究会": ["yan2", "jiu4", "hui4"],
    "结果显示": ["jie2", "guo3", "xian3", "shi4"],
    "综合体": ["zong4", "he2", "ti3"],
    "树荫下": ["shu4", "yin4", "xia4"],
}

READINGS = dictionary_character_readings(CEDICT)


def step_two_words() -> list[WordRecord]:
    """Steps 1 and 2 on the sample data: records with our own guess."""
    words, _ = match_readings(build_words(SIMPLIFIED, [], CEDICT, []), CEDICT, UNIHAN)
    return words


def resolve(corrections: dict[str, list[str]] | None = None) -> tuple[dict[str, WordRecord], list]:
    """Run step 3 on the sample; records keyed by word, and the review queue, out."""
    settled, queue = resolve_pronunciations(
        step_two_words(), G2PW, SHENYIN, CEDICT, corrections or {}, READINGS, UNIHAN
    )
    return {word["simplified"]: word for word in settled}, queue


def status(word: WordRecord) -> tuple[str, str | None, str]:
    """A record in, (status, source, pinyin) out."""
    return word["pronunciation_status"], word["pronunciation_source"], word["readings"][0]["pinyin"]


# --- helpers ------------------------------------------------------------


def test_taiwan_readings_from_cedict_notes() -> None:
    pairs = taiwan_readings(CEDICT)
    assert pairs["究"] == {("jiu1", "jiu4")}
    assert pairs["会"] == {("hui4", "hui3")}
    assert "研究" not in pairs  # single characters only


def test_dictionary_tones_for_yi_and_bu() -> None:
    assert dictionary_tones("一段时间", ["yi2", "duan4", "shi2", "jian1"]) == ["yi1", "duan4", "shi2", "jian1"]
    assert dictionary_tones("看不到", ["kan4", "bu2", "dao4"]) == ["kan4", "bu4", "dao4"]
    assert dictionary_tones("一场", [None, "chang2"]) == [None, "chang2"]


def test_neutral_tone_only() -> None:
    assert neutral_tone_only(["liang3", "ge4"], ["liang3", "ge5"])
    assert not neutral_tone_only(["zhang3", "shi2"], ["chang2", "shi2"])
    assert not neutral_tone_only(["yi1", "chang3"], ["yi1", "chang2"])


def test_difference_kind() -> None:
    assert difference_kind(["liang3", "ge4"], ["liang3", "ge5"]) == "neutral tone only"
    assert difference_kind(["zhang3", "shi2"], ["chang2", "shi2"]) == "different reading"
    assert difference_kind(["zhang3", "shi2"], [None, "shi2"]) == "g2pW gave no answer"


def test_parse_corrections() -> None:
    text = (
        "# Hand-checked pronunciations.\n"
        "word\tpinyin\tnote\treviewed\n"
        "长时间\tchang2 shi2 jian1\t长 long\t2026-12-16\n"
        "一场\tyi1 chang2 | yi1 chang3\t一场雨 cháng, 一场比赛 chǎng\t2026-12-16\n"
        "T恤衫\tT xu4 shan1\t\t2026-12-16\n"
    )
    assert parse_corrections(text) == {
        "长时间": ["chang2 shi2 jian1"],
        "一场": ["yi1 chang2", "yi1 chang3"],
        "T恤衫": ["T xu4 shan1"],
    }


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("长时间\tchang2 shi2\t\t", "bad pinyin"),  # one syllable short
        ("长时间\tcháng shí jiān\t\t", "bad pinyin"),  # tone marks, not numbers
        ("长时间\tchang2 shi2 jian1\t\t\n长时间\tchang2 shi2 jian1\t\t", "listed twice"),
    ],
)
def test_parse_corrections_rejects(row: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_corrections("word\tpinyin\tnote\treviewed\n" + row + "\n")


def test_parse_corrections_rejects_wrong_header() -> None:
    with pytest.raises(ValueError, match="must start with"):
        parse_corrections("word\tpinyin\n")


# --- resolving real phrases ---------------------------------------------


def test_agreement_is_inferred_consensus() -> None:
    words, _ = resolve()
    assert status(words["更好"]) == ("inferred", "consensus", "geng4 hao3")


def test_yi_tone_change_is_not_a_disagreement() -> None:
    words, queue = resolve()
    assert status(words["一段时间"]) == ("inferred", "consensus", "yi1 duan4 shi2 jian1")
    assert "一段时间" not in [row["word"] for row in queue]


def test_uniform_shenyin_rule_settles_yanjiuhui() -> None:
    # Ours yan2 jiu1 hui4, g2pW jiu4 (Taiwan); 究 jiū（统读）.
    words, queue = resolve()
    assert status(words["研究会"]) == ("inferred", "shenyin-1985", "yan2 jiu1 hui4")
    assert words["研究会"]["readings"][0]["character_readings"] == ["yan2", "jiu1", "hui4"]
    assert "研究会" not in [row["word"] for row in queue]


def test_listed_shenyin_words_are_not_applied_automatically() -> None:
    # 场 cháng is listed for 一场雨, not for every 一场; and 综 only for 综合.
    words, queue = resolve()
    assert status(words["一场"]) == ("unverified", "g2pw", "yi1 chang2")
    assert words["综合体"]["pronunciation_status"] == "unverified"
    assert {"一场", "综合体"} <= {row["word"] for row in queue}


def test_known_taiwan_reading_is_not_preferred() -> None:
    # g2pW zong4 is CC-CEDICT's Taiwan reading of 综 (mainland zong1).
    words, queue = resolve()
    assert status(words["综合体"]) == ("unverified", "dictionary-guess", "zong1 he2 ti3")
    row = next(row for row in queue if row["word"] == "综合体")
    assert row["notes"] == "Taiwan reading avoided: 综 zong4"


def test_outdated_shenyin_reading_goes_to_review() -> None:
    # 荫 yìn（统读） in 1985, but 树荫 is shù yīn today; g2pW says yin4.
    words, queue = resolve()
    assert words["树荫下"]["pronunciation_status"] == "unverified"
    row = next(row for row in queue if row["word"] == "树荫下")
    assert "outdated for 荫" in row["notes"]


def test_disagreement_shows_g2pw_unverified() -> None:
    words, queue = resolve()
    assert status(words["长时间"]) == ("unverified", "g2pw", "chang2 shi2 jian1")
    assert words["长时间"]["readings"][0]["character_readings"] == ["chang2", "shi2", "jian1"]
    row = next(row for row in queue if row["word"] == "长时间")
    assert (row["our_guess"], row["g2pw"], row["difference"]) == (
        "zhang3 shi2 jian1",
        "chang2 shi2 jian1",
        "different reading",
    )


def test_neutral_tone_disagreement_is_labelled() -> None:
    _, queue = resolve()
    row = next(row for row in queue if row["word"] == "两个")
    assert (row["shown"], row["difference"]) == ("liang3 ge5", "neutral tone only")


def test_review_queue_is_most_frequent_first() -> None:
    _, queue = resolve()
    assert [row["word"] for row in queue] == ["两个", "一场", "长时间", "结果显示", "综合体", "树荫下"]


def test_review_queue_sorted_whatever_the_input_order() -> None:
    _, queue = resolve_pronunciations(
        list(reversed(step_two_words())), G2PW, SHENYIN, CEDICT, {}, READINGS, UNIHAN
    )
    assert [row["word"] for row in queue] == ["两个", "一场", "长时间", "结果显示", "综合体", "树荫下"]


def test_rule_entries_are_not_applied_automatically() -> None:
    # 结 is jié except in 结实, 结巴...: a rule with exceptions, not 统读.
    # Our guess took 结果's first CC-CEDICT reading (jie1 guo3, "to bear fruit").
    words, queue = resolve()
    assert words["结果显示"]["pronunciation_status"] == "unverified"
    assert "结果显示" in [row["word"] for row in queue]


def test_dictionary_words_untouched() -> None:
    words, _ = resolve()
    assert status(words["研究"]) == ("dictionary", "cc-cedict", "yan2 jiu1")


def test_missing_g2pw_answer_keeps_our_guess_unverified() -> None:
    settled, queue = resolve_pronunciations(
        step_two_words(), {}, SHENYIN, CEDICT, {}, READINGS, UNIHAN
    )
    henghao = next(word for word in settled if word["simplified"] == "更好")
    assert status(henghao) == ("unverified", "dictionary-guess", "geng4 hao3")
    assert next(row for row in queue if row["word"] == "更好")["difference"] == "g2pW gave no answer"


# --- manual corrections win ---------------------------------------------


def test_correction_wins_and_can_keep_two_readings() -> None:
    words, queue = resolve({"一场": ["yi1 chang2", "yi1 chang3"]})
    assert words["一场"]["pronunciation_status"] == "verified"
    assert words["一场"]["pronunciation_source"] == "manual"
    assert [reading["character_readings"] for reading in words["一场"]["readings"]] == [
        ["yi1", "chang2"],
        ["yi1", "chang3"],
    ]
    assert "一场" not in [row["word"] for row in queue]


def test_correction_overrides_consensus_and_table() -> None:
    words, _ = resolve({"更好": ["geng1 hao3"], "研究会": ["yan2 jiu4 hui4"]})
    assert status(words["更好"]) == ("verified", "manual", "geng1 hao3")
    assert status(words["研究会"]) == ("verified", "manual", "yan2 jiu4 hui4")


def test_correction_of_dictionary_word_keeps_its_definitions() -> None:
    words, _ = resolve({"研究": ["yan2 jiu1"]})
    assert status(words["研究"]) == ("verified", "manual", "yan2 jiu1")
    assert words["研究"]["readings"][0]["definitions"] == ["research"]


def test_apply_correction_new_reading_has_no_definitions() -> None:
    word = step_two_words()[0]  # 两个
    corrected = apply_correction(word, ["liang3 ge4"], READINGS, UNIHAN, taiwan_readings(CEDICT))
    assert corrected["readings"][0]["definitions"] == []
    assert corrected["readings"][0]["character_readings"] == ["liang3", "ge4"]


def test_correction_for_unknown_word_raises() -> None:
    with pytest.raises(ValueError, match="not in the vocabulary"):
        resolve({"不存在": ["bu4 cun2 zai4"]})


# --- random check of inferred phrases ------------------------------------


def test_consensus_sample_is_reproducible_and_banded() -> None:
    words, _ = resolve()
    settled = list(words.values())
    first = consensus_sample(settled, per_band=5)
    assert first == consensus_sample(settled, per_band=5)
    assert {(row["source"], row["band"], row["word"]) for row in first} == {
        ("consensus", "1-5000", "更好"),
        ("consensus", "1-5000", "一段时间"),
        ("shenyin-1985", "5001-20000", "研究会"),
    }


def test_consensus_sample_takes_at_most_per_band() -> None:
    words, _ = resolve()
    assert len(consensus_sample(list(words.values()), per_band=1)) == 2


def test_consensus_sample_same_pick_every_time() -> None:
    # Two consensus phrases in the top band, one picked: always the same one.
    settled = list(resolve()[0].values())
    picks = {consensus_sample(settled, per_band=1)[0]["word"] for _ in range(30)}
    assert picks == {"更好"}


# --- files --------------------------------------------------------------


def test_parse_corrections_rejects_wrong_column_count() -> None:
    with pytest.raises(ValueError, match="4 tab-separated columns"):
        parse_corrections("word\tpinyin\tnote\treviewed\n长时间\tchang2 shi2 jian1\n")


def test_to_tsv() -> None:
    rows = [{"rank": 211, "word": "两个", "notes": ""}, {"rank": None, "word": "一", "notes": "x"}]
    assert to_tsv("# intro\n", rows, ["rank", "word", "notes"]) == (
        "# intro\nrank\tword\tnotes\n211\t两个\t\n\t一\tx\n"
    )


def write_raw_files(raw_dir: Path) -> None:
    """The sample sources, saved under the file names main() reads."""
    raw_dir.mkdir()
    (raw_dir / "cedict_ts.u8").write_text(CEDICT_TEXT, "utf-8")
    (raw_dir / "unihan_readings.txt").write_text(UNIHAN_TEXT, "utf-8")
    (raw_dir / "shenyin_1985.txt").write_text(SHENYIN_TEXT, "utf-8")
    (raw_dir / "g2pw_readings.json").write_text(json.dumps({"readings": G2PW}), "utf-8")


def test_main_writes_review_files_and_never_touches_corrections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_raw_files(tmp_path / "raw")
    monkeypatch.setattr(
        resolver, "load_words", lambda raw_dir: build_words(SIMPLIFIED, [], CEDICT, [])
    )
    corrections = tmp_path / "pronunciations.tsv"
    corrections.write_text(
        "# checked by hand\nword\tpinyin\tnote\treviewed\n长时间\tchang2 shi2 jian1\t长 long\t2026-12-16\n",
        "utf-8",
    )
    learning = tmp_path / "fragments.tsv"
    learning.write_text(
        "word\trank\tkind\tvalid\tuse\tstandard_form\twhy\n"
        "一场\t854\tcontext reading\tyes\tcontextual\t\tclassifier 场: cháng for events, chǎng for matches\n",
        "utf-8",
    )
    before = corrections.read_bytes()
    assert resolver.main(tmp_path / "raw", corrections, tmp_path / "review", learning) == 0
    assert corrections.read_bytes() == before
    queue = (tmp_path / "review" / "pronunciation_queue.tsv").read_text("utf-8")
    assert "rank\tword\tshown\tour_guess\tg2pw\tdifference\tnotes\n211\t两个\tliang3 ge5" in queue
    assert "长时间" not in queue  # settled by hand
    sample = (tmp_path / "review" / "inferred_sample.tsv").read_text("utf-8")
    assert "band\trank\tword\tpinyin\tsource\n" in sample


# --- regressions from the 2026-12-16 audit -------------------------------
# Each test failed before its fix. Real CC-CEDICT lines (long definitions
# shortened, Taiwan notes kept as written), real Unihan and 审音表 lines,
# real Shiberu ranks and real g2pW answers.

AUDIT_CEDICT_TEXT = """\
時 时 [shi2] /(bound form) time; hour; period; season/
內 内 [nei4] /inside/inner/internal/within/interior/
應 应 [Ying1] /surname Ying/Taiwan pr. [Ying4]/
應 应 [ying1] /to agree (to do sth)/should/ought to/must/(legal) shall/
應 应 [ying4] /to answer/to respond/to comply with/to deal or cope with/
親 亲 [qin1] /parent/one's own (flesh and blood)/relative/
親 亲 [qing4] /parents-in-law of one's offspring/
親戚 亲戚 [qin1 qi5] /a relative (i.e. family relation)/
戚 戚 [Qi1] /surname Qi/
戚 戚 [qi1] /(bound form) relatives; kin/(bound form) grief; sorrow/(old) battle-axe/
家 家 [jia1] /home/family/
累 累 [lei2] /used in 累累[lei2 lei2]/
累 累 [lei3] /to accumulate/to involve or implicate (Taiwan pr. [lei4])/continuous/repeated/
累 累 [lei4] /tired/weary/to strain/to wear out/to work hard/
長 长 [chang2] /long/
長 长 [zhang3] /chief/
堤 堤 [di1] /dike/Taiwan pr. [ti2]/
小 小 [xiao3] /small/tiny/few/young/
作 作 [zuo1] /(bound form) worker/(bound form) workshop/
作 作 [zuo4] /to do; to engage in/
作坊 作坊 [zuo1 fang5] /workshop (of artisan)/
坊 坊 [Fang1] /surname Fang/
坊 坊 [fang1] /lane (usually as part of a street name)/memorial archway/
坊 坊 [fang2] /workshop/mill/Taiwan pr. [fang1]/
這 这 [zhe4] /(pronoun) this; these/
這 这 [zhei4] /(coll.) this/
行 行 [hang2] /(bound form) row; line/(bound form) line of business; trade; profession/
行 行 [heng2] /used in 道行[dao4 heng2]/
行 行 [xing2] /(bound form) to walk; to go; to travel/behavior; conduct (Taiwan pr. [xing4])/
言 言 [yan2] /words/speech/to say/to talk/
言行 言行 [yan2 xing2] /words and actions/what one says and what one does/
舉 举 [ju3] /to lift/to hold up/
止 止 [zhi3] /to stop/to prohibit/until/only/
舉止 举止 [ju3 zhi3] /bearing/manner/mien/
"""
AUDIT_CEDICT = parse_cedict(AUDIT_CEDICT_TEXT)
AUDIT_UNIHAN = parse_unihan("""\
U+65F6\tkMandarin\tshí
U+4E3E\tkMandarin\tjǔ
U+4EB2\tkMandarin\tqīn
U+4F5C\tkMandarin\tzuò
U+5185\tkMandarin\tnèi
U+574A\tkHanyuPinlu\tfang(11)
U+574A\tkMandarin\tfāng
U+5824\tkMandarin\tdī tí
U+5BB6\tkMandarin\tjiā
U+5C0F\tkMandarin\txiǎo
U+5E94\tkMandarin\tyīng
U+621A\tkMandarin\tqī
U+6B62\tkMandarin\tzhǐ
U+7D2F\tkMandarin\tlèi
U+884C\tkHanyuPinlu\txíng(2943) háng(218)
U+884C\tkMandarin\txíng
U+8A00\tkMandarin\tyán
U+8FD9\tkMandarin\tzhè
U+957F\tkMandarin\tzhǎng
""")
AUDIT_SHENYIN = parse_shenyin("戚 qī（统读）<br />\n")
AUDIT_WORDS: list[ShiberuWord] = [
    {"word": "时应", "rank": 16368, "per_million": 3.99},
    {"word": "这行", "rank": 21554, "per_million": 2.751},
    {"word": "小作坊", "rank": 31228, "per_million": 1.65},
    {"word": "内应", "rank": 34239, "per_million": 1.445},
    {"word": "言行举止", "rank": 44645, "per_million": 0.979},
    {"word": "亲戚家", "rank": 55972, "per_million": 0.687},
    {"word": "长堤", "rank": 74608, "per_million": 0.427},
]
AUDIT_G2PW = {
    "时应": ["shi2", "ying4"],
    "这行": ["zhe4", "hang2"],
    "小作坊": ["xiao3", "zuo4", "fang1"],
    "内应": ["nei4", "ying4"],
    "亲戚家": ["qin1", "qi1", "jia1"],
    "长堤": ["chang2", "ti2"],
}
AUDIT_READINGS = dictionary_character_readings(AUDIT_CEDICT)


def resolve_audit(
    corrections: dict[str, list[str]] | None = None, learning: str = ""
) -> tuple[dict[str, WordRecord], list]:
    """Steps 1-3 on the audit sample, with learning-use rows (fragments.tsv lines) applied;
    records keyed by word, and the review queue, out."""
    words, _ = match_readings(build_words(AUDIT_WORDS, [], AUDIT_CEDICT, []), AUDIT_CEDICT, AUDIT_UNIHAN)
    words = apply_learning_uses(
        words, parse_learning_uses("word\trank\tkind\tvalid\tuse\tstandard_form\twhy\n" + learning)
    )
    settled, queue = resolve_pronunciations(
        words, AUDIT_G2PW, AUDIT_SHENYIN, AUDIT_CEDICT, corrections or {}, AUDIT_READINGS, AUDIT_UNIHAN
    )
    return {word["simplified"]: word for word in settled}, queue


def test_surname_taiwan_notes_are_ignored() -> None:
    # Only the surname 应 [Ying1] has a Taiwan note; 应 'should' [ying1] has none.
    pairs = taiwan_readings(AUDIT_CEDICT)
    assert "应" not in pairs
    assert pairs["累"] == {("lei3", "lei4")}


def test_surname_note_does_not_keep_the_wrong_reading() -> None:
    # 内应 'insider' is nèi yìng. The surname note used to keep our yīng.
    words, queue = resolve_audit()
    assert status(words["内应"]) == ("unverified", "g2pw", "nei4 ying4")
    assert next(row for row in queue if row["word"] == "内应")["notes"] == ""


def test_taiwan_reading_that_is_also_mainland_is_not_avoided() -> None:
    # 结 jié is Taiwan for 结 jiē 'bear fruit', but also mainland 结 'knot; result'.
    # 结果显示 'results show' is jié guǒ, as g2pW says.
    words, queue = resolve()
    assert status(words["结果显示"]) == ("unverified", "g2pw", "jie2 guo3 xian3 shi4")
    assert next(row for row in queue if row["word"] == "结果显示")["notes"] == ""


def test_shenyin_table_never_decides_neutral_tone() -> None:
    # 戚 qī（统读）, but 亲戚 is qīn qi (CC-CEDICT qin1 qi5); g2pW says qi1.
    words, queue = resolve_audit()
    assert words["亲戚家"]["pronunciation_source"] != "shenyin-1985"
    row = next(row for row in queue if row["word"] == "亲戚家")
    assert (row["our_guess"], row["difference"]) == ("qin1 qi5 jia1", "neutral tone only")


def test_dictionary_tones_keeps_a_neutral_bu() -> None:
    # Only tone changes are undone; CC-CEDICT writes 来不及 lai2 bu5 ji2.
    assert dictionary_tones("来不及", ["lai2", "bu5", "ji2"]) == ["lai2", "bu5", "ji2"]
    assert dictionary_tones("一会儿", ["yi4", "hui4", "er2"])[0] == "yi1"


def test_taiwan_reading_is_filed_under_its_mainland_reading() -> None:
    # 堤 [di1] /dike/Taiwan pr. [ti2]/: 长堤 tí belongs on 堤 dī's page.
    words, _ = resolve_audit({"长堤": ["chang2 di1", "chang2 ti2"]})
    assert [reading["character_readings"] for reading in words["长堤"]["readings"]] == [
        ["chang2", "di1"],
        ["chang2", "di1"],
    ]


def test_hang_and_xing_readings_of_xing() -> None:
    # 这行 'this line of work' zhè háng; 'this works' zhè xíng. 言行 xìng is
    # Taiwan for the 'conduct' sense, filed under xíng.
    words, queue = resolve_audit(
        {"这行": ["zhe4 hang2", "zhe4 xing2"], "言行举止": ["yan2 xing2 ju3 zhi3", "yan2 xing4 ju3 zhi3"]}
    )
    assert [reading["character_readings"][1] for reading in words["这行"]["readings"]] == ["hang2", "xing2"]
    assert [reading["character_readings"][1] for reading in words["言行举止"]["readings"]] == ["xing2", "xing2"]
    assert "这行" not in [row["word"] for row in queue]


def test_unmapped_readings_are_reported() -> None:
    # 作坊 is zuo1 fang5; fang5 could be 坊 fang1 or fang2, and Unihan can't tell.
    words, _ = resolve_audit({"小作坊": ["xiao3 zuo1 fang5"], "长堤": ["chang2 di1"]})
    assert resolver.unmapped_readings(list(words.values())) == ["小作坊 xiao3 zuo1 fang5: 坊 fang5"]


def test_correction_with_a_typo_raises() -> None:
    with pytest.raises(ValueError, match="no source gives"):
        resolve_audit({"长堤": ["chagn2 di1"]})


def test_excluded_phrase_is_not_queued() -> None:
    # 时应 is a piece of …时 + 应该…; nobody needs to review its reading.
    _, queue = resolve_audit()
    assert "时应" in [row["word"] for row in queue]
    words, queue = resolve_audit(
        learning="时应\t16368\tsegmentation error\tno\texcluded\t\tcut across a word boundary around 应\n"
    )
    assert "时应" not in [row["word"] for row in queue]
    assert words["时应"]["learning_use"] == "excluded"


# --- corrections of dictionary words keep their meanings ---------------------


def test_correction_with_another_tone_keeps_definitions() -> None:
    # 研究 [yan2 jiu1] /research/; Taiwan says yán jiù. Both readings mean "research".
    words, _ = resolve({"研究": ["yan2 jiu1", "yan2 jiu4"]})
    assert [(reading["pinyin"], reading["definitions"]) for reading in words["研究"]["readings"]] == [
        ("yan2 jiu1", ["research"]),
        ("yan2 jiu4", ["research"]),
    ]


def test_correction_that_drops_a_dictionary_reading_raises() -> None:
    # 长 is cháng 'long' and zhǎng 'chief'; listing only cháng would lose 'chief'.
    long = build_words([{"word": "长", "rank": 342, "per_million": 291.353}], [], CEDICT, [])[0]
    with pytest.raises(ValueError, match="drops CC-CEDICT readings"):
        apply_correction(long, ["chang2"], READINGS, UNIHAN, taiwan_readings(CEDICT))
    kept = apply_correction(long, ["chang2", "zhang3"], READINGS, UNIHAN, taiwan_readings(CEDICT))
    assert [reading["definitions"] for reading in kept["readings"]] == [["long"], ["chief"]]


def test_correction_reorders_dictionary_readings_keeping_meanings_and_spelling() -> None:
    """CC-CEDICT lists 东西 'east and west' before 'thing', and 孙子 'Sun Tzu' before
    'grandson'. Putting the everyday reading first keeps every reading's own
    definitions, and the name keeps CC-CEDICT's capital (Sun1 zi3)."""
    cedict = parse_cedict(
        "東 东 [dong1] /east/\n西 西 [xi1] /west/\n孫 孙 [sun1] /grandson/\n子 子 [zi3] /son/\n"
        "東西 东西 [dong1 xi1] /east and west/\n東西 东西 [dong1 xi5] /thing/stuff/person/\n"
        "孫子 孙子 [Sun1 zi3] /Sun Tzu/\n孫子 孙子 [sun1 zi5] /grandson/son's son/\n"
    )
    words = build_words(
        [{"word": "东西", "rank": 153, "per_million": 666.985}, {"word": "孙子", "rank": 4572, "per_million": 15.0}],
        [], cedict, [],
    )
    readings = dictionary_character_readings(cedict)
    things, grandson = (apply_correction(word, pinyins, readings, {}, taiwan_readings(cedict))
                        for word, pinyins in zip(words, (["dong1 xi5", "dong1 xi1"], ["sun1 zi5", "sun1 zi3"])))
    assert [(reading["pinyin"], reading["definitions"]) for reading in things["readings"]] == [
        ("dong1 xi5", ["thing", "stuff", "person"]),
        ("dong1 xi1", ["east and west"]),
    ]
    assert [(reading["pinyin"], reading["definitions"]) for reading in grandson["readings"]] == [
        ("sun1 zi5", ["grandson", "son's son"]),
        ("Sun1 zi3", ["Sun Tzu"]),
    ]
    assert grandson["readings"][1]["character_readings"] == ["sun1", "zi3"]


def test_taiwan_readings_spell_u_umlaut() -> None:
    # CC-CEDICT writes ü as u: inside definitions; g2pW writes nüe4.
    line = "謔 谑 [xue4] /joy/to joke/to banter/to tease/to mock/Taiwan pr. [nu:e4]/\n"
    assert taiwan_readings(parse_cedict(line)) == {"谑": {("xue4", "nüe4")}}


def test_correction_keeps_every_entry_of_a_reading() -> None:
    """Real CC-CEDICT lines: 佛 has three fu2 entries (佛, 彿, 髴). Putting Fo2
    "Buddha" first must keep all three, not just the last one read."""
    cedict = parse_cedict(
        "佛 佛 [Fo2] /Buddha; Buddhism (abbr. for 佛陀[Fo2 tuo2])/\n"
        "佛 佛 [fu2] /used in 仿佛[fang3 fu2]/\n"
        "彿 佛 [fu2] /used in 彷彿|仿佛[fang3 fu2]/\n"
        "髴 佛 [fu2] /(female) head ornament/variant of 彿|佛[fu2]/\n"
    )
    word = build_words([{"word": "佛", "rank": 4400, "per_million": 20.0}], [], cedict, [])[0]
    corrected = apply_correction(word, ["fo2", "fu2"], dictionary_character_readings(cedict), {}, taiwan_readings(cedict))
    assert [(reading["pinyin"], reading["traditional"]) for reading in corrected["readings"]] == [
        ("Fo2", "佛"),
        ("fu2", "佛"),
        ("fu2", "彿"),
        ("fu2", "髴"),
    ]
