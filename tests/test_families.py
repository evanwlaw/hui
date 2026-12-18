"""Sound families (pipeline/families.py), on real characters.

Component records are copied from Make Me a Hanzi; readings are CC-CEDICT's.
"""

from typing import Any

from pipeline.families import families, is_reliable, first_lessons, match_one, sound_hints, split_syllable


def component(simplified: str, phonetic: str | None) -> dict[str, Any]:
    etymology = {"type": "pictophonetic", "phonetic": phonetic, "semantic": None, "hint": None} if phonetic else None
    return {"simplified": simplified, "decomposition": phonetic, "radical": None, "etymology": etymology}


def character(simplified: str, *readings: str) -> dict[str, Any]:
    return {"simplified": simplified, "readings": [{"pinyin": pinyin} for pinyin in readings]}


def taught(simplified: str, *readings: tuple[str, int]) -> dict[str, Any]:
    return {
        "simplified": simplified,
        "traditional": [simplified],
        "readings": [{"pinyin": pinyin, "display": pinyin, "meaning": "", "lesson": lesson} for pinyin, lesson in readings],
    }


COMPONENTS = {
    record["simplified"]: record
    for record in [
        component("请", "青"),
        component("清", "青"),
        component("情", "青"),
        component("精", "青"),
        component("猜", "青"),
        component("们", "门"),
        component("问", "门"),
        component("地", "也"),
        component("池", "也"),
        component("他", None),  # ideographic in Make Me a Hanzi
        component("她", None),
        component("认", "人"),
        component("剑", "佥"),  # 佥 has no reading in the export
    ]
}
CHARACTERS = {
    record["simplified"]: record
    for record in [
        character("青", "qing1"),
        character("门", "men2"),
        character("也", "ye3"),
        character("人", "ren2"),
    ]
}
LESSONS = [
    taught("们", ("men5", 20)),
    taught("他", ("ta1", 13)),
    taught("她", ("ta1", 22)),
    taught("地", ("de5", 40), ("di4", 60)),
    taught("情", ("qing2", 152)),
    taught("请", ("qing3", 200)),
    taught("问", ("wen4", 100)),
    taught("精", ("jing1", 375)),
    taught("清", ("qing1", 447)),
    taught("猜", ("cai1", 900)),
    taught("池", ("chi2", 1200)),
    taught("认", ("ren4", 90)),
    taught("剑", ("jian4", 1300)),
]


def test_split_syllable_treats_y_and_w_as_spelling():
    assert split_syllable("qing3") == ("q", "ing", "3")
    assert split_syllable("ye3") == ("", "ie", "3")
    assert split_syllable("wen2") == ("", "uen", "2")
    assert split_syllable("lu:4") == ("l", "v", "4")
    assert split_syllable("ju2") == ("j", "v", "2")
    assert split_syllable("liu2") == ("l", "iou", "2")
    assert split_syllable("men5") == ("m", "en", "5")


def test_match_one_labels_closeness():
    assert match_one("qing1", "qing1") == "same"
    assert match_one("qing3", "qing1") == "tone"
    assert match_one("men5", "men2") == "tone"  # neutral tone is another tone
    assert match_one("jing1", "qing1") == "rhyme"
    assert match_one("di4", "ye3") == "none"
    assert match_one("de5", "ye3") == "none"  # ye is the final ie, not e
    assert match_one("wen4", "men2") == "none"  # wen is uen
    assert match_one("shi2", "zhi3") == "rhyme"
    assert match_one("ji1", "zhi3") == "none"  # the i of zhi is another vowel


def test_families_group_taught_characters_by_sound_component_in_teaching_order():
    found = families(LESSONS, COMPONENTS, CHARACTERS)
    assert found["青"] == ["情", "请", "精", "清", "猜"]
    assert found["也"] == ["地", "池"]
    assert "佥" not in found  # no reading for the component
    assert all("他" not in members and "她" not in members for members in found.values())


