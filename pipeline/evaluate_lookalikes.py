"""How well the lookalike ranking finds confusable characters (roadmap Phase 4b).

For each pair in curation/lookalike_eval.tsv, in each direction (晴 → 睛
and 睛 → 晴), the trial succeeds if the second character is among the
first five lookalikes of the first, ranked among every taught character.
Recall at 5 is the share of successful trials.

Two baselines rank the same candidates:
  random          any other taught character; expected recall 5 / (n - 1)
  nearest lesson  characters taught in the nearest lessons, the rule choice
                  cards used before lookalikes (similar frequency)

The evaluation pairs were chosen by people and are never read by the
build; the curated pairs (curation/lookalikes.tsv) are used by the ranking
and must not overlap them.

Run: python -m pipeline.evaluate_lookalikes [--build DIR] [--mvp DIR]
Prints a report; writes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pipeline.build import OUTPUT_DIR
from pipeline.lookalikes import LOOKALIKES_PATH, decompositions, parse_lookalikes, radicals_of, similar
from pipeline.resolve_pronunciations import REPOSITORY

EVAL_PATH = REPOSITORY / "curation" / "lookalike_eval.tsv"
TOP = 5


def parse_eval(text: str) -> list[tuple[str, str]]:
    """lookalike_eval.tsv's text in; its pairs out."""
    rows = [line.split("\t") for line in text.splitlines() if line and not line.startswith("#")]
    if not rows or rows[0] != ["character", "lookalike"]:
        raise ValueError("lookalike_eval.tsv: expected header character, lookalike")
    return [(row[0], row[1]) for row in rows[1:]]


def first_lesson(record: dict[str, Any]) -> int:
    return min(reading["lesson"] for reading in record["readings"] if reading["lesson"] is not None)


def nearest_lessons(lesson_characters: list[dict[str, Any]], count: int = TOP) -> dict[str, list[str]]:
    """The app's character records in; for each, the characters first taught
    in the nearest lessons (earlier first on a tie)."""
    lessons = {record["simplified"]: first_lesson(record) for record in lesson_characters}
    return {
        character: sorted((other for other in lessons if other != character), key=lambda other: (abs(lessons[other] - lesson), lessons[other]))[:count]
        for character, lesson in lessons.items()
    }


def recall(ranked: dict[str, list[str]], pairs: list[tuple[str, str]], top: int = TOP) -> tuple[int, int]:
    """Rankings and the pairs in; (successful trials, trials) out, both
    directions of each pair."""
    trials = [(a, b) for pair in pairs for a, b in (pair, pair[::-1])]
    return sum(b in ranked.get(a, [])[:top] for a, b in trials), len(trials)


def evaluate(lesson_characters: list[dict[str, Any]], components: dict[str, dict[str, Any]], curated: list[tuple[str, str]], pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """The app's character records, hanzi_components.json, curated and
    evaluation pairs in; the results out."""
    characters = [record["simplified"] for record in sorted(lesson_characters, key=first_lesson)]
    taught = set(characters)
    usable = [pair for pair in pairs if pair[0] in taught and pair[1] in taught]
    overlap = {frozenset(pair) for pair in usable} & {frozenset(pair) for pair in curated}
    ranked = similar(characters, decompositions(components), curated, count=TOP, radicals=radicals_of(components))
    hits, trials = recall(ranked, usable)
    nearest_hits, _ = recall(nearest_lessons(lesson_characters), usable)
    found = sum(b in ranked.get(a, [])[:TOP] or a in ranked.get(b, [])[:TOP] for a, b in usable)
    misses = [(a, b) for a, b in usable for x, y in ((a, b), (b, a)) if y not in ranked.get(x, [])[:TOP]]
    return {
        "characters": len(characters),
        "pairs": len(usable),
        "left_out": len(pairs) - len(usable),
        "overlap_with_curated": sorted("".join(sorted(pair)) for pair in overlap),
        "recall": hits / trials if trials else 0.0,
        "pair_found_either_way": found / len(usable) if usable else 0.0,
        "nearest_lesson_recall": nearest_hits / trials if trials else 0.0,
        "random_recall": TOP / (len(characters) - 1),
        "misses": sorted(set(misses)),
        "with_lookalikes": len(ranked),
    }


def report(result: dict[str, Any]) -> str:
    lines = [
        f"{result['pairs']} evaluation pairs among {result['characters']} taught characters ({result['left_out']} left out: not taught)",
        f"overlap with curated pairs (must be none): {', '.join(result['overlap_with_curated']) or 'none'}",
        "",
        f"recall at {TOP}, both directions     lookalikes {result['recall']:.1%}   nearest lesson {result['nearest_lesson_recall']:.1%}   random {result['random_recall']:.1%}",
        f"pairs found in at least one direction: {result['pair_found_either_way']:.1%}",
        f"characters with any lookalike: {result['with_lookalikes']} of {result['characters']}",
        "",
        "missed (character → lookalike not in its top 5): " + " ".join(f"{a}→{b}" for a, b in result["misses"]),
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the lookalike ranking on curation/lookalike_eval.tsv.")
    parser.add_argument("--build", type=Path, default=OUTPUT_DIR, help="folder with hanzi_components.json (default data/build)")
    parser.add_argument("--mvp", type=Path, default=OUTPUT_DIR / "mvp", help="folder with lesson_characters.json (default data/build/mvp)")
    arguments = parser.parse_args(argv)
    components = {record["simplified"]: record for record in json.loads((arguments.build / "hanzi_components.json").read_text("utf-8"))}
    lesson_characters = json.loads((arguments.mvp / "lesson_characters.json").read_text("utf-8"))
    curated = parse_lookalikes(LOOKALIKES_PATH.read_text("utf-8"))
    result = evaluate(lesson_characters, components, curated, parse_eval(EVAL_PATH.read_text("utf-8")))
    print(report(result))
    return 1 if result["overlap_with_curated"] else 0


if __name__ == "__main__":
    sys.exit(main())
