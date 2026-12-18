"""Merge step 3: settle the pinyin of every phrase CC-CEDICT doesn't list, and how far to trust it.

HUIYI teaches mainland pronunciation; Taiwan readings are valid regional
alternatives but never the default. Each phrase (更好, 两个, 长时间) has two
opinions: our own dictionary-based guess (pipeline/match_readings.py) and
g2pW's (pipeline/predict_g2pw.py, saved in data/raw/g2pw_readings.json).
Authority, highest first:

  1. Manual corrections (curation/pronunciations.tsv)    verified / manual
  2. CC-CEDICT: dictionary words aren't touched here     dictionary / cc-cedict
  3. Our guess and g2pW agree                            inferred / consensus
  4. Where they disagree, each differing character is settled by:
     a. the 1985 审音表, only if it reads the character one way in every
        word (统读), that reading is one of the two answers, and the two
        don't differ only by a neutral tone (the table lists citation
        tones: 亲戚 stays qīn qi)
        (研究会: 究 jiū, not g2pW's jiù)                  inferred / shenyin-1985
     b. otherwise, if g2pW gives the character's Taiwan reading (CC-CEDICT
        "Taiwan pr.", surname entries excluded) where our guess gives the
        mainland one, and that Taiwan reading isn't also a mainland reading
        of the character (结 jié is), our guess
     c. otherwise g2pW's reading (长时间: 长 cháng)        unverified / g2pw
  Any phrase not fully settled by 1-4a stays unverified and goes in the
  review queue, most frequent first.

Readings the 1985 table gets wrong by today's standard (树荫 yìn, now yīn)
are never applied automatically; those phrases go to review.

Run: python -m pipeline.resolve_pronunciations
Writes data/review/pronunciation_queue.tsv (what to check, most frequent
first) and data/review/inferred_sample.tsv (a fixed random sample of inferred
phrases, to estimate how many are still wrong). Checked answers go in
curation/pronunciations.tsv, which no rebuild ever overwrites.
"""

from __future__ import annotations

import collections
import csv
import io
import json
import random
import re
import sys
from pathlib import Path
from typing import Literal, TypedDict

from pipeline.download import RAW_DIR, save_atomic
from pipeline.match_readings import (
    dictionary_character_readings,
    is_chinese,
    match_readings,
    match_word_reading,
    strip_tone,
)
from pipeline.learning_use import apply_learning_uses, parse_learning_uses
from pipeline.merge import PronunciationSource, WordReading, WordRecord, load_words
from pipeline.parse_cedict import CedictEntry, parse_cedict
from pipeline.parse_shenyin import ShenyinEntry, parse_shenyin
from pipeline.parse_unihan import UnihanEntry, parse_unihan

REPOSITORY = Path(__file__).resolve().parent.parent
CORRECTIONS_PATH = REPOSITORY / "curation" / "pronunciations.tsv"
LEARNING_PATH = REPOSITORY / "curation" / "fragments.tsv"
REVIEW_DIR = REPOSITORY / "data" / "review"
QUEUE_NAME = "pronunciation_queue.tsv"
SAMPLE_NAME = "inferred_sample.tsv"
SAMPLE_PER_BAND = 40

# 1985 统读 readings the 2016 revision draft changes; never applied automatically.
OUTDATED_SHENYIN = {
    "荫": "1985 yìn everywhere, 2016 draft yīn in 树荫 and 林荫道",
    "粳": "1985 jīng, 2016 draft gēng",
    "剽": "1985 piāo, 2016 draft piáo in 剽窃 and piào in 剽悍",
}
# g2pW writes the spoken tone changes of 一 and 不 (一段 yi2, 看不到 bu2);
# our data, like CC-CEDICT, writes their dictionary tones.
DICTIONARY_TONES = {"一": "yi1", "不": "bu4"}
TONE_CHANGES = {"一": ("yi2", "yi4"), "不": ("bu2",)}
TAIWAN_NOTE = re.compile(r"Taiwan pr\. \[([^\]]+)\]")
SYLLABLE = re.compile(r"^[a-zü]+[1-5]$")
CORRECTIONS_HEADER = ["word", "pinyin", "note", "reviewed"]
# Frequency bands for the random check of inferred phrases.
SAMPLE_BANDS = ((1, 5_000), (5_001, 20_000), (20_001, None))
SAMPLE_SEED = 1985

