"""Merge step 4: one record per character, built from the settled word records.

See docs/data-design.md ("Character record"). A learner who taps 了 sees its
readings (le, liǎo), each with its meanings and the first word that needs
it (了 for le, 了解 for liǎo), then every word containing 了, grouped by the
reading 了 has in that word.

  Which characters  every character in a word the app shows (not excluded),
                    plus every HSK character.
  Frequency         an estimate: the sum of the frequencies (per million) of
                    the words containing the character, counted once per
                    occurrence (说说 counts 说 twice). Excluded words count:
                    了以 is a word-splitter error, but its 了 is real text.
                    Shiberu lists only its top 80,000 words, and a word's
                    count is split across the word, not checked per
                    character, so this is not a corpus count of characters.
  Readings          the character's own CC-CEDICT readings, one per lower-case
                    pinyin (门 men2 and the surname Men2 are one reading,
                    marked is_surname, as in pipeline/match_readings.py), plus
                    any reading a shown word uses that CC-CEDICT's character
                    entry lacks (钥 yao4, from Unihan).
  Words             every shown word containing the character, listed once per
                    reading the character has in it: 板上钉钉 ding4 ding1 is
                    listed under both 钉 ding4 and 钉 ding1.

Reading order and each reading's example word are chosen separately.

  Order (a teaching heuristic, not a measure of how often each
  pronunciation is used today): readings Unihan's kHanyuPinlu counts at
  least CONCLUSIVE_COUNT times come first, highest count first (都 dou1
  5,680, du1 93). Every other reading follows in the order of its first
  word's frequency, then readings with no first word, in CC-CEDICT order.
  A missing count doesn't mean a rare reading (茄 qie2 has none, though
  番茄 is common), and a small count can't outweigh one, so neither decides.

  first_word: the most frequent word that teaches the reading
  unambiguously: a standalone or contextual word whose reading is not
  unverified, and in which the character has that one reading in every
  pronunciation of the word. 了 (le5 or liao3) and 一场 (chang2 or chang3)
  don't count, since their frequency can't be credited to one reading.

Reference words (names, rare dictionary senses, variant spellings; see
pipeline/learning_use.py) are listed after all other words, whatever their
corpus rank: 的的 ranks 4,340, but its count comes mostly from doubled 的.
They never decide a first word.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypedDict

from pipeline.match_readings import is_chinese
from pipeline.merge import WordRecord, is_surname, unique_in_order
from pipeline.parse_cedict import CedictEntry
from pipeline.parse_hsk import HskCharacter
from pipeline.parse_mmah import MmahEntry
from pipeline.parse_unihan import UnihanEntry

# Learning uses whose words can teach a reading (see pipeline/learning_use.py).
TEACHING_USES = ("standalone", "contextual")
# A kHanyuPinlu count this large orders a reading ahead of readings with a
# smaller count or none (吧 ba5 2,073 before ba1, which has no count).
# Below it the count is too small to rule out an uncounted reading
# (茄 jia1 10, qie2 none, though 番茄 qie2 is the everyday word).
CONCLUSIVE_COUNT = 50


class CharacterReading(TypedDict):
    pinyin: str  # lower case, tone number: "hang2"
    is_surname: bool  # also used as a surname (门 men2: door; surname Men)
    definitions: list[str]  # empty for a reading CC-CEDICT's character entry lacks
    first_word: str | None  # most frequent word teaching this reading; a heuristic


class CharacterWord(TypedDict):
    word: str
    reading: str | None  # the character's reading in this word; None if unmatched


class Etymology(TypedDict):
    type: str | None  # ideographic, pictographic, pictophonetic
    phonetic: str | None
    semantic: str | None
    hint: str | None


class CharacterRecord(TypedDict):
    simplified: str
    traditional: list[str]
    frequency_rank: int | None
    estimated_per_million: float | None
    hsk_level: int | None
    handwriting: str | None
    readings: list[CharacterReading]
    decomposition: str | None
    radical: str | None
    etymology: Etymology | None
    words: list[CharacterWord]


def word_order(word: WordRecord) -> tuple[bool, bool, int, int]:
    """A word record in, its sort key under a character out.

    Reference words last; then ranked words by rank; then unranked (HSK-only)
    words by HSK level. Sorting is stable, so ties keep vocabulary order.
    """
    rank = word["frequency_rank"]
    return (word["learning_use"] == "reference", rank is None, rank or 0, word["hsk_level"] or 99)


def words_by_character(words: list[WordRecord]) -> dict[str, list[WordRecord]]:
    """Word records in; per Chinese character, the shown (not excluded) words containing it out.

    A word appears once under each character, however often it repeats it (说说).
    """
    found: dict[str, list[WordRecord]] = {}
    for word in words:
        if word["learning_use"] == "excluded":
            continue
        for character in unique_in_order(word["simplified"]):
            if is_chinese(character):
                found.setdefault(character, []).append(word)
    return found


def readings_in_word(word: WordRecord, character: str) -> list[str | None]:
    """A word and one of its characters in; the distinct readings the character has
    in it out, across every position and every pronunciation of the word.

    板上钉钉, 钉 -> ["ding4", "ding1"]; 了, 了 -> ["le5", "liao3", "liao4"];
    a character never matched to a reading (小作坊 坊 fang5) -> [None].
    """
    found = unique_in_order(
        reading
        for word_reading in word["readings"]
        for letter, reading in zip(word["simplified"], word_reading["character_readings"])
        if letter == character and reading is not None
    )
    return list(found) if found else [None]


def character_frequencies(words: list[WordRecord]) -> dict[str, float]:
    """All word records (excluded ones too) in; each Chinese character's estimated
    frequency per million out: the sum over words of the word's frequency times
    how often the character occurs in it. Words with no frequency add nothing.
    """
    totals: dict[str, float] = {}
    for word in words:
        if word["per_million"] is None:
            continue
        for character in word["simplified"]:
            if is_chinese(character):
                totals[character] = totals.get(character, 0.0) + word["per_million"]
    return {character: round(total, 3) for character, total in totals.items()}


def frequency_ranks(frequencies: dict[str, float], characters: Iterable[str]) -> dict[str, int]:
    """Estimated frequencies and the characters to rank in; rank (1 = most frequent) out.

    Only characters with a frequency above zero get a rank; ties keep the
    order of `characters`.
    """
    ranked = [character for character in characters if frequencies.get(character, 0) > 0]
    ranked.sort(key=lambda character: -frequencies[character])
    return {character: rank for rank, character in enumerate(ranked, start=1)}


def dictionary_readings(entries: list[CedictEntry]) -> list[CharacterReading]:
    """A character's own CC-CEDICT entries in; one reading per lower-case pinyin out,
    in file order, with the entries' definitions combined (first_word not yet set).

    门 [Men2] surname Men + 门 [men2] door -> one reading men2, is_surname True.
    """
    readings: dict[str, CharacterReading] = {}
    for entry in entries:
        pinyin = entry["pinyin"].lower()
        reading = readings.setdefault(
            pinyin, {"pinyin": pinyin, "is_surname": False, "definitions": [], "first_word": None}
        )
        reading["is_surname"] = reading["is_surname"] or is_surname(entry)
        reading["definitions"] = unique_in_order([*reading["definitions"], *entry["definitions"]])
    return list(readings.values())


def add_word_readings(readings: list[CharacterReading], used: Iterable[str | None]) -> list[CharacterReading]:
    """A character's dictionary readings and the readings its words use in; the readings
    with any missing one appended (no definitions) out. 钥 [yue4] + yao4 -> [yue4, yao4].
    """
    known = {reading["pinyin"] for reading in readings}
    extra = [pinyin for pinyin in unique_in_order(pinyin for pinyin in used if pinyin) if pinyin not in known]
    return [
        *readings,
        *({"pinyin": pinyin, "is_surname": False, "definitions": [], "first_word": None} for pinyin in extra),
    ]


def taught_reading(word: WordRecord, character: str) -> str | None:
    """A word and one of its characters in; the one reading the word teaches for that
    character out, or None if it can't teach one.

    None for reference and excluded words, unverified readings, and words in
    which the character has several readings (了 le5 / liao3) or none.
    """
    if word["learning_use"] not in TEACHING_USES or word["pronunciation_status"] == "unverified":
        return None
    found = readings_in_word(word, character)
    return found[0] if len(found) == 1 else None


def first_words(character: str, words: list[WordRecord]) -> dict[str, WordRecord]:
    """A character and the words containing it in; per reading, the most frequent
    word that teaches it (see taught_reading) out.
    """
    firsts: dict[str, WordRecord] = {}
    for word in sorted(words, key=word_order):
        reading = taught_reading(word, character)
        if reading is not None and reading not in firsts:
            firsts[reading] = word
    return firsts


def order_readings(
    readings: list[CharacterReading], firsts: dict[str, WordRecord], counts: dict[str, int]
) -> list[CharacterReading]:
    """A character's readings, each reading's first word and Unihan's reading counts in;
    the readings with first_word set, in teaching order, out.

    Readings counted at least CONCLUSIVE_COUNT times first, highest count
    first; then the rest by their first word's frequency; then readings no
    word teaches, in their given (CC-CEDICT) order. Ties keep the given order.
    """
    no_word = (False, False, 0, 0)

    def key(reading: CharacterReading) -> tuple[int, int, tuple[bool, bool, int, int]]:
        count = counts.get(reading["pinyin"], 0)
        if count >= CONCLUSIVE_COUNT:
            return (0, -count, no_word)
        first = firsts.get(reading["pinyin"])
        return (1, 0, word_order(first)) if first else (2, 0, no_word)

    ordered = sorted(readings, key=key)
    return [
        {**reading, "first_word": firsts[reading["pinyin"]]["simplified"] if reading["pinyin"] in firsts else None}
        for reading in ordered
    ]


def character_words(character: str, words: list[WordRecord]) -> list[CharacterWord]:
    """A character and the shown words containing it in; one entry per word and
    reading of the character in it out, in word_order (reference words last).
    """
    return [
        {"word": word["simplified"], "reading": reading}
        for word in sorted(words, key=word_order)
        for reading in readings_in_word(word, character)
    ]


def etymology(entry: MmahEntry | None) -> Etymology | None:
    """A Make Me a Hanzi entry (or None) in, its etymology out (None if it has none)."""
    if entry is None or not any(entry[key] for key in ("etymology_type", "phonetic", "semantic", "hint")):
        return None
    return {
        "type": entry["etymology_type"],
        "phonetic": entry["phonetic"],
        "semantic": entry["semantic"],
        "hint": entry["hint"],
    }


def build_character(
    character: str,
    entries: list[CedictEntry],
    words: list[WordRecord],
    mmah: MmahEntry | None,
    hsk: HskCharacter | None,
    unihan: UnihanEntry | None,
    frequency: float | None,
    rank: int | None,
) -> CharacterRecord:
    """One character and everything known about it in, its record out.

    entries are its own CC-CEDICT entries; words are the shown words containing it.
    """
    counts = unihan["reading_counts"] if unihan else {}
    listed = character_words(character, words)
    readings = add_word_readings(dictionary_readings(entries), (entry["reading"] for entry in listed))
    return {
        "simplified": character,
        "traditional": unique_in_order(entry["traditional"] for entry in entries),
        "frequency_rank": rank,
        "estimated_per_million": frequency,
        "hsk_level": hsk["hsk_level"] if hsk else None,
        "handwriting": hsk["handwriting"] if hsk else None,
        "readings": order_readings(readings, first_words(character, words), counts),
        "decomposition": mmah["decomposition"] if mmah else None,
        "radical": mmah["radical"] if mmah else None,
        "etymology": etymology(mmah),
        "words": listed,
    }


def build_characters(
    words: list[WordRecord],
    cedict: list[CedictEntry],
    mmah: list[MmahEntry],
    hsk_characters: list[HskCharacter],
    unihan: dict[str, UnihanEntry],
) -> list[CharacterRecord]:
    """Settled word records (step 3, learning uses applied) and the parsed sources in;
    one record per character out: ranked characters by rank, then HSK-only ones in
    HSK order.
    """
    by_character = words_by_character(words)
    hsk_index = {row["character"]: row for row in hsk_characters}
    mmah_index = {entry["character"]: entry for entry in mmah}
    cedict_index: dict[str, list[CedictEntry]] = {}
    for entry in cedict:
        if len(entry["simplified"]) == 1:
            cedict_index.setdefault(entry["simplified"], []).append(entry)

    characters = unique_in_order([*by_character, *hsk_index])
    frequencies = character_frequencies(words)
    ranks = frequency_ranks(frequencies, characters)
    characters.sort(key=lambda character: (character not in ranks, ranks.get(character, 0)))
    return [
        build_character(
            character,
            cedict_index.get(character, []),
            by_character.get(character, []),
            mmah_index.get(character),
            hsk_index.get(character),
            unihan.get(character),
            frequencies.get(character),
            ranks.get(character),
        )
        for character in characters
    ]


def character_problems(characters: list[CharacterRecord], words: list[WordRecord]) -> list[str]:
    """Character records and the word records in; one message per broken rule out.

    Checks: no excluded word is listed; every listed word exists; every listed
    reading is one of the character's readings; no reference word comes before
    a non-reference word; every first word is listed under its reading. Words
    whose character matched no reading (暖和 huo5) are known gaps, reported by
    unmatched_words instead.
    """
    by_word = {word["simplified"]: word for word in words}
    problems: list[str] = []
    for record in characters:
        character = record["simplified"]
        pinyins = {reading["pinyin"] for reading in record["readings"]}
        seen_reference = False
        for entry in record["words"]:
            word = by_word.get(entry["word"])
            if word is None:
                problems.append(f"{character}: {entry['word']} is not in the vocabulary")
                continue
            if word["learning_use"] == "excluded":
                problems.append(f"{character}: excluded word {entry['word']} is listed")
            if entry["reading"] is not None and entry["reading"] not in pinyins:
                problems.append(f"{character}: {entry['word']} has no reading for {character} ({entry['reading']})")
            if word["learning_use"] == "reference":
                seen_reference = True
            elif seen_reference:
                problems.append(f"{character}: {entry['word']} comes after a reference word")
        listed = {(entry["word"], entry["reading"]) for entry in record["words"]}
        for reading in record["readings"]:
            if reading["first_word"] and (reading["first_word"], reading["pinyin"]) not in listed:
                problems.append(f"{character}: first word {reading['first_word']} not listed under {reading['pinyin']}")
    return problems


def unmatched_words(characters: list[CharacterRecord]) -> list[str]:
    """Character records in; one message per listed word whose character matched
    no reading out (和: 暖和, from nuan3 huo5). Known gaps: warnings, not errors.
    """
    return [
        f"{record['simplified']}: {entry['word']} has no reading for {record['simplified']}"
        for record in characters
        for entry in record["words"]
        if entry["reading"] is None
    ]
