"""Merge the parsed sources into word and character records.

See docs/data-design.md for the design. This file is built one step at a time:

  Step 1 (this file so far): word records. One record per word, from
  Shiberu's simplified list (most frequent first) plus HSK words Shiberu
  doesn't have. Each word gets its CC-CEDICT readings, frequency of its
  traditional forms, and HSK level.

  Words missing from CC-CEDICT (很多, 两个) are kept with no readings yet and
  "in_dictionary": false, pronunciation "unverified". Their pinyin is filled
  in by pipeline/match_readings.py and pipeline/resolve_pronunciations.py.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Literal, TypedDict

from pipeline.parse_cedict import CedictEntry, parse_cedict
from pipeline.parse_hsk import HskWord, parse_hsk_words
from pipeline.parse_shiberu import ShiberuWord, parse_shiberu

SURNAME_PREFIX = "surname "


class WordReading(TypedDict):
    pinyin: str
    traditional: str
    definitions: list[str]
    is_surname: bool
    # The reading each character uses, one per character: 银行 -> ["yin2", "hang2"].
    # None for a letter (T in T恤) or a character that couldn't be matched.
    # Empty until step 2 (pipeline/match_readings.py) fills it in.
    character_readings: list[str | None]


# How far a word's pinyin can be trusted (see pipeline/resolve_pronunciations.py):
#   dictionary  from CC-CEDICT
#   verified    checked by hand (curation/pronunciations.tsv); always wins
#   inferred    not checked, but two independent methods agree, or the 1985
#               审音表 settles it
#   unverified  a best guess; shown with a marker, never used in graded exercises
PronunciationStatus = Literal["dictionary", "verified", "inferred", "unverified"]
# What decided it: cc-cedict, manual, consensus (our guess and g2pW agree),
# shenyin-1985, g2pw, dictionary-guess (our own guess), or None (no pinyin yet).
PronunciationSource = Literal[
    "cc-cedict", "manual", "consensus", "shenyin-1985", "g2pw", "dictionary-guess"
]
# How the app may use a word (curation/fragments.tsv; see pipeline/learning_use.py):
#   standalone  a normal word: flashcards and exercises (the default)
#   contextual  searchable; exercises only inside a sentence, because its
#               reading or meaning depends on context (一场 cháng / chǎng)
#   reference   searchable, no exercises: names, rare senses, slang, variants
#   excluded    not a unit of Mandarin (了以) or a misspelling (自已): never
#               shown; a search for a misspelling goes to standard_form
LearningUse = Literal["standalone", "contextual", "reference", "excluded"]


class TraditionalFrequency(TypedDict):
    traditional: str
    rank: int
    per_million: float


class WordRecord(TypedDict):
    simplified: str
    traditional: list[str]
    readings: list[WordReading]
    frequency_rank: int | None
    per_million: float | None
    traditional_frequency: list[TraditionalFrequency]
    hsk_level: int | None
    in_dictionary: bool
    pronunciation_status: PronunciationStatus
    pronunciation_source: PronunciationSource | None
    learning_use: LearningUse
    standard_form: str | None  # the form to learn instead (自已 -> 自己), if any


def unique_in_order(items: Iterable[str]) -> list[str]:
    """Items in, the same items without repeats out, first occurrence kept."""
    return list(dict.fromkeys(items))


def group_cedict(entries: list[CedictEntry]) -> dict[str, list[CedictEntry]]:
    """CC-CEDICT entries in, entries grouped by simplified form out (file order kept)."""
    grouped: dict[str, list[CedictEntry]] = {}
    for entry in entries:
        grouped.setdefault(entry["simplified"], []).append(entry)
    return grouped


def hsk_word_levels(hsk_words: list[HskWord]) -> dict[str, int]:
    """HSK word records in, each word's lowest HSK level out.

    Grammar patterns (…极了) are skipped: they aren't words. A word listed at
    several levels (行 at 1 and 4) gets the lowest one.
    """
    levels: dict[str, int] = {}
    for hsk_word in hsk_words:
        if hsk_word["is_pattern"]:
            continue
        word, level = hsk_word["simplified"], hsk_word["hsk_level"]
        levels[word] = min(level, levels.get(word, level))
    return levels


def is_surname(entry: CedictEntry) -> bool:
    """CC-CEDICT entry in, True if any definition is 'surname ...' (门 Men2)."""
    return any(definition.startswith(SURNAME_PREFIX) for definition in entry["definitions"])


def word_readings(entries: list[CedictEntry]) -> list[WordReading]:
    """A word's CC-CEDICT entries in, its readings out (one per entry, file order)."""
    return [
        {
            "pinyin": entry["pinyin"],
            "traditional": entry["traditional"],
            "definitions": entry["definitions"],
            "is_surname": is_surname(entry),
            "character_readings": [],
        }
        for entry in entries
    ]