Difference = Literal["neutral tone only", "different reading", "g2pW gave no answer"]


class ReviewRow(TypedDict):
    rank: int | None
    word: str
    shown: str  # the pinyin the app shows until reviewed
    our_guess: str
    g2pw: str
    difference: Difference
    notes: str  # e.g. "Taiwan reading avoided: 究 jiu4"


class SampleRow(TypedDict):
    band: str
    rank: int | None
    word: str
    pinyin: str
    source: str


# --- reference data -----------------------------------------------------


def taiwan_readings(cedict: list[CedictEntry]) -> dict[str, set[tuple[str, str]]]:
    """CC-CEDICT entries in; per character, its (mainland, Taiwan) reading pairs out.

    究 [jiu1] /... Taiwan pr. [jiu4]/ -> {"究": {("jiu1", "jiu4")}}.
    Surname entries (capitalized pinyin) are skipped: 应 [Ying1] /surname Ying/
    Taiwan pr. [Ying4]/ says nothing about 应 'should'.
    """
    pairs: dict[str, set[tuple[str, str]]] = {}
    for entry in cedict:
        if len(entry["simplified"]) != 1 or entry["pinyin"][:1].isupper():
            continue
        for definition in entry["definitions"]:
            for taiwan in TAIWAN_NOTE.findall(definition):
                # Definitions keep CC-CEDICT's u: spelling (谑 Taiwan pr. [nu:e4]).
                pairs.setdefault(entry["simplified"], set()).add(
                    (entry["pinyin"].lower(), taiwan.lower().replace("u:", "ü"))
                )
    return pairs


def parse_corrections(text: str) -> dict[str, list[str]]:
    """curation/pronunciations.tsv text in; per word, its checked pinyin readings out.

    Columns: word, pinyin, note, reviewed. Lines starting with # are comments.
    Several valid readings are separated by " | " (一场: "yi1 chang2 | yi1 chang3").
    Raises ValueError on a wrong header, a word listed twice, or pinyin that
    doesn't have one tone-numbered syllable per character.
    """
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    if not lines or lines[0].split("\t") != CORRECTIONS_HEADER:
        raise ValueError(f"corrections file must start with: {chr(9).join(CORRECTIONS_HEADER)}")
    corrections: dict[str, list[str]] = {}
    for row in csv.reader(io.StringIO("\n".join(lines[1:])), delimiter="\t"):
        if len(row) != len(CORRECTIONS_HEADER):
            raise ValueError(f"corrections: expected {len(CORRECTIONS_HEADER)} tab-separated columns: {row}")
        word, pinyin = row[0].strip(), row[1].strip()
        if word in corrections:
            raise ValueError(f"corrections: {word} is listed twice")
        readings = [reading.strip() for reading in pinyin.split("|")]
        for reading in readings:
            syllables = reading.split()
            if len(syllables) != len(word) or not all(
                SYLLABLE.match(syllable) or not is_chinese(character)
                for character, syllable in zip(word, syllables)
            ):
                raise ValueError(f"corrections: bad pinyin for {word}: {reading!r}")
        corrections[word] = readings
    return corrections


# --- comparing two answers ----------------------------------------------


def dictionary_tones(word: str, syllables: list[str | None]) -> list[str | None]:
    """A phrase and g2pW's answer in, the answer with 一 and 不 in dictionary tones out.

    一段时间 yi2 duan4 shi2 jian1 -> yi1 duan4 shi2 jian1; 看不到 kan4 bu2 dao4 -> kan4 bu4 dao4.
    Only the tone-change tones are undone; a neutral bu5 (来不及) is a real
    difference and stays.
    """
    fixed: list[str | None] = []
    for character, syllable in zip(word, syllables):
        if syllable in TONE_CHANGES.get(character, ()):
            syllable = DICTIONARY_TONES[character]
        fixed.append(syllable)
    return fixed


def neutral_tone_only(first: list[str | None], second: list[str | None]) -> bool:
    """Two answers in, True if they differ only in neutral vs full tone (ge4 / ge5)."""
    for a, b in zip(first, second):
        if a == b:
            continue
        if a is None or b is None or a[:-1] != b[:-1] or "5" not in (a[-1], b[-1]):
            return False
    return True


