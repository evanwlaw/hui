"""How the app may use each word: curation/fragments.tsv applied to the word records.

Whether a phrase is real Mandarin and whether it makes a good flashcard are
separate questions. The frequency list contains pieces cut across word
boundaries (了以 = …了 + 以…), misspellings (自已 for 自己), names, and
phrases whose reading depends on the sentence (一场 cháng / chǎng). Each row
of curation/fragments.tsv says what such a phrase is (kind), whether it is
real Mandarin (valid), and how the app may use it (use):

  contextual  searchable; exercises only inside a sentence
  reference   searchable, no exercises
  excluded    never shown; only for phrases that aren't real Mandarin
              (segmentation errors, misspellings)

Words not listed are "standalone": normal flashcards. A misspelling or
variant spelling names its standard_form (自已 -> 自己), so a search for it
can lead to the right word without treating the two as the same.
A CC-CEDICT word is never excluded: its dictionary meaning stays available
even when its corpus frequency comes mostly from segmentation errors.
"""

from __future__ import annotations

import csv
import io
from typing import Literal, TypedDict

from pipeline.merge import LearningUse, WordRecord

HEADER = ["word", "rank", "kind", "valid", "use", "standard_form", "why"]
KINDS = {
    "segmentation error",  # not a unit of Mandarin: 了以, 地将
    "misspelling",  # 自已 for 自己
    "spelling variant",  # a real but non-standard spelling: 什麽, 彷佛, 特的
    "construction",  # grammatical pattern, clear only in a sentence: 之日起
    "colloquial expression",  # spoken usage that needs a sentence: 都值
    "context reading",  # reading depends on meaning: 一场 cháng / chǎng
    "dictionary word",  # real entry, rare sense; corpus hits are mostly pieces: 时会
    "proper name",  # 应勇, 康师傅
    "slang",  # 撸点
}
NOT_MANDARIN = {"segmentation error", "misspelling"}
USES: tuple[LearningUse, ...] = ("contextual", "reference", "excluded")
ExerciseUse = Literal["none", "in a sentence", "standalone"]


class LearningRow(TypedDict):
    kind: str
    valid: bool
    use: LearningUse
    standard_form: str | None
    why: str


def parse_learning_uses(text: str) -> dict[str, LearningRow]:
    """curation/fragments.tsv text in; per word, what it is and how the app may use it out.

    Lines starting with # are comments. Raises ValueError on a wrong header,
    a wrong column count, a word listed twice, an unknown kind or use, valid
    not yes/no, a valid phrase marked excluded (or the reverse), or a
    standard_form on a row that isn't a misspelling or spelling variant
    (a misspelling must have one).
    """
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    if not lines or lines[0].split("\t") != HEADER:
        raise ValueError(f"learning-use file must start with: {chr(9).join(HEADER)}")
    rows: dict[str, LearningRow] = {}
    for row in csv.reader(io.StringIO("\n".join(lines[1:])), delimiter="\t", quoting=csv.QUOTE_NONE):
        if len(row) != len(HEADER):
            raise ValueError(f"learning uses: expected {len(HEADER)} tab-separated columns: {row}")
        word, _, kind, valid, use, standard_form, why = (cell.strip() for cell in row)
        if word in rows:
            raise ValueError(f"learning uses: {word} is listed twice")
        if kind not in KINDS:
            raise ValueError(f"learning uses: unknown kind for {word}: {kind!r}")
        if valid not in ("yes", "no") or use not in USES:
            raise ValueError(f"learning uses: bad valid or use for {word}: {valid!r}, {use!r}")
        if (kind in NOT_MANDARIN) != (valid == "no") or (valid == "no") != (use == "excluded"):
            raise ValueError(
                f"learning uses: {word}: only segmentation errors and misspellings are"
                " not valid, and only they are excluded"
            )
        if standard_form and kind not in ("misspelling", "spelling variant"):
            raise ValueError(f"learning uses: {word}: standard_form is only for spellings")
        if kind == "misspelling" and not standard_form:
            raise ValueError(f"learning uses: misspelling {word} needs a standard_form")
        rows[word] = {
            "kind": kind,
            "valid": valid == "yes",
            "use": use,  # type: ignore[typeddict-item]  # checked against USES above
            "standard_form": standard_form or None,
            "why": why,
        }
    return rows


def apply_learning_uses(words: list[WordRecord], rows: dict[str, LearningRow]) -> list[WordRecord]:
    """Word records and the parsed learning-use rows in; records with learning_use
    and standard_form set out (unlisted words stay standalone).

    Raises ValueError if a row names a word that isn't in the vocabulary, a
    standard_form isn't in the vocabulary or is itself excluded (the redirect
    would lead nowhere), or a CC-CEDICT word is excluded.
    """
    by_word = {word["simplified"]: word for word in words}
    problems = [f"{word}: not in the vocabulary" for word in rows if word not in by_word]
    for word, row in rows.items():
        if row["standard_form"] and row["standard_form"] not in by_word:
            problems.append(f"{word}: standard_form {row['standard_form']} not in the vocabulary")
        if row["use"] == "excluded" and word in by_word and by_word[word]["in_dictionary"]:
            problems.append(f"{word}: a CC-CEDICT word can't be excluded")
        target = by_word.get(row["standard_form"] or "")
        if target and rows.get(target["simplified"], {}).get("use") == "excluded":
            problems.append(f"{word}: standard_form {target['simplified']} is itself excluded")
    if problems:
        raise ValueError(f"learning uses: {problems}")
    return [
        {**word, "learning_use": rows[word["simplified"]]["use"], "standard_form": rows[word["simplified"]]["standard_form"]}
        if word["simplified"] in rows
        else word
        for word in words
    ]


def pronunciation_exercise(word: WordRecord) -> ExerciseUse:
    """A settled word record in; where it may appear in graded pronunciation exercises out.

    "none" for excluded and reference words, and for any word whose reading
    is still unverified (the review queue); "in a sentence" for contextual
    words (一场 cháng / chǎng); "standalone" otherwise.
    """
    if word["learning_use"] in ("excluded", "reference") or word["pronunciation_status"] == "unverified":
        return "none"
    return "in a sentence" if word["learning_use"] == "contextual" else "standalone"


def spelling_redirects(words: list[WordRecord]) -> dict[str, str]:
    """Word records in; {spelling: standard form} out, for every misspelling and variant.

    Hidden (excluded) misspellings are included on purpose: the word itself is
    never shown, but a search for 自已 should still lead to 自己.
    """
    return {word["simplified"]: word["standard_form"] for word in words if word["standard_form"]}
