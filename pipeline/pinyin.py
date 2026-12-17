"""Pinyin helpers: convert between tone marks (qīng) and tone numbers (qing1)."""

from __future__ import annotations

import unicodedata

# Combining marks that Unicode NFD splits off a vowel, mapped to their tone.
# NFD turns "ī" into "i" + U+0304, so the tone is a separate character we can find.
TONE_MARKS = {
    "̄": "1",  # macron      ā
    "́": "2",  # acute       á
    "̌": "3",  # caron       ǎ
    "̀": "4",  # grave       à
}
NEUTRAL_TONE = "5"


def tone_marks_to_number(syllable: str) -> str:
    """One pinyin syllable with a tone mark in ('qīng', 'nǚ', 'men'), tone-number form out ('qing1', 'nü3', 'men5').

    A syllable with no tone mark is neutral tone (5). The ü in nǚ/lǜ is kept.
    Raises ValueError for an empty syllable or one with more than one tone mark.
    """
    if not syllable:
        raise ValueError("Empty pinyin syllable")
    decomposed = unicodedata.normalize("NFD", syllable)
    tones = [TONE_MARKS[char] for char in decomposed if char in TONE_MARKS]
    if len(tones) > 1:
        raise ValueError(f"More than one tone mark in {syllable!r}")
    letters = "".join(char for char in decomposed if char not in TONE_MARKS)
    tone = tones[0] if tones else NEUTRAL_TONE
    return unicodedata.normalize("NFC", letters) + tone


# Tone number -> combining mark (the inverse of TONE_MARKS).
COMBINING_MARKS = {tone: mark for mark, tone in TONE_MARKS.items()}


def number_to_tone_marks(syllable: str) -> str:
    """One tone-number syllable in ('qing3', 'nü3', 'Zhong1', 'men5', 'r5'), its
    tone-mark spelling out ('qǐng', 'nǚ', 'Zhōng', 'men', 'r').

    The mark goes on a or e if present, on the o of "ou", otherwise on the last
    vowel; a syllable without vowels (m2, hng5) takes it on its first m or n.
    Anything not ending in a tone digit (a Latin letter such as "T") is returned
    unchanged.
    """
    if not syllable or not syllable[-1].isdigit():
        return syllable
    letters, tone = syllable[:-1], syllable[-1]
    if tone not in COMBINING_MARKS:
        return letters
    lower = letters.lower()
    if "a" in lower:
        position = lower.index("a")
    elif "e" in lower:
        position = lower.index("e")
    elif "ou" in lower:
        position = lower.index("o")
    else:
        vowels = [index for index, char in enumerate(lower) if char in "aeiouü"]
        nasals = [index for index, char in enumerate(lower) if char in "mn"]
        if not vowels and not nasals:
            return letters
        position = vowels[-1] if vowels else nasals[0]
    marked = letters[: position + 1] + COMBINING_MARKS[tone] + letters[position + 1 :]
    return unicodedata.normalize("NFC", marked)


# Characters before or after which 一 keeps its dictionary tone: counting
# digits (一一, 十一), ordinals (第一) and dates (一月, 一号).
YI_UNCHANGED_BEFORE = set("第〇零一二三四五六七八九十")
YI_UNCHANGED_AFTER = set("〇零一二三四五六七八九十月号")


def spoken_tones(word: str, syllables: list[str], lexical: list[str | None]) -> list[str]:
    """A word, its tone-number syllables (one per character) and each character's
    own reading in it (its character_readings) in; the syllables as spoken out,
    with the regular tone changes of 一 and 不 applied.

    不 bu4 becomes bu2 before a fourth tone (不是 bú shì). 一 yi1 becomes yi2
    before a fourth tone and yi4 before any other tone (一样 yí yàng, 一起 yì
    qǐ), except at the end of a word, in counting (一一, 十一), ordinals (第一)
    and dates (一月). A following neutral syllable counts by its character's own
    tone (一个 yi1 ge5, 个 ge4 -> yí ge). For display and audio only: stored
    readings keep dictionary tones. Syllables that don't line up with the
    characters are returned unchanged.
    """
    if len(syllables) != len(word):
        return list(syllables)
    spoken = list(syllables)
    for index, (character, syllable) in enumerate(zip(word, syllables)):
        if index + 1 >= len(word) or syllable.lower() not in {"bu4", "yi1"}:
            continue
        following = syllables[index + 1]
        if following.endswith("5") and index + 1 < len(lexical) and lexical[index + 1]:
            following = lexical[index + 1]  # type: ignore[assignment]
        tone = following[-1] if following and following[-1].isdigit() else None
        if tone is None or tone == "5":
            continue
        if character == "不" and syllable.lower() == "bu4" and tone == "4":
            spoken[index] = syllable[:-1] + "2"
        elif character == "一" and syllable.lower() == "yi1":
            before = word[index - 1] if index > 0 else ""
            if before in YI_UNCHANGED_BEFORE or word[index + 1] in YI_UNCHANGED_AFTER:
                continue
            spoken[index] = syllable[:-1] + ("2" if tone == "4" else "4")
    return spoken


def display_pinyin(word: str, pinyin: str, lexical: list[str | None]) -> str:
    """A word, its tone-number pinyin ('bu4 shi4') and its character readings in;
    the pinyin as a learner should see and hear it out ('bú shì')."""
    syllables = pinyin.split()
    return " ".join(number_to_tone_marks(syllable) for syllable in spoken_tones(word, syllables, lexical))