def test_reliability_needs_half_the_members_to_share_the_syllable():
    found = families(LESSONS, COMPONENTS, CHARACTERS)
    first = first_lessons(LESSONS)
    assert is_reliable("青", found["青"], first, CHARACTERS)  # 情 请 清 of 5
    assert not is_reliable("也", found["也"], first, CHARACTERS)
    assert not is_reliable("人", found["人"], first, CHARACTERS)  # one member


def test_hints_for_linked_readings_only():
    hints = sound_hints(LESSONS, COMPONENTS, CHARACTERS)
    请 = hints[("请", "qing3")]
    assert (请["component"], 请["component_pinyin"], 请["component_display"], 请["match"]) == ("青", "qing1", "qīng", "tone")
    assert [sibling["character"] for sibling in 请["siblings"]] == ["情", "精", "清"]  # not 猜 cāi
    assert hints[("精", "jing1")]["match"] == "rhyme"  # a rhyme, in a reliable family
    assert ("猜", "cai1") not in hints
    # A same-syllable link stands on its own, even in a family of one.
    assert hints[("们", "men5")]["match"] == "tone"
    assert hints[("认", "ren4")]["component_pinyin"] == "ren2"
    # No useful link: 也 gives 地 and 池 no hint, whichever reading.
    assert not any(key[0] in "地池" for key in hints)
    assert ("问", "wen4") not in hints  # wen is not a rhyme of men


def test_siblings_match_the_component_reading_the_clue_shows():
    # 若 has two readings. 惹 rě matches rě; 偌 ruò and 诺 nuò match ruò. A
    # clue for 惹 shows 若 rě, so 诺 nuò cannot be offered as a sibling.
    components = {record["simplified"]: record for record in [component("惹", "若"), component("偌", "若"), component("诺", "若")]}
    characters = {"若": character("若", "ruo4", "re3")}
    lessons = [taught("诺", ("nuo4", 300)), taught("惹", ("re3", 900)), taught("偌", ("ruo4", 1500))]
    hints = sound_hints(lessons, components, characters)
    re = hints[("惹", "re3")]
    assert re["component_pinyin"] == "re3"
    assert [sibling["character"] for sibling in re["siblings"]] == []
    ruo = hints[("偌", "ruo4")]
    assert [(sibling["character"], sibling["match"]) for sibling in ruo["siblings"]] == [("诺", "rhyme")]
    # Every sibling's label holds against the reading shown.
    for hint in hints.values():
        for sibling in hint["siblings"]:
            assert match_one(sibling["pinyin"], hint["component_pinyin"]) == sibling["match"]


def test_hidden_phonetics_cannot_supply_clues_or_siblings():
    for glyph, phonetic, decomposition in [
        ("标", "票", "⿰木示"), ("商", "章", "⿱⿱亠丷冏"), ("苏", "稣", "⿱艹办"),
        ("爷", "耶", "⿱父卩"), ("盘", "般", "⿱舟皿"),
    ]:
        records = {glyph: {**component(glyph, phonetic), "decomposition": decomposition}}
        assert not families([taught(glyph, ("biao1", 1))], records, {phonetic: character(phonetic, "piao4")})


def test_obscure_component_readings_are_excluded_before_matching():
    for glyph, phonetic, syllable, rare, definitions in [
        ("通", "甬", "tong1", "tong3", ["variant of 桶", "dry measure"]),
        ("狗", "句", "gou3", "gou1", ["variant of 勾[gou1]"]),
        ("输", "俞", "shu1", "shu4", ["variant of 腧[shu4]"]),
        ("欲", "谷", "yu4", "yu4", []),
    ]:
        records = {phonetic: {"readings": [{"pinyin": rare, "definitions": definitions}]}}
        assert not sound_hints([taught(glyph, (syllable, 1))], {glyph: component(glyph, phonetic)}, records)
