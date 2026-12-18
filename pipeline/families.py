"""Sound families: characters that share a sound component (roadmap Phase 4a).

Most characters are built from a meaning part and a sound part. 请, 清, 情,
晴, 精 and 睛 all contain 青 qīng, and four of them are still read qing in
some tone. A learner who knows 青 or 清 can guess most of 请's sound. The
link has worn away in others: 地 dì and 池 chí contain 也 yě, which tells
the learner nothing about their sound today.

Input: Make Me a Hanzi's etymology (hanzi_components.json): for a
"pictophonetic" character, the component that gives its sound. The
component's readings come from characters.json; a component the export has
no reading for (佥, 隹) has no family here.

Each taught reading is labelled by how close it is to the component's
nearest reading:

  same    same syllable and tone        清 qing1 for 青 qing1
  tone    same syllable, other tone     请 qing3, 们 men5 for 门 men2
  rhyme   same final, other initial     精 jing1 for 青 qing1
  none    anything else                 地 di4 for 也 ye3

A family is reliable when it has at least two members and at least half of
them are labelled same or tone, each member judged by its first-taught
reading. A reading labelled same or tone always gets a hint (认 rèn from
人 rén); a rhyme only in a reliable family, where it is one more case of a
link that mostly holds. The 也 family gets none. The thresholds are engineering
targets, checked by the sample review (docs/learning-design.md).
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

from pipeline.pinyin import number_to_tone_marks

Match = Literal["same", "tone", "rhyme", "none"]
USEFUL: tuple[Match, ...] = ("same", "tone", "rhyme")
STRONG: tuple[Match, ...] = ("same", "tone")
MATCH_ORDER: dict[Match, int] = {"same": 0, "tone": 1, "rhyme": 2, "none": 3}
RELIABLE_SHARE = 0.5
MIN_MEMBERS = 2

# Longest first, so "zh" is found before "z".
INITIALS = ("zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h", "j", "q", "x", "r", "z", "c", "s", "y", "w")


class Sibling(TypedDict):
    character: str
    pinyin: str
    display: str
    match: Match
    lesson: int


class SoundHint(TypedDict):
    component: str
    component_pinyin: str
    component_display: str
    match: Match
    siblings: list[Sibling]


# Spellings that abbreviate a final: liu is l + iou, gui is g + uei, lun is l + uen.
FULL_FINALS = {"iu": "iou", "ui": "uei", "un": "uen"}


def split_syllable(syllable: str) -> tuple[str, str, str]:
    """A tone-number syllable in ('qing3', 'ye3', 'lu:4', 'er2'); (initial,
    final, tone) out ('q', 'ing', '3'; '', 'ie', '3'), lower case, ü spelled
    'v'. y and w are spelling, not initials: ye is the final ie, wen is uen,
    yu is ü. The i of zhi, chi, shi, ri, zi, ci and si is another vowel,
    spelled '-i'. A syllable without a tone digit takes tone '5'."""
    lower = syllable.lower().replace("u:", "v").replace("ü", "v")
    tone = lower[-1] if lower and lower[-1].isdigit() else "5"
    letters = lower[:-1] if lower and lower[-1].isdigit() else lower
    initial, final = "", letters
    for candidate in INITIALS:
        if letters.startswith(candidate) and len(letters) > len(candidate):
            initial, final = candidate, letters[len(candidate) :]
            break
    if initial in ("j", "q", "x", "y") and final.startswith("u"):
        final = "v" + final[1:]  # ju, qu, xu, yu are ü
    if initial == "y":
        initial, final = "", final if final.startswith(("i", "v")) else "i" + final
    elif initial == "w":
        initial, final = "", final if final.startswith("u") else "u" + final
    if final == "i" and initial in ("zh", "ch", "sh", "r", "z", "c", "s"):
        final = "-i"  # the vowel of zhi and si, not the i of ji
    return initial, FULL_FINALS.get(final, final), tone


def match_one(pinyin: str, other: str) -> Match:
    """Two tone-number syllables in; how close they are out."""
    initial, final, tone = split_syllable(pinyin)
    other_initial, other_final, other_tone = split_syllable(other)
    if (initial, final) == (other_initial, other_final):
        return "same" if tone == other_tone else "tone"
    return "rhyme" if final == other_final else "none"


def closest(pinyin: str, component_readings: list[str]) -> tuple[Match, str]:
    """A reading and the component's readings (in order) in; the closest
    match and the component reading it is to out (the first on a tie)."""
    return min(((match_one(pinyin, reading), reading) for reading in component_readings), key=lambda pair: MATCH_ORDER[pair[0]])


def sound_match(pinyin: str, component_readings: list[str]) -> Match:
    """A reading and the component's readings in; the closest match out."""
    return closest(pinyin, component_readings)[0]