def difference_kind(ours: list[str | None], g2pw: list[str | None]) -> Difference:
    """Our guess and g2pW's answer in, how they differ out."""
    if any(syllable is None for syllable in g2pw):
        return "g2pW gave no answer"
    return "neutral tone only" if neutral_tone_only(ours, g2pw) else "different reading"


def settle(
    word: str,
    ours: list[str | None],
    g2pw: list[str | None],
    shenyin: dict[str, ShenyinEntry],
    taiwan: dict[str, set[tuple[str, str]]],
    character_readings: dict[str, list[str]],
) -> tuple[list[str | None], bool, bool, list[str]]:
    """A phrase, both answers and each character's CC-CEDICT readings in;
    (pinyin to show, table settled every difference, g2pW decided any character, notes) out.

    Implements rule 4 of the module docstring, one differing character at a time.
    The table never decides neutral vs full tone (亲戚家: 戚 qī 统读, but 亲戚 is
    qīn qi), and a Taiwan reading is only avoided if it isn't also a mainland
    reading of the character (累 lèi 'tired' is mainland, though 累 lěi
    'implicate' is lèi in Taiwan).
    """
    shown = list(ours)
    all_by_table, g2pw_used, notes = True, False, []
    for position, (character, mine, theirs) in enumerate(zip(word, ours, g2pw)):
        if mine == theirs:
            continue
        entry = shenyin.get(character)
        if entry and entry["kind"] == "uniform" and character in OUTDATED_SHENYIN:
            notes.append(f"1985 审音表 outdated for {character}: {OUTDATED_SHENYIN[character]}")
        elif (
            entry
            and entry["kind"] == "uniform"
            and entry["default_reading"] in (mine, theirs)
            and not neutral_tone_only([mine], [theirs])
        ):
            shown[position] = entry["default_reading"]
            continue
        all_by_table = False
        if theirs is None:
            continue  # g2pW has no opinion: keep ours
        if (mine, theirs) in taiwan.get(character, set()) and theirs not in character_readings.get(
            character, []
        ):
            notes.append(f"Taiwan reading avoided: {character} {theirs}")
            continue
        shown[position] = theirs
        g2pw_used = True
    return shown, all_by_table, g2pw_used, notes


# --- records ------------------------------------------------------------


def mainland_reading(character: str, syllable: str, taiwan: dict[str, set[tuple[str, str]]]) -> str | None:
    """A character, a syllable and the Taiwan reading pairs in; the mainland reading
    that syllable is the Taiwan form of out, or None.

    堤 ti2 -> di1 (堤 [di1] /dike/Taiwan pr. [ti2]/). None if two mainland
    readings share that Taiwan form, since it can't say which one is meant.
    """
    found = {mainland for mainland, regional in taiwan.get(character, set()) if regional == syllable.lower()}
    return found.pop() if len(found) == 1 else None


def toneless(pinyin: str) -> str:
    """Pinyin in ('Yan2 jiu1'), its syllables without tones, lower case, out ('yan jiu')."""
    return " ".join(strip_tone(syllable) for syllable in pinyin.lower().split())


