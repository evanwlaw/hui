"""Lookalikes: characters a learner may mistake for one another (roadmap Phase 4b).

A choice card asks the learner to pick a character among several. Wrong
options that look like the right one (晴 for 睛, 拔 for 拨) test whether
the learner can tell them apart; options that look nothing alike can be
ruled out at a glance.

Input: Make Me a Hanzi decompositions (hanzi_components.json), written in
ideographic description sequences: 请 is ⿰讠青, a left part 讠 beside a
right part 青.

Score of a pair, from 0 to 1, the highest of:
  - Same frame, one part different: the same layout with every part but
    one the same (晴 ⿰日青, 睛 ⿰目青). The matching parts' share of the
    character counts in full, the differing part's share in part, by how
    alike the two differing parts are themselves (犮 and 发 in 拔, 拨).
    Shares (part_weights): an enclosing frame counts for 0.6 (因 困);
    otherwise a part counts by its size, and the radical for less, so two
    characters with the same large part and different radicals (根 银)
    score higher than two with the same radical (根 树).
  - Identical decompositions (日 and 曰 are both ⿴口一): 0.95.
  - One inside the other plus a small stroke (大 in 太, 王 in 玉): 0.8;
    plus the radical instead (门 in 们, 马 in 码): 0.75.
  - Overlap of the parts each decomposition names (Dice coefficient),
    times 0.8: 未 ⿻一木 and 末 ⿻木一 have the same parts in another
    arrangement.

Simple characters have no useful decomposition (人 and 入 are both "？"),
so a short reviewed list (curation/lookalikes.tsv) supplies those pairs,
scored 1. The evaluation set (curation/lookalike_eval.tsv) is kept apart
from it and is never read by the build.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from typing import Any, Union

from pipeline.resolve_pronunciations import REPOSITORY

LOOKALIKES_PATH = REPOSITORY / "curation" / "lookalikes.tsv"
LOOKALIKES_HEADER = ["character", "lookalike", "note"]

# Operators of ideographic description sequences and how many parts each takes.
OPERATORS = {"⿰": 2, "⿱": 2, "⿲": 3, "⿳": 3, "⿴": 2, "⿵": 2, "⿶": 2, "⿷": 2, "⿸": 2, "⿹": 2, "⿺": 2, "⿻": 2}
UNKNOWN = "？"
SMALL_STROKES = set("丶一丿乀乙亅丨乛乚丷")
ENCLOSURES = set("⿴⿵⿶⿷⿸⿹⿺")
RADICAL_WEIGHT = 0.3
DEPTH = 3
SIMILAR_COUNT = 6
MIN_SCORE = 0.4

Tree = Union[str, tuple[str, list["Tree"]]]


def parse(ids: str) -> Tree | None:
    """An ideographic description sequence in ('⿰讠青', '？', '田'); a tree out
    (('⿰', ['讠', '青'])), or None if it is malformed or empty."""
    position = 0

    def node() -> Tree:
        nonlocal position
        if position >= len(ids):
            raise ValueError(ids)
        symbol = ids[position]
        position += 1
        if symbol in OPERATORS:
            return (symbol, [node() for _ in range(OPERATORS[symbol])])
        return symbol

    try:
        tree = node()
    except ValueError:
        return None
    return tree if position == len(ids) else None


def radicals_of(components: dict[str, dict[str, Any]]) -> dict[str, str]:
    """hanzi_components.json keyed by simplified form in; each character's
    radical out (讠 for 请), where known."""
    return {character: record["radical"] for character, record in components.items() if record.get("radical")}


def decompositions(components: dict[str, dict[str, Any]]) -> dict[str, Tree]:
    """hanzi_components.json keyed by simplified form in; each character's
    one-level tree out, for characters with a decomposition into parts."""
    trees: dict[str, Tree] = {}
    for character, record in components.items():
        tree = parse(record.get("decomposition") or "")
        if isinstance(tree, tuple):
            trees[character] = tree
    return trees


def leaves(character: str, trees: dict[str, Tree]) -> Counter[str]:
    """A character and the trees in; the parts its own decomposition names
    out, nested layouts included (免 ⿱⺈⿻口儿: ⺈ 口 儿), unknown parts
    dropped. Parts are not broken down further: 跟 is 足 and 艮, and
    breaking 足 into strokes would make it look like any character with 口.
    A character with no decomposition is its own single part."""

    def walk(tree: Tree) -> list[str]:
        if isinstance(tree, str):
            return [] if tree == UNKNOWN else [tree]
        return [part for child in tree[1] for part in walk(child)]

    if character not in trees:
        return Counter([character])
    return Counter(walk(trees[character]))


def size(part: Tree, trees: dict[str, Tree], depth: int = DEPTH) -> int:
    """A part in; roughly how much of a character it fills, as the number of
    basic parts it breaks into through decompositions `depth` levels deep
    (an unknown part counts as one). 青 (龶 and 月, then 月's parts) is
    larger than 讠."""
    if isinstance(part, tuple):
        return sum(size(child, trees, depth) for child in part[1])
    if depth == 0 or part not in trees:
        return 1
    return size(trees[part], trees, depth - 1)


def dice(first: Counter[str], second: Counter[str]) -> float:
    total = sum(first.values()) + sum(second.values())
    return 2 * sum((first & second).values()) / total if total else 0.0


def part_weights(character: str, operator: str, parts: list[Tree], trees: dict[str, Tree], radicals: dict[str, str]) -> list[float]:
    """A character's layout and parts in; each part's share of how the
    character looks out, summing to 1. An enclosing frame (囗 in 因, 门 in
    问) dominates: 0.6. Beside or above the other part, the character's
    radical (讠 in 请) counts for RADICAL_WEIGHT: the eye goes to the
    larger, distinctive part, which is why 根 and 银 are confused and 根
    and 树 are not. Otherwise each part counts by its size. Sizes are only
    estimated (a component missing from the export counts as one part), so
    the radical's share is fixed rather than measured."""
    if operator in ENCLOSURES and len(parts) == 2:
        return [0.6, 0.4]
    radical = radicals.get(character)
    if len(parts) == 2 and radical in parts and parts[0] != parts[1]:
        return [RADICAL_WEIGHT if part == radical else 1 - RADICAL_WEIGHT for part in parts]
    weights = [size(part, trees) for part in parts]
    return [weight / sum(weights) for weight in weights]


def operator_of(character: str, trees: dict[str, Tree]) -> str | None:
    tree = trees.get(character)
    return tree[0] if isinstance(tree, tuple) else None


def score(
    first: str,
    second: str,
    trees: dict[str, Tree],
    depth: int = 0,
    memo: dict[str, Counter[str]] | None = None,
    radicals: dict[str, str] | None = None,
) -> float:
    """Two characters, the trees and the characters' radicals in (and
    optionally a cache of their parts); how alike they look, 0 to 1."""
    if first == second:
        return 1.0
    memo = {} if memo is None else memo
    radicals = radicals or {}
    for character in (first, second):
        if character not in memo:
            memo[character] = leaves(character, trees)
    a, b = trees.get(first), trees.get(second)
    best = 0.8 * dice(memo[first], memo[second])
    if a is None or b is None or isinstance(a, str) or isinstance(b, str):
        return best
    if a == b:
        return max(best, 0.95)
    (operator_a, parts_a), (operator_b, parts_b) = a, b
    if operator_a == operator_b and len(parts_a) == len(parts_b):
        differing = [index for index, (x, y) in enumerate(zip(parts_a, parts_b)) if x != y]
        if len(differing) == 1:
            index = differing[0]
            x, y = parts_a[index], parts_b[index]
            share = part_weights(first, operator_a, parts_a, trees, radicals)[index]
            alike = score(x, y, trees, depth + 1, memo, radicals) if isinstance(x, str) and isinstance(y, str) and depth < 2 else 0.0
            best = max(best, 1 - share + share * 0.8 * alike)
    for container, contained, parts in ((first, second, parts_a), (second, first, parts_b)):
        if contained not in parts:
            continue
        rest = [part for part in parts if part != contained]
        if all(isinstance(part, str) and part in SMALL_STROKES for part in rest):
            best = max(best, 0.8)  # 太 is 大 and a dot
        elif operator_of(container, trees) not in ENCLOSURES and all(
            isinstance(part, str) and (part in SMALL_STROKES or part == radicals.get(container)) for part in rest
        ):
            best = max(best, 0.75)  # 们 is 门 and a radical; 因 is not 大 in a frame
    return best


def parse_lookalikes(text: str) -> list[tuple[str, str]]:
    """curation/lookalikes.tsv's text in; its pairs out. Lines starting with
    # are comments; the first other line is the header."""
    rows = list(csv.reader(io.StringIO("".join(line for line in text.splitlines(keepends=True) if not line.startswith("#"))), delimiter="\t"))
    if not rows or rows[0] != LOOKALIKES_HEADER:
        raise ValueError(f"lookalikes.tsv: expected header {LOOKALIKES_HEADER}")
    return [(row[0], row[1]) for row in rows[1:] if row]


def similar(
    characters: list[str],
    trees: dict[str, Tree],
    curated: list[tuple[str, str]],
    count: int = SIMILAR_COUNT,
    minimum: float = MIN_SCORE,
    radicals: dict[str, str] | None = None,
) -> dict[str, list[str]]:
    """The characters to rank among, the trees and the curated pairs in; for
    each character, up to `count` others scoring at least `minimum`, most
    alike first (curated pairs first, then by score, then by the order of
    `characters`). Only characters sharing a part, or curated together,
    are compared."""
    order = {character: index for index, character in enumerate(characters)}
    memo: dict[str, Counter[str]] = {}
    keys = {character: (set(leaves(character, trees)) | {character} | top_parts(character, trees)) - SMALL_STROKES for character in characters}
    by_part: dict[str, set[str]] = {}
    for character in characters:
        for part in keys[character]:
            by_part.setdefault(part, set()).add(character)
    pairs = {(a, b) for a, b in curated if a in order and b in order}
    pairs |= {(b, a) for a, b in pairs}
    ranked: dict[str, list[str]] = {}
    for character in characters:
        candidates = set()
        for part in keys[character]:
            candidates |= by_part.get(part, set())
        candidates |= {b for a, b in pairs if a == character}
        candidates.discard(character)
        scored = [((character, other) in pairs, score(character, other, trees, memo=memo, radicals=radicals), other) for other in candidates]
        kept = [entry for entry in scored if entry[0] or entry[1] >= minimum]
        kept.sort(key=lambda entry: (not entry[0], -entry[1], order[entry[2]]))
        if kept:
            ranked[character] = [other for _, _, other in kept[:count]]
    return ranked


def top_parts(character: str, trees: dict[str, Tree]) -> set[str]:
    tree = trees.get(character)
    return {part for part in tree[1] if isinstance(part, str) and part != UNKNOWN} if isinstance(tree, tuple) else set()
