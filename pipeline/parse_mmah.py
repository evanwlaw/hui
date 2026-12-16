"""Parse Make Me a Hanzi dictionary.txt into one record per character.

Each line of the file is a JSON object, for example:
  {"character":"清","definition":"clean, pure; ...","pinyin":["qīng"],
   "decomposition":"⿰氵青","etymology":{"type":"pictophonetic","phonetic":"青",
   "semantic":"氵","hint":"water"},"radical":"氵","matches":[...]}

Notes:
- Simplified and traditional forms are separate entries (们 and 們) with no link
  between them. The merge step links them using CC-CEDICT.
- Readings are incomplete (行 has only xíng, 长 only zhǎng). CC-CEDICT is the
  source of truth for pronunciations; this pinyin is a fallback.
- "？" in a decomposition means an unknown component (长 is "⿻？一"). It is kept.
- "matches" (stroke-to-component mapping for the stroke graphics) is dropped.
- Optional fields missing from the source become None.
"""

from __future__ import annotations

import json
from typing import Any, TypedDict

from pipeline.pinyin import tone_marks_to_number


class MmahEntry(TypedDict):
    character: str
    definition: str | None
    pinyin: list[str]
    decomposition: str
    radical: str
    etymology_type: str | None
    phonetic: str | None
    semantic: str | None
    hint: str | None


def entry_from_json(data: dict[str, Any]) -> MmahEntry:
    """One decoded JSON object in, one entry out (pinyin as tone numbers).

    Raises ValueError if 'character', 'decomposition' or 'radical' is missing.
    """
    for key in ("character", "decomposition", "radical"):
        if not isinstance(data.get(key), str):
            raise ValueError(f"Make Me a Hanzi entry has no {key!r}: {data!r}")
    etymology = data.get("etymology") or {}
    return {
        "character": data["character"],
        "definition": data.get("definition"),
        "pinyin": [tone_marks_to_number(reading) for reading in data.get("pinyin", [])],
        "decomposition": data["decomposition"],
        "radical": data["radical"],
        "etymology_type": etymology.get("type"),
        "phonetic": etymology.get("phonetic"),
        "semantic": etymology.get("semantic"),
        "hint": etymology.get("hint"),
    }


def parse_line(line: str) -> MmahEntry | None:
    """One line of dictionary.txt in, one entry out (None for a blank line).

    Raises ValueError if the line isn't a JSON object or lacks required fields.
    """
    if not line.strip():
        return None
    try:
        data = json.loads(line)
    except json.JSONDecodeError as error:
        raise ValueError(f"Not valid JSON: {line!r}") from error
    if not isinstance(data, dict):
        raise ValueError(f"Not a JSON object: {line!r}")
    return entry_from_json(data)


def parse_mmah(text: str) -> list[MmahEntry]:
    """Whole dictionary.txt text in, list of entries out, in file order.

    Raises ValueError naming the line number of the first bad line.
    """
    entries: list[MmahEntry] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        try:
            entry = parse_line(line)
        except ValueError as error:
            raise ValueError(f"line {line_number}: {error}") from error
        if entry is not None:
            entries.append(entry)
    return entries