def with_pinyin(
    word: WordRecord,
    pinyins: list[str],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
    taiwan: dict[str, set[tuple[str, str]]],
) -> list[WordReading]:
    """A word and the pinyin readings it should have in, its reading records out.

    A reading the word already has keeps its definitions (CC-CEDICT words),
    every entry of it (佛 fu2: 佛 and 彿 "used in 仿佛", 髴 "head ornament");
    one that only differs in tone takes them from the reading with the same
    sounds (研究 yan2 jiu4 gets yan2 jiu1's "research"); a new one gets empty
    definitions. Each character's reading is matched again; a Taiwan reading
    is filed under the mainland reading it belongs to (长堤 chang2 ti2 ->
    堤 di1), so the word appears on the character's page.
    """
    existing: dict[str, list[WordReading]] = {}
    for reading in word["readings"]:
        existing.setdefault(reading["pinyin"].lower(), []).append(reading)
    same_sound: dict[str, WordReading] = {}
    for reading in word["readings"]:
        same_sound.setdefault(toneless(reading["pinyin"]), reading)
    readings: list[WordReading] = []
    for pinyin in pinyins:
        matches = match_word_reading(word["simplified"], pinyin, character_readings, unihan)
        # A Taiwan form beats Unihan's: 堤 ti2 is filed under di1, not as a new reading.
        character_reading_list = [
            (method in ("unmatched", "unihan_added") and mainland_reading(character, syllable, taiwan))
            or found
            for (found, method), character, syllable in zip(matches, word["simplified"], pinyin.split())
        ]
        bases: list[WordReading] = existing.get(pinyin.lower()) or [
            same_sound.get(
                toneless(pinyin),
                {"pinyin": pinyin, "traditional": "", "definitions": [], "is_surname": False, "character_readings": []},
            )
        ]
        for base in bases:
            # An exact match keeps CC-CEDICT's spelling (surname Men2); otherwise the correction's.
            spelling = base["pinyin"] if base["pinyin"].lower() == pinyin.lower() else pinyin
            readings.append({**base, "pinyin": spelling, "character_readings": character_reading_list})
    return readings


def resolve_word(
    word: WordRecord,
    g2pw: list[str | None] | None,
    shenyin: dict[str, ShenyinEntry],
    taiwan: dict[str, set[tuple[str, str]]],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
) -> tuple[WordRecord, ReviewRow | None]:
    """A phrase with our guess, and g2pW's answer (None if missing), in;
    the settled record and its review-queue row (None if settled) out.

    Dictionary words and phrases with no guess come back unchanged, with no row.
    """
    if word["in_dictionary"] or not word["readings"]:
        return word, None
    ours: list[str | None] = list(word["readings"][0]["pinyin"].split())
    g2pw = dictionary_tones(word["simplified"], g2pw) if g2pw else [None] * len(ours)
    if ours == g2pw:
        return {**word, "pronunciation_status": "inferred", "pronunciation_source": "consensus"}, None

    shown, all_by_table, g2pw_used, notes = settle(
        word["simplified"], ours, g2pw, shenyin, taiwan, character_readings
    )
    pinyin = " ".join(syllable or "?" for syllable in shown)
    readings = with_pinyin(word, [pinyin], character_readings, unihan, taiwan)
    if all_by_table:
        return {
            **word,
            "readings": readings,
            "pronunciation_status": "inferred",
            "pronunciation_source": "shenyin-1985",
        }, None
    source: PronunciationSource = "g2pw" if g2pw_used else "dictionary-guess"
    row: ReviewRow = {
        "rank": word["frequency_rank"],
        "word": word["simplified"],
        "shown": pinyin,
        "our_guess": " ".join(syllable or "?" for syllable in ours),
        "g2pw": " ".join(syllable or "?" for syllable in g2pw),
        "difference": difference_kind(ours, g2pw),
        "notes": "; ".join(notes),
    }
    return {
        **word,
        "readings": readings,
        "pronunciation_status": "unverified",
        "pronunciation_source": source,
    }, row


def apply_correction(
    word: WordRecord,
    pinyins: list[str],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
    taiwan: dict[str, set[tuple[str, str]]],
) -> WordRecord:
    """A word and its hand-checked readings in, the word marked verified out.

    Works for any word, dictionary words included: corrections always win.
    Raises ValueError if a CC-CEDICT reading would be lost: every dictionary
    reading must appear in the correction, at least with the same sounds
    (长 corrected to only chang2 would drop zhang3 'chief').
    """
    if word["in_dictionary"]:
        kept = {toneless(pinyin) for pinyin in pinyins}
        dropped = [reading["pinyin"] for reading in word["readings"] if toneless(reading["pinyin"]) not in kept]
        if dropped:
            raise ValueError(f"correction for {word['simplified']} drops CC-CEDICT readings: {dropped}")
    return {
        **word,
        "readings": with_pinyin(word, pinyins, character_readings, unihan, taiwan),
        "pronunciation_status": "verified",
        "pronunciation_source": "manual",
    }


