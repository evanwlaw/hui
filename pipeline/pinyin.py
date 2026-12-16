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
