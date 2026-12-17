"""The browser app's data: lessons and the records they use, from the export.

Reads the export written by `python -m pipeline.build` (words.json and
characters.json) and curation/meanings.tsv, and writes to one folder
(data/build/mvp by default):

  lessons.json            one record per lesson, in teaching order
  lesson_words.json       every word a lesson uses: anchor, unlocked word or
                          "you say it in" example
  lesson_characters.json  every taught character, with all its readings
  mvp_info.json           settings, counts, the dependency check, input and
                          output hashes

How lessons are built (docs/learning-design.md): go through the eligible words
in frequency order. A word with a character reading not yet taught becomes a
lesson that teaches those readings; a word with none is unlocked by the lesson
that taught the last reading it needs. Readings are specific: 不了 (bu4 le5)
needs 了 le5, which lesson 2 teaches; 了解 needs 了 liao3, taught later.

The export is not changed: words.json keeps every word, including those this
step leaves out (g2pW-dependent words with the default setting).

Run: python -m pipeline.mvp [--input DIR] [--output DIR] [--include-g2pw] [--top N]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, TypedDict

from pipeline.build import CHANGED_TONES, OUTPUT_DIR, code_hash, sha256, to_json, write_outputs
from pipeline.pinyin import display_pinyin, number_to_tone_marks
from pipeline.resolve_pronunciations import REPOSITORY

MEANINGS_PATH = REPOSITORY / "curation" / "meanings.tsv"
MVP_DIR = OUTPUT_DIR / "mvp"
MEANINGS_HEADER = ["word", "pinyin", "meaning", "source"]
SAY_IT_IN_COUNT = 3
SAY_IT_IN_LENGTHS = (2, 3)


@dataclass(frozen=True)
class Settings:
    """What the app's data covers: words ranked 1..top, and whether words whose
    pronunciation depends on g2pW are left out."""

    top: int = 5_000
    exclude_g2pw: bool = True


Pair = tuple[str, str]  # (character, its reading in a word): ("行", "hang2")


class NewReading(TypedDict):
    character: str
    pinyin: str


class SayItIn(TypedDict):
    character: str
    pinyin: str
    words: list[str]


class Lesson(TypedDict):
    number: int
    word: str
    pinyin: str
    new: list[NewReading]
    say_it_in: list[SayItIn]
    unlocks: list[str]


class Entry(TypedDict):
    pinyin: str
    display: str
    traditional: str
    definitions: list[str]
    proper_name: bool
    is_surname: bool


class LessonWord(TypedDict):
    simplified: str
    traditional: str
    pinyin: str
    display: str
    meaning: str
    character_readings: list[str]
    frequency_rank: int | None
    depends_on_g2pw: bool
    audio: str
    entries: list[Entry]


class CharacterReadingRecord(TypedDict):
    pinyin: str
    display: str
    meaning: str
    lesson: int | None


class LessonCharacter(TypedDict):
    simplified: str
    traditional: list[str]
    readings: list[CharacterReadingRecord]


# --- meanings -----------------------------------------------------------


def parse_meanings(text: str) -> dict[Pair, str]:
    """curation/meanings.tsv text in; {(word, pinyin): meaning} out.

    Lines starting with # are comments. Raises ValueError on a wrong header,
    a wrong column count, an empty meaning or source, or a row listed twice.
    """
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter="\t", quoting=csv.QUOTE_NONE))
    if not rows or rows[0] != MEANINGS_HEADER:
        raise ValueError(f"meanings.tsv: header must be {MEANINGS_HEADER}")
    meanings: dict[Pair, str] = {}
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(MEANINGS_HEADER):
            raise ValueError(f"meanings.tsv row {number}: expected {len(MEANINGS_HEADER)} columns, got {len(row)}")
        word, pinyin, meaning, source = (cell.strip() for cell in row)
        if not meaning or not source:
            raise ValueError(f"meanings.tsv row {number}: meaning and source are required")
        if (word, pinyin) in meanings:
            raise ValueError(f"meanings.tsv row {number}: {word} {pinyin} listed twice")
        meanings[(word, pinyin)] = meaning
    return meanings


def is_note(definition: str) -> bool:
    """A CC-CEDICT definition in; True if it is a note about the entry rather than
    a meaning ("old variant of 和[he2]", "CL:個|个[ge4]", "surname He")."""
    lower = definition.lower()
    return "variant of" in lower or lower.startswith(("see ", "cl:", "surname ", "also pr", "also written"))


def clean_definition(definition: str) -> str:
    """A CC-CEDICT definition in; it without parenthetical notes out ("you
    (informal, as opposed to courteous 您[nin2])" -> "you"). If fewer than three
    letters would remain, the definition is kept, without its outer parentheses
    ("(completed action marker)" -> "completed action marker")."""
    cleaned = definition
    while True:
        shorter = re.sub(r"\s*\([^()]*\)", "", cleaned)
        if shorter == cleaned:
            break
        cleaned = shorter
    cleaned = cleaned.strip(" ;,")
    if len(re.sub(r"[^A-Za-z]", "", cleaned)) >= 3:
        return cleaned
    stripped = definition.strip()
    return stripped[1:-1] if stripped.startswith("(") and stripped.endswith(")") else stripped


def short_meaning(definitions: list[str]) -> str:
    """A reading's definitions in; the one-line meaning for a card out: the first
    definition that isn't a note, cleaned ("" if there are no definitions)."""
    meanings = [definition for definition in definitions if not is_note(definition)]
    return clean_definition((meanings or definitions)[0]) if definitions else ""


# --- words --------------------------------------------------------------


def taught_entries(word: dict[str, Any]) -> list[dict[str, Any]]:
    """An exported word in; its CC-CEDICT readings with the default reading's
    syllables out, best first: common words before proper names, then
    non-surnames, then entries with a real meaning, else in file order.
    和 he2: "and; together with" before the surname and before 咊 "old variant"."""
    default = (word["default_reading"] or "").lower()
    same = [reading for reading in word["readings"] if reading["pinyin"].lower() == default]

    def order(reading: dict[str, Any]) -> tuple[bool, bool, bool]:
        return (
            reading["pinyin"] != reading["pinyin"].lower(),
            reading["is_surname"],
            all(is_note(definition) for definition in reading["definitions"]),
        )

    return sorted(same, key=order)


def reading_pairs(word: dict[str, Any]) -> list[Pair]:
    """An exported word in; (character, reading) for each position of its taught
    reading out, without repeats (妈妈 -> [("妈", "ma1")]); [] if any position
    has no reading."""
    entries = taught_entries(word)
    if not entries:
        return []
    readings = entries[0]["character_readings"]
    if len(readings) != len(word["simplified"]) or not all(readings):
        return []
    return list(dict.fromkeys(zip(word["simplified"], (reading.lower() for reading in readings))))


def ineligible_reason(word: dict[str, Any], settings: Settings) -> str | None:
    """An exported word and the settings in; why it can't be used in lessons out
    (None if it can). Lessons need a frequent word that can be practiced alone,
    has a CC-CEDICT meaning and a known reading for every character."""
    rank = word["frequency_rank"]
    if rank is None or rank > settings.top:
        return "not in the top words"
    if word["learning_use"] != "standalone" or word["pronunciation_exercise"] != "standalone":
        return "not practiced alone"
    if not word["in_dictionary"]:
        return "not in CC-CEDICT"
    if not reading_pairs(word):
        return "a character has no matched reading"
    if settings.exclude_g2pw and word["depends_on_g2pw"]:
        return "depends on g2pW"
    return None


def word_meaning(word: dict[str, Any], meanings: dict[Pair, str]) -> str:
    """An exported word and the curated meanings in; the card's one-line meaning out."""
    entries = taught_entries(word)
    curated = meanings.get((word["simplified"], (word["default_reading"] or "").lower()))
    if curated:
        return curated
    return short_meaning(entries[0]["definitions"]) if entries else ""


# --- lessons ------------------------------------------------------------


def build_lessons(words: list[dict[str, Any]]) -> list[Lesson]:
    """Eligible words in frequency order in; lessons out, each with the readings
    it teaches and the words it unlocks (say_it_in is filled by add_examples)."""
    taught: dict[Pair, int] = {}
    lessons: list[Lesson] = []
    for word in words:
        pairs = reading_pairs(word)
        new = [pair for pair in pairs if pair not in taught]
        if new:
            number = len(lessons) + 1
            lessons.append(
                {
                    "number": number,
                    "word": word["simplified"],
                    "pinyin": word["default_reading"],
                    "new": [{"character": character, "pinyin": pinyin} for character, pinyin in new],
                    "say_it_in": [],
                    "unlocks": [],
                }
            )
            for pair in new:
                taught[pair] = number
        else:
            lessons[max(taught[pair] for pair in pairs) - 1]["unlocks"].append(word["simplified"])
    return lessons


def examples_by_pair(words: list[dict[str, Any]]) -> dict[Pair, list[str]]:
    """Eligible words in frequency order in; for each (character, reading), the
    two- and three-character words using it, most frequent first."""
    examples: dict[Pair, list[str]] = {}
    for word in words:
        if len(word["simplified"]) in SAY_IT_IN_LENGTHS:
            for pair in reading_pairs(word):
                examples.setdefault(pair, []).append(word["simplified"])
    return examples


def add_examples(lessons: list[Lesson], examples: dict[Pair, list[str]]) -> list[Lesson]:
    """Lessons and the examples in; the lessons with up to three "you say it in"
    words per new reading, never the lesson's own word (在 -> 现在, 存在, 正在)."""
    result: list[Lesson] = []
    for lesson in lessons:
        say_it_in: list[SayItIn] = []
        for new in lesson["new"]:
            words = [word for word in examples.get((new["character"], new["pinyin"]), []) if word != lesson["word"]]
            say_it_in.append({"character": new["character"], "pinyin": new["pinyin"], "words": words[:SAY_IT_IN_COUNT]})
        result.append({**lesson, "say_it_in": say_it_in})
    return result


def audio_choice(word: dict[str, Any], characters: dict[str, dict[str, Any]], examples: dict[Pair, list[str]]) -> str:
    """A word, the character records and the examples in; what the app plays out:
    "word" (the word itself), "via:真的" (a familiar word with the same reading,
    for a character that has several readings: browser speech could pick the
    wrong one) or "none". Longer words are spoken as words."""
    simplified = word["simplified"]
    if len(simplified) > 1:
        return "word"
    record = characters.get(simplified)
    if record is not None and len(record["readings"]) <= 1:
        return "word"
    pairs = reading_pairs(word)
    via = [example for example in examples.get(pairs[0], []) if example != simplified] if pairs else []
    return f"via:{via[0]}" if via else "none"


def lesson_word(
    word: dict[str, Any],
    meanings: dict[Pair, str],
    characters: dict[str, dict[str, Any]],
    examples: dict[Pair, list[str]],
) -> LessonWord:
    """An exported word and what it needs in; the app's record for it out. Every
    CC-CEDICT reading is kept in entries, proper names included (苹果's "Apple
    (American tech company)"), for browsing; the card shows the taught reading."""
    entry = taught_entries(word)[0]
    simplified, pinyin = word["simplified"], word["default_reading"]
    return {
        "simplified": simplified,
        "traditional": entry["traditional"] if entry["traditional"] != simplified else "",
        "pinyin": pinyin,
        "display": display_pinyin(simplified, pinyin, entry["character_readings"]),
        "meaning": word_meaning(word, meanings),
        "character_readings": [reading.lower() for reading in entry["character_readings"]],
        "frequency_rank": word["frequency_rank"],
        "depends_on_g2pw": word["depends_on_g2pw"],
        "audio": audio_choice(word, characters, examples),
        "entries": [
            {
                "pinyin": reading["pinyin"],
                "display": display_pinyin(simplified, reading["pinyin"], reading["character_readings"]),
                "traditional": reading["traditional"],
                "definitions": reading["definitions"],
                "proper_name": reading["pinyin"] != reading["pinyin"].lower(),
                "is_surname": reading["is_surname"],
            }
            for reading in word["readings"]
        ],
    }


def lesson_character(record: dict[str, Any], lessons_by_pair: dict[Pair, int], meanings: dict[Pair, str]) -> LessonCharacter:
    """A character record, the lesson teaching each reading and the curated
    meanings in; the app's record for the character out."""
    return {
        "simplified": record["simplified"],
        "traditional": record["traditional"],
        "readings": [
            {
                "pinyin": reading["pinyin"],
                "display": number_to_tone_marks(reading["pinyin"]),
                "meaning": meanings.get((record["simplified"], reading["pinyin"])) or short_meaning(reading["definitions"]),
                "lesson": lessons_by_pair.get((record["simplified"], reading["pinyin"])),
            }
            for reading in record["readings"]
        ],
    }


def lesson_words_used(lessons: list[Lesson]) -> list[str]:
    """Lessons in; every word they use (anchors, unlocks, examples, audio
    stand-ins come later), without repeats, in lesson order."""
    used: list[str] = []
    for lesson in lessons:
        used.append(lesson["word"])
        used.extend(lesson["unlocks"])
        for entry in lesson["say_it_in"]:
            used.extend(entry["words"])
    return list(dict.fromkeys(used))


# --- checks -------------------------------------------------------------


def g2pw_problems(words: list[LessonWord], settings: Settings) -> list[str]:
    """The app's words and the settings in; one message per word that depends on
    g2pW although the settings exclude it."""
    if not settings.exclude_g2pw:
        return []
    return [f"{word['simplified']}: depends on g2pW but g2pW is excluded" for word in words if word["depends_on_g2pw"]]


def mvp_problems(
    lessons: list[Lesson],
    words: list[LessonWord],
    characters: list[LessonCharacter],
    exported: dict[str, dict[str, Any]],
    settings: Settings,
) -> list[str]:
    """The app's data, the exported words and the settings in; one message per
    broken rule out. Any message stops the step.

    Every word used is eligible and present, with no g2pW dependence when
    excluded; each reading is taught exactly once, by a lesson whose word uses
    it; each unlocked word becomes readable exactly at its lesson; audio
    stand-ins exist; no proper-name reading is taught where a common word
    has the same syllables; stored pinyin keeps dictionary tones; every taught
    reading is on its character's record.
    """
    problems = g2pw_problems(words, settings)
    by_word = {word["simplified"]: word for word in words}
    for name in lesson_words_used(lessons):
        if name not in by_word:
            problems.append(f"{name}: used by a lesson but missing from lesson_words")
        reason = ineligible_reason(exported[name], settings) if name in exported else "not exported"
        if reason:
            problems.append(f"{name}: used by a lesson but {reason}")
    taught: set[Pair] = set()
    for lesson in lessons:
        new = {(entry["character"], entry["pinyin"]) for entry in lesson["new"]}
        if not new:
            problems.append(f"lesson {lesson['number']} {lesson['word']}: teaches nothing")
        if new & taught:
            problems.append(f"lesson {lesson['number']} {lesson['word']}: teaches {sorted(new & taught)} again")
        before = set(taught)
        taught |= new
        anchor = exported.get(lesson["word"])
        if anchor is not None and not new <= set(reading_pairs(anchor)) <= taught:
            problems.append(f"lesson {lesson['number']} {lesson['word']}: its word doesn't match what it teaches")
        for name in lesson["unlocks"]:
            pairs = set(reading_pairs(exported[name])) if name in exported else set()
            if not pairs <= taught or pairs <= before:
                problems.append(f"lesson {lesson['number']}: {name} isn't unlocked exactly here")
    for word in words:
        if word["audio"].startswith("via:") and word["audio"][4:] not in by_word:
            problems.append(f"{word['simplified']}: audio stand-in {word['audio'][4:]} missing")
        if any(entry["pinyin"] == word["pinyin"].lower() and word["pinyin"] != word["pinyin"].lower() for entry in word["entries"]):
            problems.append(f"{word['simplified']}: teaches the proper name {word['pinyin']} over a common word")
        for character, syllable in zip(word["simplified"], word["pinyin"].split()):
            if syllable.lower() in CHANGED_TONES.get(character, set()):
                problems.append(f"{word['simplified']}: stores the spoken tone {character} {syllable}")
    readings = {(record["simplified"], reading["pinyin"]) for record in characters for reading in record["readings"]}
    for pair in sorted(taught - readings):
        problems.append(f"{pair[0]} {pair[1]}: taught but not on the character's record")
    return problems


def meaning_problems(
    meanings: dict[Pair, str], exported: dict[str, dict[str, Any]], characters: dict[str, dict[str, Any]]
) -> list[str]:
    """The curated meanings, exported words and character records in; one message
    per row whose spelling and pinyin match no word reading or character reading."""
    problems = []
    for word, pinyin in meanings:
        word_readings = {reading["pinyin"].lower() for reading in exported.get(word, {}).get("readings", [])}
        character_readings = {reading["pinyin"] for reading in characters.get(word, {}).get("readings", [])}
        if pinyin not in word_readings | character_readings:
            problems.append(f"meanings.tsv: {word} {pinyin} matches no reading of a word or character")
    return problems


# --- run ----------------------------------------------------------------


def build_mvp(
    exported_words: list[dict[str, Any]],
    exported_characters: list[dict[str, Any]],
    meanings: dict[Pair, str],
    settings: Settings,
) -> tuple[list[Lesson], list[LessonWord], list[LessonCharacter], dict[str, Any], list[str]]:
    """The export, the curated meanings and the settings in; (lessons, words,
    characters, counts, problems) out. Pure: reads and writes nothing."""
    exported = {word["simplified"]: word for word in exported_words}
    characters = {record["simplified"]: record for record in exported_characters}
    ranked = sorted(
        (word for word in exported_words if word["frequency_rank"] is not None),
        key=lambda word: word["frequency_rank"],
    )
    reasons = {word["simplified"]: ineligible_reason(word, settings) for word in ranked}
    eligible = [word for word in ranked if reasons[word["simplified"]] is None]
    examples = examples_by_pair(eligible)
    lessons = add_examples(build_lessons(eligible), examples)
    used = lesson_words_used(lessons)
    stand_ins = [
        record["audio"][4:]
        for record in (lesson_word(exported[name], meanings, characters, examples) for name in used)
        if record["audio"].startswith("via:")
    ]
    names = sorted(set(used) | set(stand_ins), key=lambda name: exported[name]["frequency_rank"])
    words = [lesson_word(exported[name], meanings, characters, examples) for name in names]
    lessons_by_pair = {(new["character"], new["pinyin"]): lesson["number"] for lesson in lessons for new in lesson["new"]}
    taught_characters = list(dict.fromkeys(character for character, _ in lessons_by_pair))
    lesson_characters = [lesson_character(characters[name], lessons_by_pair, meanings) for name in taught_characters if name in characters]
    problems = mvp_problems(lessons, words, lesson_characters, exported, settings)
    problems += meaning_problems(meanings, exported, characters)
    in_top = [word for word in ranked if word["frequency_rank"] <= settings.top]
    counts = {
        "lessons": len(lessons),
        "readings_taught": len(lessons_by_pair),
        "lesson_words": len(words),
        "eligible_words": len(eligible),
        "unlocked_words": sum(len(lesson["unlocks"]) for lesson in lessons),
        "lesson_characters": len(lesson_characters),
        "top_words": len(in_top),
        "left_out_by_reason": dict(
            sorted(
                {
                    reason: sum(1 for word in in_top if reasons[word["simplified"]] == reason)
                    for reason in {reasons[word["simplified"]] for word in in_top} - {None}
                }.items()  # type: ignore[arg-type]
            )
        ),
        "top_words_depending_on_g2pw": sum(word["depends_on_g2pw"] for word in in_top),
        "lesson_words_depending_on_g2pw": sum(word["depends_on_g2pw"] for word in words),
        "audio": {
            kind: sum(1 for word in words if word["audio"].split(":")[0] == kind) for kind in ("word", "via", "none")
        },
    }
    return lessons, words, lesson_characters, counts, problems


def mvp_info(settings: Settings, inputs: dict[str, bytes], counts: dict[str, Any], outputs: dict[str, bytes]) -> dict[str, Any]:
    """The settings, input files' bytes, counts and output files in; mvp_info.json's
    content out. Nothing depends on the clock or on git."""
    return {
        "settings": asdict(settings),
        "inputs": {name: sha256(data) for name, data in sorted(inputs.items())},
        "code_sha256": code_hash([Path(__file__), Path(__file__).with_name("pinyin.py")]),
        "outputs": {name: sha256(data) for name, data in outputs.items()},
        "counts": counts,
        "dependency_check": (
            "passed: no word in these files depends on g2pW"
            if settings.exclude_g2pw
            else "off: g2pW-dependent words allowed (--include-g2pw)"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    """Command-line arguments in; exit code out (1 if any check fails: nothing is written)."""
    parser = argparse.ArgumentParser(description="Write the browser app's lesson data from HUIYI's export.")
    parser.add_argument("--input", type=Path, default=OUTPUT_DIR, help="folder with words.json and characters.json (default data/build)")
    parser.add_argument("--output", type=Path, default=MVP_DIR, help="folder to write (default data/build/mvp)")
    parser.add_argument("--include-g2pw", action="store_true", help="allow words whose pronunciation depends on g2pW")
    parser.add_argument("--top", type=int, default=Settings.top, help="use words ranked 1..TOP (default 5000)")
    arguments = parser.parse_args(argv)
    settings = Settings(top=arguments.top, exclude_g2pw=not arguments.include_g2pw)
    inputs = {
        "words.json": (arguments.input / "words.json").read_bytes(),
        "characters.json": (arguments.input / "characters.json").read_bytes(),
        "meanings.tsv": MEANINGS_PATH.read_bytes(),
    }
    lessons, words, characters, counts, problems = build_mvp(
        json.loads(inputs["words.json"]),
        json.loads(inputs["characters.json"]),
        parse_meanings(inputs["meanings.tsv"].decode("utf-8")),
        settings,
    )
    if problems:
        for problem in problems:
            print(f"error  {problem}")
        print(f"{len(problems)} problems: nothing written")
        return 1
    outputs = {
        "lessons.json": to_json(lessons),
        "lesson_words.json": to_json(words),
        "lesson_characters.json": to_json(characters),
    }
    outputs["mvp_info.json"] = (json.dumps(mvp_info(settings, inputs, counts, outputs), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    write_outputs(outputs, arguments.output)
    print(json.dumps(counts, ensure_ascii=False, indent=2))
    print(f"ok    wrote {', '.join(outputs)} to {arguments.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
