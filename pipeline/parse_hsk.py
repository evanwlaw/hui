"""Parse the HSK 3.0 word and character lists (elkmovie/hsk30) into records.

Both files have a '#' header, then a heading line per level, then numbered
lines. Numbers restart at each level and are ignored.

  一级词汇表          <- level heading
  238 门              <- word list: number, space, entry
  1\t门               <- character list: number, tab, character

Levels 7, 8 and 9 are one combined group in the official standard
("七一九级"); they are stored as level 7, meaning "7-9".

Word entries can carry notes, all written with full-width brackets:
  白（形）          part of speech            -> parts_of_speech ["形"]
  们（朋友们）      example word              -> example "朋友们"
  有（一）些        optional character        -> two records: 有些, 有一些
  爸爸｜爸          two accepted forms        -> two records: 爸爸, 爸
  面¹ / 面²         numbered sense            -> sense 1 / 2
  …极了             grammar pattern           -> is_pattern True

The lists are simplified only and have no pinyin; both come from CC-CEDICT
in the merge step. They were OCR'd and "not extensively proofread", so the
merge step should check every word against CC-CEDICT.
"""

from __future__ import annotations

import re
from typing import TypedDict

COMBINED_HIGH_LEVEL = 7  # "七一九级": levels 7-9 as one group

WORD_LEVEL_HEADINGS = {
    "一级词汇表": 1,
    "二级词汇表": 2,
    "三级词汇表": 3,
    "四级词汇表": 4,
    "五级词汇表": 5,
    "六级词汇表": 6,
    "七一九级词汇表": COMBINED_HIGH_LEVEL,
}
CHARACTER_LEVEL_HEADINGS = {
    "一级汉字表": 1,
    "二级汉字表": 2,
    "三级汉字表": 3,
    "四级汉字表": 4,
    "五级汉字表": 5,
    "六级汉字表": 6,
    "七一九级汉字表": COMBINED_HIGH_LEVEL,
}
# Characters learners should be able to write by hand, by stage.
HANDWRITING_HEADINGS = {
    "初等手写字表": "elementary",
    "中等手写字表": "intermediate",
    "高等手写字表": "advanced",
}

# Part-of-speech abbreviations used in the word list:
# noun, verb, measure word, adjective, adverb, conjunction, preposition,
# pronoun, particle, numeral, interjection.
PARTS_OF_SPEECH = frozenset("名动量形副连介代助数叹")
SENSE_NUMBERS = {"¹": 1, "²": 2, "³": 3, "⁴": 4}
PATTERN_MARK = "…"
ALTERNATIVE_SEPARATOR = "｜"

WORD_LINE = re.compile(r"^\d+ (\S+)$")
CHARACTER_LINE = re.compile(r"^\d+\t(\S)$")
# A bracket note at the very end: 白（形）, 们（朋友们）
END_NOTE = re.compile(r"^(.+?)（([^）]+)）$")
# A bracket in the middle marks an optional character: 有（一）些
OPTIONAL_PART = re.compile(r"^(.+?)（([^）]+)）(.+)$")


class HskWord(TypedDict):
    simplified: str
    hsk_level: int
    parts_of_speech: list[str]
    example: str | None
    sense: int | None
    is_pattern: bool
    original: str


class HskCharacter(TypedDict):
    character: str
    hsk_level: int
    handwriting: str | None


def split_end_note(entry: str) -> tuple[str, list[str], str | None]:
    """Entry text in ('分（名、量）'), (word, parts of speech, example) out.

    A note made only of part-of-speech abbreviations becomes the parts of
    speech ('分', ['名', '量'], None); any other note is an example word
    ('们（朋友们）' -> ('们', [], '朋友们')). No note: (entry, [], None).
    """
    match = END_NOTE.match(entry)
    if match is None:
        return entry, [], None
    word, note = match.groups()
    parts = note.split("、")
    if all(part in PARTS_OF_SPEECH for part in parts):
        return word, parts, None
    return word, [], note


def split_sense(word: str) -> tuple[str, int | None]:
    """Word in ('面¹'), (word without the number, sense number) out ('面', 1)."""
    if word and word[-1] in SENSE_NUMBERS:
        return word[:-1], SENSE_NUMBERS[word[-1]]
    return word, None


def expand_forms(word: str) -> list[str]:
    """Word with alternatives in, every accepted form out.

    '爸爸｜爸' -> ['爸爸', '爸'];  '有（一）些' -> ['有些', '有一些'];  '门' -> ['门'].
    """
    if ALTERNATIVE_SEPARATOR in word:
        return word.split(ALTERNATIVE_SEPARATOR)
    match = OPTIONAL_PART.match(word)
    if match is not None:
        before, optional, after = match.groups()
        return [before + after, before + optional + after]
    return [word]


def parse_word_entry(entry: str, hsk_level: int) -> list[HskWord]:
    """One word-list entry ('长（秘书长）') and its level in, one record per form out."""
    word, parts_of_speech, example = split_end_note(entry)
    word, sense = split_sense(word)
    return [
        {
            "simplified": form,
            "hsk_level": hsk_level,
            "parts_of_speech": parts_of_speech,
            "example": example,
            "sense": sense,
            "is_pattern": PATTERN_MARK in form,
            "original": entry,
        }
        for form in expand_forms(word)
    ]


def parse_hsk_words(text: str) -> list[HskWord]:
    """Whole wordlist.txt text in, word records out, in file order.

    Raises ValueError (with the line number) for an entry before the first
    level heading or a line that is neither header, heading nor entry.
    """
    words: list[HskWord] = []
    level: int | None = None
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped in WORD_LEVEL_HEADINGS:
            level = WORD_LEVEL_HEADINGS[stripped]
            continue
        match = WORD_LINE.match(stripped)
        if match is None:
            raise ValueError(f"line {line_number}: malformed HSK word line {line!r}")
        if level is None:
            raise ValueError(f"line {line_number}: word before any level heading")
        words.extend(parse_word_entry(match.group(1), level))
    return words


def parse_hsk_characters(text: str) -> list[HskCharacter]:
    """Whole charlist.txt text in, one record per character out, in level order.

    The handwriting lists at the end set each character's 'handwriting' stage
    (earliest stage wins). Raises ValueError (with the line number) for a
    malformed line, an entry before any heading, a character listed at two
    levels, or a handwriting character that has no level.
    """
    characters: dict[str, HskCharacter] = {}
    level: int | None = None
    handwriting: str | None = None
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip("\r\n ")
        if not stripped or stripped.startswith("#"):
            continue
        if stripped in CHARACTER_LEVEL_HEADINGS:
            level, handwriting = CHARACTER_LEVEL_HEADINGS[stripped], None
            continue
        if stripped in HANDWRITING_HEADINGS:
            level, handwriting = None, HANDWRITING_HEADINGS[stripped]
            continue
        match = CHARACTER_LINE.match(stripped)
        if match is None:
            raise ValueError(f"line {line_number}: malformed HSK character line {line!r}")
        character = match.group(1)
        if handwriting is not None:
            if character not in characters:
                raise ValueError(f"line {line_number}: {character} has no HSK level")
            if characters[character]["handwriting"] is None:
                characters[character]["handwriting"] = handwriting
        elif level is not None:
            if character in characters:
                raise ValueError(f"line {line_number}: {character} listed twice")
            characters[character] = {
                "character": character,
                "hsk_level": level,
                "handwriting": None,
            }
        else:
            raise ValueError(f"line {line_number}: character before any heading")
    return list(characters.values())
