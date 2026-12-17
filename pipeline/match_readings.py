"""Merge step 2: which reading each character uses in each word.

Under each character the app groups words by pronunciation (行: xíng 不行,
háng 银行). So every word reading records the reading of each of its
characters: 银行 yin2 hang2 -> 银 yin2, 行 hang2.

A word's pinyin is split into syllables, one per character, and each
syllable is compared with that character's own CC-CEDICT readings. Rules,
tried in order:

  exact         the syllable is one of the character's readings
                (银行 hang2 -> 行 hang2)
  tone_differs  only the tone differs, and just one reading has that sound
                (东西 xi5 -> 西 xi1)
  unihan_count  two readings have that sound; Unihan's usage counts pick the
                clearly more common one (一个 ge5 -> 个 ge4: gè 11693, gě 18)
  unihan_added  no reading has that sound, but Unihan (its main reading or its
                dictionaries) lists the syllable for this character, so it
                becomes a new reading
                (钥匙 yao4 -> 钥 yao4, missing from CC-CEDICT's 钥 entry)
  unmatched     none of the above (暖和 huo5: 和 huo2 or huo4?); left as None
  not_chinese   a letter, not a character (the T in T恤); None

Words not in CC-CEDICT (一个月) then get pinyin from our own dictionaries
only, never from word frequency: the phrase is split into the longest
CC-CEDICT words it contains (一个 yi1 ge5 + 月), and any character left on
its own gets Unihan's main reading (更 gèng), else its first CC-CEDICT
reading. Those words stay "unverified", source "dictionary-guess", until
pipeline/resolve_pronunciations.py compares the guess with g2pW's.

Readings are compared in lower case, so the surname reading 门 Men2 counts as
men2.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal, TypedDict

from pipeline.merge import WordReading, WordRecord, unique_in_order
from pipeline.parse_cedict import CedictEntry
from pipeline.parse_unihan import UnihanEntry

MatchMethod = Literal[
    "exact",
    "tone_differs",
    "unihan_count",
    "unihan_added",
    "unmatched",
    "not_chinese",
    "syllable_count_differs",
]
# Methods worth a human look; listed in the report.
REPORTED_METHODS = ("unihan_count", "unihan_added", "unmatched", "syllable_count_differs")


class ReportRow(TypedDict):
    word: str
    pinyin: str
    character: str
    syllable: str
    method: MatchMethod
    reading: str | None


def is_chinese(character: str) -> bool:
    """One character in, True if it's a CJK ideograph (行, 𠀀), False for T, Q, ，."""
    return unicodedata.name(character, "").startswith(
        ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH")
    )


def strip_tone(syllable: str) -> str:
    """Tone-number syllable in ('xing2'), the syllable without its tone out ('xing')."""
    return re.sub(r"[1-5]$", "", syllable)


def dictionary_character_readings(cedict: list[CedictEntry]) -> dict[str, list[str]]:
    """CC-CEDICT entries in, each single character's readings (lower case) out.

    行 -> ["hang2", "heng2", "xing2"]; 门 -> ["men2"] (Men2 and men2 merge).
    """
    readings: dict[str, list[str]] = {}
    for entry in cedict:
        if len(entry["simplified"]) == 1:
            readings.setdefault(entry["simplified"], []).append(entry["pinyin"].lower())
    return {character: unique_in_order(found) for character, found in readings.items()}


def unihan_lists(syllable: str, unihan: UnihanEntry | None) -> bool:
    """A syllable and a character's Unihan record in, True if any Unihan reading field lists it.

    Includes the main reading (kMandarin): 嫲 has no CC-CEDICT entry, only kMandarin mā.
    """
    if unihan is None:
        return False
    return (
        syllable in unihan["mandarin"]
        or syllable in unihan["xiandai_readings"]
        or syllable in unihan["hanyu_da_zidian_readings"]
        or syllable in unihan["reading_counts"]
    )


def match_syllable(
    character: str, syllable: str, readings: list[str], unihan: UnihanEntry | None
) -> tuple[str | None, MatchMethod]:
    """One character, its syllable in a word, its dictionary readings and Unihan record in;
    (reading used, how it was found) out.

    行, hang2, [hang2, heng2, xing2] -> ("hang2", "exact").
    """
    if not is_chinese(character):
        return None, "not_chinese"
    syllable = syllable.lower()
    if syllable in readings:
        return syllable, "exact"
    same_sound = [reading for reading in readings if strip_tone(reading) == strip_tone(syllable)]
    if len(same_sound) == 1:
        return same_sound[0], "tone_differs"
    if same_sound:
        counts = unihan["reading_counts"] if unihan else {}
        ranked = sorted(same_sound, key=lambda reading: counts.get(reading, 0), reverse=True)
        top, runner_up = counts.get(ranked[0], 0), counts.get(ranked[1], 0)
        if top > runner_up:
            return ranked[0], "unihan_count"
        return None, "unmatched"
    if unihan_lists(syllable, unihan):
        return syllable, "unihan_added"
    return None, "unmatched"


def match_word_reading(
    word: str,
    pinyin: str,
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
) -> list[tuple[str | None, MatchMethod]]:
    """A word and one of its pinyin readings in, (reading, method) per character out.

    银行, "yin2 hang2" -> [("yin2", "exact"), ("hang2", "exact")].
    If the syllable count doesn't match the character count, every character
    gets (None, "syllable_count_differs").
    """
    syllables = pinyin.split()
    if len(syllables) != len(word):
        return [(None, "syllable_count_differs")] * len(word)
    return [
        match_syllable(
            character, syllable, character_readings.get(character, []), unihan.get(character)
        )
        for character, syllable in zip(word, syllables)
    ]


