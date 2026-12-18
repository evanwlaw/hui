"""How much text each lesson order makes readable (roadmap Phase 2).

HUIYI teaches character readings through words, in word-frequency order
(pipeline/mvp.py, build_lessons). The usual alternative teaches characters
in character-frequency order. This script compares the two on one measure:
after k character readings are taught, what share of the corpus's word
tokens are words whose every (character, reading) pair has been taught.

  readable share(k) = sum of per_million over words whose readings are all
                      taught after k readings / sum of per_million over the
                      words in the denominator

Two denominators are reported:
  lesson words  the eligible top words the lessons are built from
  all words     every ranked word in words.json; a word with an unmatched
                character reading never counts as readable

The baseline orders readings by how many tokens use them: a reading's
weight is the summed per_million of the eligible words that contain it.
This is the usual character-frequency order, not an optimum: a word counts
only once all its readings are taught, so teaching a frequent word's
readings together (as HUIYI does) can reach more text sooner, and does at
the first checkpoints. Finding the best order is a hard combinatorial
problem; the baseline is a reference point, not a bound. The measure
counts tokens of readable words. It does not say a learner can read them, and it ignores
sentence context.

Run: python -m pipeline.evaluate_order [--input data/build]
Prints a table; writes nothing.
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path
from typing import Any

from pipeline.build import OUTPUT_DIR
from pipeline.mvp import Pair, Settings, build_lessons, ineligible_reason, reading_pairs

CHECKPOINTS = (10, 30, 100, 300, 1000)


def frequency_order_steps(words: list[dict[str, Any]]) -> list[list[Pair]]:
    """Eligible words in; the baseline's steps out: one reading per step, the
    readings used by the most word tokens first (ties by character, then pinyin)."""
    weight: dict[Pair, float] = collections.Counter()
    for word in words:
        for pair in reading_pairs(word):
            weight[pair] += word["per_million"] or 0.0
    return [[pair] for pair in sorted(weight, key=lambda pair: (-weight[pair], pair))]


def readable_curve(steps: list[list[Pair]], words: list[tuple[list[Pair], float]]) -> list[tuple[int, float]]:
    """Teaching steps (the readings each step introduces) and words (their
    reading pairs and token weight) in; after each step, (readings taught so
    far, readable token weight) out. Linear in the total number of pairs."""
    missing = [len(set(pairs)) if pairs else -1 for pairs, _ in words]
    waiting: dict[Pair, list[int]] = collections.defaultdict(list)
    for index, (pairs, _) in enumerate(words):
        for pair in set(pairs):
            waiting[pair].append(index)
    taught = 0
    readable = 0.0
    curve: list[tuple[int, float]] = []
    for step in steps:
        for pair in step:
            taught += 1
            for index in waiting.pop(pair, []):
                missing[index] -= 1
                if missing[index] == 0:
                    readable += words[index][1]
        curve.append((taught, readable))
    return curve


def share_at(curve: list[tuple[int, float]], readings: int, total: float) -> float:
    """A readable curve, a number of readings and the denominator in; the share
    readable once at most that many readings are taught (a lesson teaching two
    readings at once counts only when both are in)."""
    best = 0.0
    for taught, readable in curve:
        if taught > readings:
            break
        best = readable
    return best / total if total else 0.0


def polyphone_lessons(lessons: list[dict[str, Any]], characters: tuple[str, ...] = ("行", "长", "了")) -> dict[str, list[tuple[str, int, str]]]:
    """Lessons in; for each character, (reading, lesson number, anchor word) for every lesson teaching it."""
    found: dict[str, list[tuple[str, int, str]]] = {character: [] for character in characters}
    for lesson in lessons:
        for reading in lesson["new"]:
            if reading["character"] in found:
                found[reading["character"]].append((reading["pinyin"], lesson["number"], lesson["word"]))
    return found


def evaluate(exported: list[dict[str, Any]], settings: Settings = Settings()) -> dict[str, Any]:
    """The export's words in; the comparison and the lesson checks out."""
    ranked = sorted((word for word in exported if word["frequency_rank"]), key=lambda word: word["frequency_rank"])
    eligible = [word for word in ranked if ineligible_reason(word, settings) is None]
    lessons = build_lessons(eligible)
    taught = [(reading["character"], reading["pinyin"]) for lesson in lessons for reading in lesson["new"]]
    used = {pair for word in eligible for pair in reading_pairs(word)}
    lesson_words = [(reading_pairs(word), word["per_million"] or 0.0) for word in eligible]
    all_words = [(reading_pairs(word), word["per_million"] or 0.0) for word in ranked]
    orders = {"HUIYI (word frequency)": [[(r["character"], r["pinyin"]) for r in lesson["new"]] for lesson in lessons],
              "Character frequency": frequency_order_steps(eligible)}
    checkpoints = [k for k in CHECKPOINTS if k < len(taught)] + [len(taught)]
    rows: dict[str, dict[str, list[float]]] = {}
    for name, steps in orders.items():
        rows[name] = {}
        for label, words in (("lesson words", lesson_words), ("all words", all_words)):
            curve = readable_curve(steps, words)
            total = sum(weight for _, weight in words)
            rows[name][label] = [share_at(curve, k, total) for k in checkpoints]
    huiyi_curve = readable_curve(orders["HUIYI (word frequency)"], lesson_words)
    lesson_total = sum(weight for _, weight in lesson_words)
    by_lessons = {k: huiyi_curve[k - 1][1] / lesson_total for k in (10, 30, 100, 300) if k <= len(lessons)}
    return {
        "lessons": len(lessons),
        "readings": len(taught),
        "every_reading_taught_once": len(taught) == len(set(taught)) and set(taught) == used,
        "checkpoints": checkpoints,
        "rows": rows,
        "huiyi_by_lessons": by_lessons,
        "polyphones": polyphone_lessons(lessons),
    }


def report(result: dict[str, Any]) -> str:
    """The evaluation in; a plain-text report out."""
    lines = [
        f"{result['lessons']} lessons teach {result['readings']} readings; "
        f"each eligible reading taught exactly once: {result['every_reading_taught_once']}",
        "",
        "Share of word tokens readable after k readings are taught",
    ]
    header = "order / denominator".ljust(42) + "".join(f"k={k}".rjust(9) for k in result["checkpoints"])
    lines.append(header)
    for name, by_denominator in result["rows"].items():
        for label, shares in by_denominator.items():
            lines.append(f"{name}, {label}".ljust(42) + "".join(f"{share:9.1%}" for share in shares))
    lines += ["", "HUIYI after k lessons (lesson words): " + ", ".join(f"{k}: {share:.1%}" for k, share in result["huiyi_by_lessons"].items())]
    lines += ["", "Polyphonic characters (reading, lesson, anchor):"]
    for character, found in result["polyphones"].items():
        lines.append(f"  {character}: " + "; ".join(f"{pinyin} lesson {number} {word}" for pinyin, number, word in found))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare HUIYI's lesson order with character-frequency order.")
    parser.add_argument("--input", type=Path, default=OUTPUT_DIR, help="folder with words.json (default data/build)")
    arguments = parser.parse_args(argv)
    exported = json.loads((arguments.input / "words.json").read_text("utf-8"))
    print(report(evaluate(exported)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
