"""Parse the 1985 普通话异读词审音表 (Wikisource wikitext) into readings per character.

The table is the official mainland ruling on characters with disputed
readings. It doesn't list every reading of a character, only the disputed
ones, in three kinds of entry:

  期 qī（统读）                 one reading in every word ("uniform")
  场（一）chǎng / ～合 ～所 ...  several readings, each with example words
  （二）cháng / 外～ ～院 一～雨  (～ stands for the character: 一场雨)
  结（除“～实”念jiē之外，其他都念jié）
                                a rule: the listed words read jiē, all
                                others jié

Readings are stored with tone numbers (chǎng -> chang3; chang -> chang5).
"""

from __future__ import annotations

import re
from typing import Literal, TypedDict

from pipeline.pinyin import tone_marks_to_number

PINYIN = r"[a-zA-Zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜüê]+"
NUMBERED = re.compile(r"^\s*（[一二三四五六]）")
RULE = re.compile(
    rf"^（除(?P<exceptions>.+?)(?:念|读)(?P<exception_reading>{PINYIN})(?:之)?外，"
    rf"(?:其他|其余)?(?:都|一律)(?:念|读)(?P<default>{PINYIN})）"
)
# Wikisource's script-conversion markup: -{zh-hans:圩;zh-hant:墟}- or -{着}-.
CONVERSION = re.compile(r"-\{(?:zh-hans:(?P<simplified>[^;}]*);[^}]*|(?P<plain>[^}]*))\}-")
# Lines that start with a character but aren't a new entry. 尿尿 (niào suī)
# uses both readings of 尿, so it can't be stored one reading per character.
SKIPPED_LINES = ("尿（niào）　～",)


class ShenyinReading(TypedDict):
    reading: str  # tone number: "chang2"
    register: str  # "文" (literary), "语" (colloquial) or ""
    words: list[str]  # example words with this reading: ["外场", "场院", "一场雨"]


class ShenyinEntry(TypedDict):
    character: str
    # "uniform": one reading in every word, no exceptions (期 qī 统读).
    # "rule": one reading except in the listed words (结: jiē in 结实, else jié).
    # "listed": readings only for the listed words (场 cháng in 一场雨).
    kind: Literal["uniform", "rule", "listed"]
    # The reading for every word not listed: 期 -> "qi1", 结 -> "jie2", 场 -> None.
    default_reading: str | None
    readings: list[ShenyinReading]


def clean_line(line: str) -> str:
    """One wikitext line in, plain text out: no comments, conversion markup or <br />."""
    line = re.sub(r"<!--.*?-->", "", line)
    line = CONVERSION.sub(lambda m: m.group("simplified") or m.group("plain") or "", line)
    return line.replace("<br />", "").rstrip()


def to_tone_number(pinyin: str) -> str:
    """A reading as written in the table in, tone-number form out (chǎng -> chang3).

    A doubled reading like mòmò (for 脉脉) is one syllable per character, so
    one half is kept (mo4). Any other several-syllable reading raises
    ValueError (from tone_marks_to_number).
    """
    pinyin = pinyin.lower()
    half = len(pinyin) // 2
    if len(pinyin) % 2 == 0 and pinyin[:half] == pinyin[half:]:
        pinyin = pinyin[:half]
    return tone_marks_to_number(pinyin)


def example_words(text: str, character: str) -> list[str]:
    """Text after a reading and its character in, the example words out.

    ～ stands for the character: "外～　～院　一～雨" with 场 -> 外场, 场院, 一场雨.
    Quoted words count too (如“纸很～” -> 纸很薄). Notes in brackets are
    dropped (一～（曝）十寒 -> 一暴十寒).
    """
    quoted = re.findall(r"“([^”]*)”", text)
    rest = re.sub(r"“[^”]*”", " ", text)
    rest = re.sub(r"（[^）]*）|〔[^〕]*〕|\[[^\]]*\]|\([^)]*\)", "", rest)
    words: list[str] = []
    for token in quoted + re.split(r"[\s　、，。；：]+", rest):
        word = "".join(c for c in token.replace("～", character) if "一" <= c <= "鿿")
        if character in word and 2 <= len(word) <= 8 and word not in words:
            words.append(word)
    return words


def new_reading(text: str, character: str) -> tuple[ShenyinReading, str] | None:
    """Text holding a reading in; (the reading, the text after it) out, or None if there's no pinyin."""
    match = re.search(PINYIN, text)
    if match is None:
        return None
    register = "文" if "（文）" in text else "语" if "（语）" in text else ""
    after = text[match.end() :]
    reading: ShenyinReading = {
        "reading": to_tone_number(match.group()),
        "register": register,
        "words": example_words(after, character),
    }
    return reading, after


def parse_entry_line(line: str) -> ShenyinEntry:
    """A line starting with a character in, a new entry out.

    Handles 期 qī（统读）, 场（一）chǎng, 络 luò～腮胡子 (example on the same
    line), 谁 shéi，又音shuí, and rules like 结（除“～实”念jiē之外，其他都念jié）.
    """
    character, rest = line[0], line[1:].strip()
    rule = RULE.match(rest)
    if rule:
        exception: ShenyinReading = {
            "reading": to_tone_number(rule.group("exception_reading")),
            "register": "",
            "words": example_words(rule.group("exceptions"), character),
        }
        default = to_tone_number(rule.group("default"))
        return {
            "character": character,
            "kind": "rule",
            "default_reading": default,
            "readings": [exception, {"reading": default, "register": "", "words": []}],
        }
    entry: ShenyinEntry = {
        "character": character,
        "kind": "listed",
        "default_reading": None,
        "readings": [],
    }
    main, _, also = rest.partition("又音")
    found = new_reading(main, character)
    if found is not None:
        reading, _ = found
        entry["readings"].append(reading)
        if "统读" in main:
            entry["kind"] = "uniform"
            entry["default_reading"] = reading["reading"]
    for other in re.findall(PINYIN, also):
        entry["readings"].append({"reading": to_tone_number(other), "register": "", "words": []})
    return entry


def parse_shenyin(text: str) -> dict[str, ShenyinEntry]:
    """Whole 审音表 wikitext in, one entry per character out.

    Raises ValueError on text before the first entry, a numbered line without
    pinyin, or a character listed twice.
    """
    entries: dict[str, ShenyinEntry] = {}
    current: ShenyinEntry | None = None
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        if raw_line.startswith(("{", "|", "}", "=", "[")) or not raw_line.strip():
            continue
        line = clean_line(raw_line)
        if not line or line in SKIPPED_LINES:
            continue
        if "一" <= line[0] <= "鿿":
            entry = parse_entry_line(line)
            if entry["character"] in entries:
                raise ValueError(f"line {line_number}: {entry['character']} is listed twice")
            entries[entry["character"]] = entry
            current = entry
            continue
        if current is None:
            raise ValueError(f"line {line_number}: text before the first entry: {line!r}")
        if NUMBERED.match(line):
            found = new_reading(NUMBERED.sub("", line), current["character"])
            if found is None:
                raise ValueError(f"line {line_number}: numbered reading without pinyin: {line!r}")
            current["readings"].append(found[0])
        elif current["readings"]:
            words = example_words(line, current["character"])
            current["readings"][-1]["words"] += [w for w in words if w not in current["readings"][-1]["words"]]
    return entries
