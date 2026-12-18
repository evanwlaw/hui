"""The sound-family review (pipeline/evaluate_families.py), on real characters."""

import pytest

from pipeline.evaluate_families import COLUMNS, SAMPLE_SIZE, describe, draw, parse_review, reliable_families, report, summarize
from tests.test_families import CHARACTERS, COMPONENTS, LESSONS


def test_only_reliable_families_are_sampled_and_described_with_every_taught_reading():
    reliable = reliable_families(LESSONS, COMPONENTS, CHARACTERS)
    assert "青" in reliable  # 请 清 情 mostly keep qing
    assert "也" not in reliable  # 地 池: no sound link today
    row = describe("青", reliable["青"], LESSONS, CHARACTERS)
    assert row[:2] == ["青", "qīng"]
    assert "请 qǐng tone" in row[2] and "清 qīng same" in row[2]


def test_the_sample_is_reproducible_and_capped():
    reliable = {component: ["x"] for component in "青门人古中正"}
    assert draw(reliable, size=3, seed=1) == draw(reliable, size=3, seed=1)
    assert len(draw(reliable, size=3)) == 3
    assert sorted(draw(reliable, size=10)) == sorted(reliable)


def review(*rows: str) -> str:
    return "# comment\n" + "\t".join(COLUMNS) + "\n" + "\n".join(rows) + "\n"


def test_judgments_are_counted_and_unjudged_rows_left_out():
    text = review("青\tqīng\t…\tcorrect\t", "也\tyě\t…\twrong\t地 dì has no link", "门\tmén\t…")
    summary = summarize(parse_review(text))
    assert (summary["families"], summary["judged"], summary["correct"]) == (3, 2, 1)
    assert summary["share"] == 0.5
    assert summary["wrong"][0]["note"] == "地 dì has no link"


def test_a_misspelt_judgment_or_header_is_refused():
    with pytest.raises(ValueError, match="row 2"):
        parse_review(review("青\tqīng\t…\tyes\t"))
    with pytest.raises(ValueError, match="header"):
        parse_review("component\tjudgment\n")


def test_no_verdict_until_the_whole_sample_is_judged():
    rows = ["青\tqīng\t…\tcorrect\t"] + [f"门{index}\tmén\t…\t\t" for index in range(SAMPLE_SIZE - 1)]
    summary = summarize(parse_review(review(*rows)))
    assert summary["verdict"] == "incomplete"
    assert "meets" not in report(summary)
    complete = summarize(parse_review(review(*judged(45, 5))))
    assert complete["verdict"] == "meets"  # 45 of 50
    below = summarize(parse_review(review(*judged(44, 6))))
    assert below["verdict"] == "below"


def judged(correct: int, wrong: int) -> list[str]:
    """Review rows for distinct families: `correct` judged correct, then `wrong` judged wrong."""
    return [f"青{index}\tqīng\t…\tcorrect\t" for index in range(correct)] + [f"也{index}\tyě\t…\twrong\tx" for index in range(wrong)]


def test_no_verdict_on_a_sample_cut_short():
    # A review file with rows missing is not the sample: every row judged
    # right is still no evidence about the families left out.
    assert summarize(parse_review(review(*judged(1, 0))))["verdict"] == "incomplete"
    assert summarize(parse_review(review(*judged(45, 0))))["verdict"] == "incomplete"
    shortened = summarize(parse_review(review(*judged(45, 4))))
    assert shortened["verdict"] == "incomplete"
    assert "49 of 50" in report(shortened)


def test_no_verdict_when_a_family_is_listed_twice():
    rows = judged(45, 4) + ["青0\tqīng\t…\tcorrect\t"]
    assert summarize(parse_review(review(*rows)))["verdict"] == "incomplete"