def match_words(
    words: list[WordRecord],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
) -> tuple[list[WordRecord], list[ReportRow]]:
    """Word records in; copies with character_readings filled in, plus report rows out.

    Report rows cover every character matched by a rule worth checking
    (REPORTED_METHODS), so a person can spot-check them.
    """
    matched_words: list[WordRecord] = []
    report: list[ReportRow] = []
    for word in words:
        readings: list[WordReading] = []
        for reading in word["readings"]:
            matches = match_word_reading(
                word["simplified"], reading["pinyin"], character_readings, unihan
            )
            readings.append({**reading, "character_readings": [found for found, _ in matches]})
            syllables = reading["pinyin"].split()
            for position, (found, method) in enumerate(matches):
                if method in REPORTED_METHODS:
                    report.append(
                        {
                            "word": word["simplified"],
                            "pinyin": reading["pinyin"],
                            "character": word["simplified"][position],
                            "syllable": syllables[position] if position < len(syllables) else "",
                            "method": method,
                            "reading": found,
                        }
                    )
        matched_words.append({**word, "readings": readings})
    return matched_words, report


def added_readings(report: list[ReportRow]) -> dict[str, list[str]]:
    """Report rows in, the readings Unihan added per character out (钥 -> ["yao4"])."""
    added: dict[str, list[str]] = {}
    for row in report:
        if row["method"] == "unihan_added" and row["reading"] is not None:
            added.setdefault(row["character"], []).append(row["reading"])
    return {character: unique_in_order(found) for character, found in added.items()}


def dictionary_word_pinyin(cedict: list[CedictEntry]) -> dict[str, str]:
    """CC-CEDICT entries in, one lower-case pinyin per simplified word out.

    Used to split phrases into dictionary words. The first listed reading
    wins (一个 -> "yi1 ge5"), except that an everyday reading beats a surname
    or name reading listed before it (和 -> "he2", not He2).
    """
    pinyin: dict[str, str] = {}
    for entry in cedict:
        word, reading = entry["simplified"], entry["pinyin"]
        if word not in pinyin or (pinyin[word][0].isupper() and not reading[0].isupper()):
            pinyin[word] = reading
    return {word: reading.lower() for word, reading in pinyin.items()}


def character_reading(
    character: str, word_pinyin: dict[str, str], unihan: dict[str, UnihanEntry]
) -> str | None:
    """A character in, its main reading out (更 -> geng4), or None if no source has one.

    Unihan's main reading (kMandarin) first, else the character's own
    CC-CEDICT pinyin.
    """
    unihan_entry = unihan.get(character)
    if unihan_entry and unihan_entry["mandarin"]:
        return unihan_entry["mandarin"][0]
    return word_pinyin.get(character)


def dictionary_guess(
    word: str, word_pinyin: dict[str, str], unihan: dict[str, UnihanEntry]
) -> list[str] | None:
    """A phrase in, one guessed syllable per character out (一个月 -> yi1 ge5 yue4).

    From the left, take the longest piece (2+ characters) that is a CC-CEDICT
    word and use its pinyin; otherwise take one character and its main
    reading. Letters stay as written (A股 -> A gu3). None if some Chinese
    character has no reading in any source.
    """
    syllables: list[str] = []
    position = 0
    while position < len(word):
        for end in range(len(word), position + 1, -1):
            piece = word[position:end]
            piece_pinyin = word_pinyin.get(piece, "").split()
            if len(piece_pinyin) == len(piece):
                # Letters keep their case (T恤衫 -> T, not CC-CEDICT's lower-cased t).
                syllables += [
                    syllable if is_chinese(character) else character
                    for character, syllable in zip(piece, piece_pinyin)
                ]
                position = end
                break
        else:
            character = word[position]
            if is_chinese(character):
                reading = character_reading(character, word_pinyin, unihan)
                if reading is None:
                    return None
            else:
                reading = character
            syllables.append(reading)
            position += 1
    return syllables


def guess_word(
    word: WordRecord,
    word_pinyin: dict[str, str],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
) -> WordRecord:
    """A word not in the dictionary in, a copy with guessed pinyin out (更好 -> geng4 hao3).

    Each character's reading is then matched like a dictionary word's
    (一个月 yi1 ge5 yue4 -> 个 ge4). If a Chinese character has no reading
    in any source, the word is returned unchanged.
    """
    syllables = dictionary_guess(word["simplified"], word_pinyin, unihan)
    if syllables is None:
        return word
    pinyin = " ".join(syllables)
    matches = match_word_reading(word["simplified"], pinyin, character_readings, unihan)
    reading_record: WordReading = {
        "pinyin": pinyin,
        "traditional": "",
        "definitions": [],
        "is_surname": False,
        "character_readings": [found for found, _ in matches],
    }
    return {
        **word,
        "readings": [reading_record],
        "pronunciation_status": "unverified",
        "pronunciation_source": "dictionary-guess",
    }


def match_readings(
    words: list[WordRecord],
    cedict: list[CedictEntry],
    unihan: dict[str, UnihanEntry],
) -> tuple[list[WordRecord], list[ReportRow]]:
    """Step 1's word records in; records with every character's reading, plus the report out.

    Word frequency plays no part in choosing a pronunciation.
    """
    character_readings = dictionary_character_readings(cedict)
    word_pinyin = dictionary_word_pinyin(cedict)
    matched, report = match_words(words, character_readings, unihan)
    completed = [
        word if word["in_dictionary"] else guess_word(word, word_pinyin, character_readings, unihan)
        for word in matched
    ]
    return completed, report