def unknown_sounds(
    corrections: dict[str, list[str]],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
    taiwan: dict[str, set[tuple[str, str]]],
) -> list[str]:
    """Hand-checked readings, each character's readings in any source and the Taiwan
    pairs in; one message per syllable whose sound no source gives that character out.

    Catches typos: 长 zhogn3 -> "长时间: 长 zhogn3". Tones aren't compared, since a
    neutral tone (东西 xi5) is never listed as a character reading.
    """
    problems: list[str] = []
    for word, pinyins in corrections.items():
        for pinyin in pinyins:
            for character, syllable in zip(word, pinyin.split()):
                if not is_chinese(character):
                    continue
                entry = unihan.get(character)
                known = [
                    *character_readings.get(character, []),
                    *(regional for _, regional in taiwan.get(character, set())),
                    *(
                        [*entry["mandarin"], *entry["xiandai_readings"],
                         *entry["hanyu_da_zidian_readings"], *entry["reading_counts"]]
                        if entry else []
                    ),
                ]
                if strip_tone(syllable) not in {strip_tone(reading) for reading in known}:
                    problems.append(f"{word}: {character} {syllable}")
    return problems


def unmapped_readings(words: list[WordRecord]) -> list[str]:
    """Settled records in; one message per hand-checked reading with a character
    that isn't filed under any of its readings out (小作坊 xiao3 zuo1 fang5: 坊 fang5).

    Such a word won't appear on that character's page.
    """
    problems: list[str] = []
    for word in words:
        if word["pronunciation_status"] != "verified":
            continue
        for reading in word["readings"]:
            for character, syllable, found in zip(
                word["simplified"], reading["pinyin"].split(), reading["character_readings"]
            ):
                if found is None and is_chinese(character):
                    problems.append(f"{word['simplified']} {reading['pinyin']}: {character} {syllable}")
    return problems


def resolve_pronunciations(
    words: list[WordRecord],
    g2pw: dict[str, list[str | None]],
    shenyin: dict[str, ShenyinEntry],
    cedict: list[CedictEntry],
    corrections: dict[str, list[str]],
    character_readings: dict[str, list[str]],
    unihan: dict[str, UnihanEntry],
) -> tuple[list[WordRecord], list[ReviewRow]]:
    """Step 2's word records in; settled records and the review queue (most frequent first) out.

    Phrases excluded from learning (curation/fragments.tsv) are settled like
    any other but never queued: nobody needs to review the reading of 了以.
    Raises ValueError if a correction names a word that isn't in the vocabulary,
    or gives a character a sound no source lists for it (a typo).
    """
    unknown = sorted(set(corrections) - {word["simplified"] for word in words})
    if unknown:
        raise ValueError(f"corrections for words not in the vocabulary: {unknown}")
    taiwan = taiwan_readings(cedict)
    typos = unknown_sounds(corrections, character_readings, unihan, taiwan)
    if typos:
        raise ValueError(f"corrections with a sound no source gives the character: {typos}")
    settled: list[WordRecord] = []
    queue: list[ReviewRow] = []
    for word in words:
        if word["simplified"] in corrections:
            settled.append(
                apply_correction(word, corrections[word["simplified"]], character_readings, unihan, taiwan)
            )
            continue
        record, row = resolve_word(
            word, g2pw.get(word["simplified"]), shenyin, taiwan, character_readings, unihan
        )
        settled.append(record)
        if row is not None and word["learning_use"] != "excluded":
            queue.append(row)
    queue.sort(key=lambda row: (row["rank"] is None, row["rank"] or 0))
    return settled, queue


def consensus_sample(words: list[WordRecord], per_band: int, seed: int = SAMPLE_SEED) -> list[SampleRow]:
    """Settled records in; a fixed random sample of inferred phrases out, per frequency band and source.

    Same input and seed, same sample. Used to estimate how many inferred
    readings are still wrong.
    """
    rows: list[SampleRow] = []
    for source in ("consensus", "shenyin-1985"):
        for low, high in SAMPLE_BANDS:
            pool = sorted(
                (
                    word
                    for word in words
                    if word["pronunciation_status"] == "inferred"
                    and word["pronunciation_source"] == source
                    and word["frequency_rank"] is not None
                    and low <= word["frequency_rank"] <= (high or word["frequency_rank"])
                ),
                key=lambda word: word["simplified"],
            )
            chosen = random.Random(f"{seed}-{source}-{low}").sample(pool, min(per_band, len(pool)))
            band = f"{low}-{high}" if high else f"{low}+"
            for word in sorted(chosen, key=lambda word: word["frequency_rank"] or 0):
                rows.append(
                    {
                        "band": band,
                        "rank": word["frequency_rank"],
                        "word": word["simplified"],
                        "pinyin": word["readings"][0]["pinyin"],
                        "source": source,
                    }
                )
    return rows


