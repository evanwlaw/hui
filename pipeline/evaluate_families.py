"""Agent-assisted review of sound families (roadmap Phase 4a).

The target: at least 90% of a random sample of 50 families labelled
reliable must pass the documented agent-assisted evaluation. A family is
correct when every label (same, tone, rhyme, none) is right and the hints
show a visible component with a useful modern sound link.

  python -m pipeline.evaluate_families sample   write the sample to review
  python -m pipeline.evaluate_families          report the judgments

The sample goes to curation/sound_family_review.tsv; a reviewer fills in
the judgment column (correct or wrong) and, for wrong, a note. The build
never reads the file. Drawing a new sample replaces the file, so judgments
already made are lost: the command refuses unless --replace is given.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

from pipeline.build import OUTPUT_DIR
from pipeline.families import component_readings, families, first_lessons, is_reliable, sound_match
from pipeline.pinyin import number_to_tone_marks
from pipeline.resolve_pronunciations import REPOSITORY

REVIEW_PATH = REPOSITORY / "curation" / "sound_family_review.tsv"
SAMPLE_SIZE = 50
SEED = 2026
TARGET = 0.9
COLUMNS = ["component", "component_pinyin", "members", "judgment", "note"]
JUDGMENTS = ("correct", "wrong")

HEADER = """\
# Sound-family review (pipeline/evaluate_families.py). Never read by the build.
# A random sample of the families the app treats as reliable. Each member is
# listed with every taught reading and its label: same (same syllable and
# tone as the component), tone (same syllable, other tone), rhyme (same
# final), none (no hint shown).
# judgment: correct if every label is right and the hints point to a real
# sound link; wrong otherwise, with a note saying which member and why.
"""


def reliable_families(
    lesson_characters: list[dict[str, Any]],
    components: dict[str, dict[str, Any]],
    characters: dict[str, dict[str, Any]],
) -> dict[str, list[str]]:
    """The app's character records, hanzi_components.json and characters.json
    in; the reliable families (component: members in teaching order) out."""
    first = first_lessons(lesson_characters)
    return {
        component: members
        for component, members in families(lesson_characters, components, characters).items()
        if is_reliable(component, members, first, characters)
    }


def describe(component: str, members: list[str], lesson_characters: list[dict[str, Any]], characters: dict[str, dict[str, Any]]) -> list[str]:
    """A family in; its review row (without judgment and note) out."""
    by_character = {record["simplified"]: record for record in lesson_characters}
    readings = component_readings(component, characters)
    parts = []
    for member in members:
        for reading in by_character[member]["readings"]:
            if reading["lesson"] is not None:
                parts.append(f"{member} {number_to_tone_marks(reading['pinyin'])} {sound_match(reading['pinyin'], readings)}")
    return [component, " / ".join(number_to_tone_marks(each) for each in readings), " · ".join(parts)]


def draw(reliable: dict[str, list[str]], size: int = SAMPLE_SIZE, seed: int = SEED) -> list[str]:
    """The reliable families in; a reproducible random sample of their components out, in drawing order."""
    components = sorted(reliable)
    return random.Random(seed).sample(components, min(size, len(components)))


def parse_review(text: str) -> list[dict[str, str]]:
    """sound_family_review.tsv's text in; its rows out. Raises ValueError on a malformed file."""
    rows = [line.split("\t") for line in text.splitlines() if line and not line.startswith("#")]
    if not rows or rows[0] != COLUMNS:
        raise ValueError(f"expected the header {COLUMNS}")
    records = []
    for number, row in enumerate(rows[1:], start=2):
        row = row + [""] * (len(COLUMNS) - len(row))
        record = dict(zip(COLUMNS, row))
        if record["judgment"] not in ("", *JUDGMENTS):
            raise ValueError(f"row {number}: judgment must be empty, correct or wrong, not {record['judgment']!r}")
        records.append(record)
    return records


def summarize(records: list[dict[str, str]], sample_size: int = SAMPLE_SIZE) -> dict[str, Any]:
    """Review rows and the size of the sample drawn in; counts and the share
    judged correct out (None until something is judged). A verdict needs the
    whole sample: sample_size different families, every one judged. One
    judgment out of 50 says nothing, and neither do 45 rows judged correct
    in a file that lost its other five."""
    judged = [record for record in records if record["judgment"]]
    correct = sum(record["judgment"] == "correct" for record in judged)
    share = correct / len(judged) if judged else None
    families = {record["component"] for record in judged}
    complete = len(judged) == len(records) == len(families) == sample_size
    return {
        "families": len(records),
        "sample_size": sample_size,
        "judged": len(judged),
        "correct": correct,
        "share": share,
        "verdict": ("meets" if share is not None and share >= TARGET else "below") if complete else "incomplete",
        "wrong": [record for record in judged if record["judgment"] == "wrong"],
    }


def report(summary: dict[str, Any]) -> str:
    lines = [f"{summary['judged']} of {summary['sample_size']} sampled families judged ({summary['families']} rows in the file)"]
    if summary["share"] is not None:
        lines.append(f"correct so far: {summary['correct']} of {summary['judged']} = {summary['share']:.1%}")
    if summary["verdict"] == "incomplete":
        lines.append(f"no verdict until all {summary['sample_size']} different families are judged (target: {TARGET:.0%} correct)")
    else:
        lines.append(f"{summary['verdict']} the {TARGET:.0%} target")
    for record in summary["wrong"]:
        lines.append(f"  wrong: {record['component']}  {record['note']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sample sound families for review, or report the review.")
    parser.add_argument("command", nargs="?", choices=["sample", "report"], default="report")
    parser.add_argument("--build", type=Path, default=OUTPUT_DIR, help="folder with hanzi_components.json and characters.json (default data/build)")
    parser.add_argument("--mvp", type=Path, default=OUTPUT_DIR / "mvp", help="folder with lesson_characters.json (default data/build/mvp)")
    parser.add_argument("--output", type=Path, default=REVIEW_PATH, help="the review file (default curation/sound_family_review.tsv)")
    parser.add_argument("--replace", action="store_true", help="replace an existing review file")
    arguments = parser.parse_args(argv)
    if arguments.command == "report":
        review = arguments.output.read_text("utf-8")
        if "# Agent-assisted" in review:
            print("Agent-assisted evaluation. No human validation.")
        print(report(summarize(parse_review(review))))
        return 0
    if arguments.output.exists() and not arguments.replace:
        print(f"{arguments.output} exists; give --replace to draw a new sample and discard its judgments")
        return 1
    components = {record["simplified"]: record for record in json.loads((arguments.build / "hanzi_components.json").read_text("utf-8"))}
    characters = {record["simplified"]: record for record in json.loads((arguments.build / "characters.json").read_text("utf-8"))}
    lesson_characters = json.loads((arguments.mvp / "lesson_characters.json").read_text("utf-8"))
    reliable = reliable_families(lesson_characters, components, characters)
    rows = [describe(component, reliable[component], lesson_characters, characters) + ["", ""] for component in draw(reliable)]
    text = HEADER + "\n".join("\t".join(row) for row in [COLUMNS, *rows]) + "\n"
    arguments.output.write_text(text, "utf-8")
    print(f"{len(rows)} of {len(reliable)} reliable families written to {arguments.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
