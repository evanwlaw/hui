"""Parse CC-CEDICT text into one record per dictionary line.

Line format:  Traditional Simplified [pin1 yin1] /definition 1/definition 2/
Example:      長 长 [zhang3] /chief/head/elder/

Each line becomes one record, so a character with several readings
(行 hang2 / heng2 / xing2) gives several records. Merging happens later.

Notes:
- Only the pinyin field is normalized (u: -> ü). Cross-references inside
  definitions, like 綠帽子|绿帽子[lu:4 mao4 zi5], are left as written; a later
  step that parses them must run normalize_pinyin on them too.
- Callers should decode the file as UTF-8. The current file has no byte-order
  mark; if one appeared, line 1 would fail loudly as malformed.
"""

from __future__ import annotations

import re
from typing import TypedDict

CEDICT_LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/$")

# Phrases where "/" is part of a definition, not a separator between
# definitions. Found by checking the real file (畝 "1/15 hectare"). A plain
# digit rule doesn't work: 兩千年 "/the year 2000/2000 years/" is a real split.
SLASH_PHRASES = ("1/15 hectare",)
_PLACEHOLDER = "\x00"


class CedictEntry(TypedDict):
    traditional: str
    simplified: str
    pinyin: str
    definitions: list[str]


def normalize_pinyin(pinyin: str) -> str:
    """CC-CEDICT pinyin in ('nu:3', 'Lu:3'), pinyin with ü out ('nü3', 'Lü3')."""
    return pinyin.replace("u:", "ü").replace("U:", "Ü")


def split_definitions(raw: str) -> list[str]:
    """Text between the outer slashes in ('a/b'), list of definitions out (['a', 'b']).

    A slash inside a phrase from SLASH_PHRASES is kept, not split on.
    """
    for phrase in SLASH_PHRASES:
        raw = raw.replace(phrase, phrase.replace("/", _PLACEHOLDER))
    return [piece.replace(_PLACEHOLDER, "/") for piece in raw.split("/")]


def parse_line(line: str) -> CedictEntry | None:
    """One CC-CEDICT line in, one entry out (None for comments and blank lines).

    Raises ValueError if the line isn't a comment and doesn't match the format,
    or if any definition is empty (as in '//' or '/a//b/').
    """
    line = line.rstrip()
    if not line or line.startswith("#"):
        return None
    match = CEDICT_LINE.match(line)
    if match is None:
        raise ValueError(f"Malformed CC-CEDICT line: {line!r}")
    traditional, simplified, pinyin, raw_definitions = match.groups()
    definitions = split_definitions(raw_definitions)
    if "" in definitions:
        raise ValueError(f"Malformed CC-CEDICT line (empty definition): {line!r}")
    return {
        "traditional": traditional,
        "simplified": simplified,
        "pinyin": normalize_pinyin(pinyin),
        "definitions": definitions,
    }


def parse_cedict(text: str) -> list[CedictEntry]:
    """Whole CC-CEDICT text in, list of entries out, in file order.

    Raises ValueError naming the line number of the first malformed line.
    """
    entries: list[CedictEntry] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        try:
            entry = parse_line(line)
        except ValueError as error:
            raise ValueError(f"line {line_number}: {error}") from error
        if entry is not None:
            entries.append(entry)
    return entries