def traditional_frequencies(
    traditional_forms: list[str], traditional_index: dict[str, ShiberuWord]
) -> list[TraditionalFrequency]:
    """A word's traditional forms in, the frequency of each form in the traditional list out."""
    return [
        {
            "traditional": form,
            "rank": traditional_index[form]["rank"],
            "per_million": traditional_index[form]["per_million"],
        }
        for form in traditional_forms
        if form in traditional_index
    ]


def build_word(
    simplified: str,
    entries: list[CedictEntry],
    frequency: ShiberuWord | None,
    traditional_index: dict[str, ShiberuWord],
    hsk_level: int | None,
) -> WordRecord:
    """One word and everything known about it in, one word record out.

    entries are the word's CC-CEDICT entries (empty if it has none);
    frequency is its Shiberu simplified row (None if Shiberu lacks it).
    """
    traditional = unique_in_order(entry["traditional"] for entry in entries)
    return {
        "simplified": simplified,
        "traditional": traditional,
        "readings": word_readings(entries),
        "frequency_rank": frequency["rank"] if frequency else None,
        "per_million": frequency["per_million"] if frequency else None,
        "traditional_frequency": traditional_frequencies(traditional, traditional_index),
        "hsk_level": hsk_level,
        "in_dictionary": bool(entries),
        "pronunciation_status": "dictionary" if entries else "unverified",
        "pronunciation_source": "cc-cedict" if entries else None,
        "learning_use": "standalone",
        "standard_form": None,
    }


def build_words(
    shiberu_simplified: list[ShiberuWord],
    shiberu_traditional: list[ShiberuWord],
    cedict: list[CedictEntry],
    hsk_words: list[HskWord],
) -> list[WordRecord]:
    """All parsed sources in, one record per word out.

    Order: Shiberu's words, most frequent first; then HSK words Shiberu
    doesn't have (一, 不客气), in HSK order, with no frequency.
    """
    cedict_index = group_cedict(cedict)
    traditional_index = {row["word"]: row for row in shiberu_traditional}
    levels = hsk_word_levels(hsk_words)

    words = [
        build_word(
            row["word"],
            cedict_index.get(row["word"], []),
            row,
            traditional_index,
            levels.get(row["word"]),
        )
        for row in shiberu_simplified
    ]
    in_shiberu = {row["word"] for row in shiberu_simplified}
    words += [
        build_word(word, cedict_index.get(word, []), None, traditional_index, level)
        for word, level in levels.items()
        if word not in in_shiberu
    ]
    return words


def load_words(raw_dir: Path) -> list[WordRecord]:
    """Raw data folder in, step 1's word records (from the files in it) out."""

    def read(name: str) -> str:
        return (raw_dir / name).read_text("utf-8")

    return build_words(
        parse_shiberu(read("shiberu_zh_frequency_2026.tsv")),
        parse_shiberu(read("shiberu_zh_hant_frequency_2026.tsv")),
        parse_cedict(read("cedict_ts.u8")),
        parse_hsk_words(read("hsk30_wordlist.txt")),
    )
