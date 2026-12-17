"""Tests for pipeline/learning_use.py: real rows of curation/fragments.tsv, real words."""

from __future__ import annotations

import pytest

from pipeline.learning_use import (
    apply_learning_uses,
    parse_learning_uses,
    pronunciation_exercise,
    spelling_redirects,
)
from pipeline.merge import build_words
from pipeline.parse_cedict import parse_cedict
from pipeline.parse_shiberu import ShiberuWord

HEADER = "word\trank\tkind\tvalid\tuse\tstandard_form\twhy\n"
# Real rows of curation/fragments.tsv.
ROWS = (
    "# comment lines are skipped\n"
    + HEADER
    + "一场\t854\tcontext reading\tyes\tcontextual\t\tclassifier 场: cháng for events (下了一场雨), chǎng for shows and matches (一场比赛)\n"
    "自已\t10934\tmisspelling\tno\texcluded\t自己\tcommon typo for 自己 zì jǐ (已 yǐ 'already' for 己 jǐ 'self')\n"
    "时应\t16368\tsegmentation error\tno\texcluded\t\tcut across a word boundary around 应\n"
)

# Real CC-CEDICT lines (long definitions shortened) and real Shiberu ranks.
CEDICT = parse_cedict(
    "自己 自己 [zi4 ji3] /oneself; (attributive) one's own/\n"
    "長 长 [chang2] /long/\n"
    "長 长 [zhang3] /chief/\n"
    "行 行 [hang2] /(bound form) row; line/\n"
    "行 行 [xing2] /(bound form) to walk; to go; to travel/\n"
)
WORDS: list[ShiberuWord] = [
    {"word": "自己", "rank": 58, "per_million": 1894.615},
    {"word": "一场", "rank": 854, "per_million": 130.292},
    {"word": "自已", "rank": 10934, "per_million": 6.778},
    {"word": "时应", "rank": 16368, "per_million": 3.99},
    {"word": "行", "rank": 319, "per_million": 312.022},
    {"word": "长", "rank": 342, "per_million": 291.353},
]


def records() -> dict:
    """Step 1's records for the sample, keyed by word."""
    return {word["simplified"]: word for word in build_words(WORDS, [], CEDICT, [])}


def test_parse_learning_uses() -> None:
    rows = parse_learning_uses(ROWS)
    assert rows["一场"] == {
        "kind": "context reading",
        "valid": True,
        "use": "contextual",
        "standard_form": None,
        "why": "classifier 场: cháng for events (下了一场雨), chǎng for shows and matches (一场比赛)",
    }
    assert (rows["自已"]["use"], rows["自已"]["standard_form"], rows["自已"]["valid"]) == ("excluded", "自己", False)
    assert rows["时应"]["use"] == "excluded"


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("一场\t854\tcontext reading\tyes\tcontextual\t\twhy\n" * 2, "listed twice"),
        ("一场\t854\tphrase\tyes\tcontextual\t\twhy\n", "unknown kind"),
        ("一场\t854\tcontext reading\tmaybe\tcontextual\t\twhy\n", "bad valid or use"),
        ("一场\t854\tcontext reading\tyes\thidden\t\twhy\n", "bad valid or use"),
        # A real phrase can't be excluded, and a non-word must be.
        ("一场\t854\tcontext reading\tyes\texcluded\t\twhy\n", "only they are excluded"),
        ("时应\t16368\tsegmentation error\tno\treference\t\twhy\n", "only they are excluded"),
        ("一场\t854\tcontext reading\tyes\tcontextual\t一埸\twhy\n", "only for spellings"),
        ("自已\t10934\tmisspelling\tno\texcluded\t\twhy\n", "needs a standard_form"),
        ("一场\t854\tcontext reading\tyes\tcontextual\n", "7 tab-separated columns"),
    ],
)
def test_parse_learning_uses_rejects(row: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_learning_uses(HEADER + row)


def test_parse_learning_uses_rejects_wrong_header() -> None:
    with pytest.raises(ValueError, match="must start with"):
        parse_learning_uses("word\trank\tkind\n")


def test_apply_learning_uses() -> None:
    applied = {
        word["simplified"]: word
        for word in apply_learning_uses(list(records().values()), parse_learning_uses(ROWS))
    }
    assert (applied["一场"]["learning_use"], applied["一场"]["standard_form"]) == ("contextual", None)
    assert (applied["自已"]["learning_use"], applied["自已"]["standard_form"]) == ("excluded", "自己")
    assert applied["时应"]["learning_use"] == "excluded"
    # Unlisted words, multi-reading ones included, stay standalone.
    assert [applied[word]["learning_use"] for word in ("自己", "行", "长")] == ["standalone"] * 3


def test_apply_learning_uses_never_excludes_a_dictionary_word() -> None:
    # 自己 is a CC-CEDICT word: its meaning must stay available.
    rows = parse_learning_uses(HEADER + "自己\t58\tsegmentation error\tno\texcluded\t\twhy\n")
    with pytest.raises(ValueError, match="can't be excluded"):
        apply_learning_uses(list(records().values()), rows)


@pytest.mark.parametrize(
    "row",
    [
        "不存在\t\tsegmentation error\tno\texcluded\t\twhy\n",  # word not in the vocabulary
        "自已\t10934\tmisspelling\tno\texcluded\t自巳\twhy\n",  # standard_form not in it
    ],
)
def test_apply_learning_uses_rejects_unknown_words(row: str) -> None:
    with pytest.raises(ValueError, match="not in the vocabulary"):
        apply_learning_uses(list(records().values()), parse_learning_uses(HEADER + row))


def applied_records() -> dict:
    """The sample with the real learning-use rows applied, keyed by word."""
    return {
        word["simplified"]: word
        for word in apply_learning_uses(list(records().values()), parse_learning_uses(ROWS))
    }


def test_redirect_to_an_excluded_word_is_rejected() -> None:
    # A redirect must lead to a word the learner can see.
    rows = parse_learning_uses(
        ROWS + "什麽\t20812\tspelling variant\tyes\treference\t自已\twhy\n"
    )
    words = list(records().values()) + build_words([{"word": "什麽", "rank": 20812, "per_million": 2.892}], [], CEDICT, [])
    with pytest.raises(ValueError, match="itself excluded"):
        apply_learning_uses(words, rows)


def test_pronunciation_exercise() -> None:
    words = applied_records()
    # 行 and 长 are CC-CEDICT words with two readings each: normal exercises.
    assert pronunciation_exercise(words["行"]) == "standalone"
    assert pronunciation_exercise(words["长"]) == "standalone"
    # 一场 cháng / chǎng: only inside a sentence, once its reading is checked.
    assert pronunciation_exercise({**words["一场"], "pronunciation_status": "verified"}) == "in a sentence"
    # Step 1 leaves phrases outside CC-CEDICT unverified: never graded.
    assert words["一场"]["pronunciation_status"] == "unverified"
    assert pronunciation_exercise(words["一场"]) == "none"
    assert pronunciation_exercise(words["自已"]) == "none"  # excluded


def test_spelling_redirects_include_hidden_misspellings() -> None:
    assert spelling_redirects(list(applied_records().values())) == {"自已": "自己"}