# --- files --------------------------------------------------------------

QUEUE_INTRO = """\
# Phrases whose pinyin is unverified, most frequent first. Generated; don't edit.
# shown: what the app shows now (marked unverified, kept out of graded exercises).
# To settle one, add a row to curation/pronunciations.tsv.
"""
SAMPLE_INTRO = """\
# A fixed random sample of inferred phrases (same every rebuild), per frequency
# band and source. Check them to estimate how many inferred readings are wrong.
# Generated; don't edit. Fixes go in curation/pronunciations.tsv.
"""


def to_tsv(intro: str, rows: list, columns: list[str]) -> str:
    """Comment lines, rows (dicts) and their column names in; tab-separated text out."""
    buffer = io.StringIO()
    buffer.write(intro)
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row[column] is None else row[column] for column in columns])
    return buffer.getvalue()


def settle_words(
    raw_dir: Path,
    corrections_path: Path,
    learning_path: Path,
    cedict: list[CedictEntry],
    unihan: dict[str, UnihanEntry],
) -> tuple[list[WordRecord], list[ReviewRow]]:
    """The raw folder, the two curation files and the parsed CC-CEDICT and Unihan in;
    steps 1-3's settled word records (learning uses applied) and the review queue out.
    Writes nothing.
    """

    def read(name: str) -> str:
        return (raw_dir / name).read_text("utf-8")

    words, _ = match_readings(load_words(raw_dir), cedict, unihan)
    words = apply_learning_uses(words, parse_learning_uses(learning_path.read_text("utf-8")))
    return resolve_pronunciations(
        words,
        json.loads(read("g2pw_readings.json"))["readings"],
        parse_shenyin(read("shenyin_1985.txt")),
        cedict,
        parse_corrections(corrections_path.read_text("utf-8")),
        dictionary_character_readings(cedict),
        unihan,
    )


def main(
    raw_dir: Path = RAW_DIR,
    corrections_path: Path = CORRECTIONS_PATH,
    review_dir: Path = REVIEW_DIR,
    learning_path: Path = LEARNING_PATH,
) -> int:
    """Run steps 1-3 on the raw files, with learning uses applied; write the
    review queue and sample. Exit code out."""
    cedict = parse_cedict((raw_dir / "cedict_ts.u8").read_text("utf-8"))
    unihan = parse_unihan((raw_dir / "unihan_readings.txt").read_text("utf-8"))
    settled, queue = settle_words(raw_dir, corrections_path, learning_path, cedict, unihan)
    sample = consensus_sample(settled, SAMPLE_PER_BAND)
    save_atomic(to_tsv(QUEUE_INTRO, queue, list(ReviewRow.__annotations__)).encode("utf-8"), review_dir / QUEUE_NAME)
    save_atomic(to_tsv(SAMPLE_INTRO, sample, list(SampleRow.__annotations__)).encode("utf-8"), review_dir / SAMPLE_NAME)

    counts = collections.Counter(
        (word["pronunciation_status"], word["pronunciation_source"]) for word in settled
    )
    for (status, source), count in sorted(counts.items(), key=lambda item: -item[1]):
        print(f"{count:7}  {status:10} {source}")
    uses = collections.Counter(word["learning_use"] for word in settled)
    print("learning use: " + ", ".join(f"{use} {count}" for use, count in uses.most_common()))
    for problem in unmapped_readings(settled):
        print(f"warn  not on its character's page: {problem}")
    top = sum(1 for row in queue if row["rank"] is not None and row["rank"] <= 5_000)
    print(f"ok    {QUEUE_NAME}: {len(queue)} to review ({top} in the top 5,000)")
    print(f"ok    {SAMPLE_NAME}: {len(sample)} inferred phrases to spot-check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