def sound_component(component_record: dict[str, Any] | None) -> str | None:
    """A hanzi_components.json record in; its sound component out, or None
    unless the phonetic is visible in the simplified decomposition."""
    etymology = (component_record or {}).get("etymology") or {}
    phonetic = etymology.get("phonetic")
    # "Has" is a claim about the displayed form. 標 contained 票, but 标 shows 示.
    decomposition = (component_record or {}).get("decomposition") or ""
    if etymology.get("type") == "pictophonetic" and phonetic and phonetic in decomposition:
        return phonetic
    return None


def first_lessons(lesson_characters: list[dict[str, Any]]) -> dict[str, tuple[str, int]]:
    """The app's character records in; each character's first-taught
    (reading, lesson) out."""
    first: dict[str, tuple[str, int]] = {}
    for record in lesson_characters:
        taught = [(reading["lesson"], reading["pinyin"]) for reading in record["readings"] if reading["lesson"] is not None]
        if taught:
            lesson, pinyin = min(taught)
            first[record["simplified"]] = (pinyin, lesson)
    return first


def families(
    lesson_characters: list[dict[str, Any]],
    components: dict[str, dict[str, Any]],
    characters: dict[str, dict[str, Any]],
) -> dict[str, list[str]]:
    """The app's character records, hanzi_components.json and characters.json
    (both keyed by simplified form) in; each sound component with a known
    reading out, with the taught characters that use it in teaching order."""
    first = first_lessons(lesson_characters)
    members: dict[str, list[str]] = {}
    for character in sorted(first, key=lambda each: first[each][1]):
        component = sound_component(components.get(character))
        if component and component != character and component in characters and component_readings(component, characters):
            members.setdefault(component, []).append(character)
    return members


def component_readings(component: str, characters: dict[str, dict[str, Any]]) -> list[str]:
    # A variant spelling or a reading known only from names is a poor predictor.
    # 甬 tǒng also names an old dry measure, so a variant-only filter misses it.
    result = []
    for reading in characters[component]["readings"]:
        pinyin = reading["pinyin"]
        if (component, pinyin) in {("甬", "tong3"), ("氏", "zhi1"), ("台", "tai1"), ("约", "yao1"), ("令", "ling3")}:
            continue
        if "definitions" in reading and not any(
            "variant of" not in d and not d.startswith(("see ", "used in place names"))
            for d in reading["definitions"]
        ):
            continue
        result.append(pinyin)
    return result


def is_reliable(component: str, members: list[str], first: dict[str, tuple[str, int]], characters: dict[str, dict[str, Any]]) -> bool:
    """Whether a family's sound link holds for at least half its members."""
    if len(members) < MIN_MEMBERS:
        return False
    readings = component_readings(component, characters)
    strong = sum(sound_match(first[member][0], readings) in STRONG for member in members)
    return strong / len(members) >= RELIABLE_SHARE


def sound_hints(
    lesson_characters: list[dict[str, Any]],
    components: dict[str, dict[str, Any]],
    characters: dict[str, dict[str, Any]],
) -> dict[tuple[str, str], SoundHint]:
    """The app's character records, hanzi_components.json and characters.json
    in; a hint for each taught (character, reading) whose sound is linked to
    its component's (see the module docstring). Siblings are the family's
    other taught readings with a useful link to the component reading the
    hint shows, labelled against that reading, in teaching order; the app
    shows those already introduced."""
    first = first_lessons(lesson_characters)
    by_character = {record["simplified"]: record for record in lesson_characters}
    hints: dict[tuple[str, str], SoundHint] = {}
    for component, members in families(lesson_characters, components, characters).items():
        useful = USEFUL if is_reliable(component, members, first, characters) else STRONG
        readings = component_readings(component, characters)
        linked: list[Sibling] = []
        for member in members:
            for reading in by_character[member]["readings"]:
                match = sound_match(reading["pinyin"], readings)
                if reading["lesson"] is not None and match in useful:
                    linked.append(
                        {
                            "character": member,
                            "pinyin": reading["pinyin"],
                            "display": number_to_tone_marks(reading["pinyin"]),
                            "match": match,
                            "lesson": reading["lesson"],
                        }
                    )
        linked.sort(key=lambda sibling: sibling["lesson"])
        for sibling in linked:
            nearest = closest(sibling["pinyin"], readings)[1]
            # Siblings must share the link with the reading shown: a clue for
            # 惹 shows 若 rě, so 诺 nuò, linked through 若 ruò, is not one.
            compatible: list[Sibling] = []
            for other in linked:
                match = match_one(other["pinyin"], nearest)
                if other["character"] != sibling["character"] and match in useful:
                    compatible.append({**other, "match": match})
            hints[(sibling["character"], sibling["pinyin"])] = {
                "component": component,
                "component_pinyin": nearest,
                "component_display": number_to_tone_marks(nearest),
                "match": sibling["match"],
                "siblings": compatible,
            }
    return hints
