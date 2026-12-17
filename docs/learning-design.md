# HUIYI learning design

A heritage speaker already says *wǒmen* and *bù shì*. HUIYI shows them how
those words are written and checks whether they can read them. It
introduces one new character reading at a time, through a word the learner
already knows by ear. Reading is then tested on words they have not
practised yet.

This document describes lessons, cards, sessions, what the app records and
the data it uses. The [roadmap](roadmap.md) gives the build order, and the
[data design](data-design.md) describes the underlying word and character
records. Phase 1 (the browser prototype in `web/`) implements everything
here except choice cards and placement, which are marked with their phase.

## A session

1. **Reviews due now**, most overdue first.
2. **Words unlocked earlier but not yet tried**, if a previous session
   stopped at its daily limit.
3. **New lessons.** Each lesson introduces one or more character readings
   through an anchor word, for example 们 through 我们.
4. **Unlocked words.** Right after a lesson, the learner tries each word
   they can now read for the first time. After learning 不, they meet 不是,
   是不是 and 不了.
5. **Relearning.** A word the learner missed, or an anchor they could not
   read, comes back three cards later.
6. **Summary.** The number of lessons done and words read correctly. It
   does not claim that any word is known.

| Setting | Default | Rule |
|---|---|---|
| New lessons a day | 10 | Full allowance up to 30 due reviews, proportionally fewer above that, none from 100 (65 due → 5 lessons) |
| Unlocked words tried a day | 10 | Words beyond the limit wait for the next session |

These defaults are starting values to tune, not measured optima.

## Lessons

**Order.** Go through the eligible words in frequency order:
- A word that uses a character reading not yet taught becomes a lesson and
  teaches those readings.
- A word that uses no new reading is unlocked by the lesson that taught the
  last reading it needs.

Readings are specific:
- 不了 (*bù le*) needs 了 *le*, taught in lesson 2, so lesson 7 (不)
  unlocks it.
- 了解 needs 了 *liǎo*, which nothing has taught by then, so 了解 is lesson
  247 and teaches 了 *liǎo* and 解 *jiě*.
- 一个 teaches two readings at once: 一 *yī* and 个 *gè*.

A lesson order that maximises how much text becomes readable was compared
with this rule. It was only 1–3 percentage points better at every
checkpoint, so the simpler rule is used.

**Eligible words** must meet all of these conditions:
- Be among the top 5,000 by frequency.
- Be practisable alone.
- Be listed in CC-CEDICT, so there is a meaning to show.
- Have a matched reading for every character.
- Not depend on g2pW, while the default setting is on.

Current data gives **4,792 words, 1,645 lessons and 1,870 character
readings**. Of the top 5,000 words, 204 are left out because CC-CEDICT
doesn't list them and 3 because they need a sentence.

## Cards

### Lesson card: introduces a character reading

The card first asks "Can you read it?" before showing anything else:

| Learner's path | Recorded as | Next review of the anchor word |
|---|---|---|
| **Yes, test me** → says it aloud → **Check** → answer shown → **Were you right? Yes** | read correctly | Quick check in 3 days; not mastered |
| Same, but **No** | read wrongly | Again later in this session |
| **Not yet** → answer shown | not yet | Again later in this session |

Then, as a separate question: **"Do you know this word when you hear it?"**
The answer is **I know this word** or **New to me**. "New to me" adds a
meaning card. Recognition and vocabulary are recorded as separate events.

The answer side shows:
- The pinyin, with audio when available.
- The meaning, plus the traditional form if it differs.
- For a multi-character anchor, each new character with its own reading and
  meaning, and the new characters highlighted in the word.
- "You say 在 in: 现在 · 存在 · 正在". These are up to three frequent
  two- or three-character words with the same reading. They are shown for
  recognition and don't count as learned.

### Reading card: pronunciation recall

The learner sees the word, reads it aloud, then taps **Show answer** and
grades themselves:
- **Missed**.
- **Close**: right sound, unsure tone.
- **Got it**.

The card tests the word's taught reading, and each card is keyed by word
and reading (`read|不是|bu4 shi4`).

The first time the learner meets an unlocked word, the card says "New word ·
you have learned every character in it". After grading, it asks the
vocabulary question if that word hasn't been asked about before.

### Meaning card: vocabulary

This card exists only for words marked "New to me". It shows the word with
its pinyin and audio and asks "What does it mean?" The learner answers
**Missed** or **Got it**.

### Choice card: character recognition (Phase 3)

```
  不 __    bú shì 🔊   "is not"
  Which character completes it?   [是] [有] [在] [就]
```

The app grades this card. Its wrong options start as learned characters of
similar frequency. Phase 4 replaces them with lookalikes and characters
that share a sound component.

### Text shown on cards

- **Pinyin** uses tone marks and shows neutral tones unmarked. It includes
  the regular spoken tone changes:
  - 不 before a fourth tone: 不是 *bú shì*.
  - 一 before a fourth tone: 一个 *yí ge*.
  - 一 before other tones: 一起 *yì qǐ*.

  一 keeps *yī* at the end of a word, in counting and ordinals, and in dates
  (统一, 一一, 第一次, 一号). Ordinal uses such as 一楼 "first floor" are
  not detected. The stored reading stays lexical (`yi1 ge5`).
- **Traditional** appears as one small line on the answer side, only when
  the taught entry's form differs (银行 → 銀行, but not 和).
- **Meaning** is the first definition of the CC-CEDICT entry for the taught
  reading:
  - Parenthetical notes are removed. If nothing would remain, the note is
    kept ("completed action marker").
  - Entries that are only notes are skipped ("old variant of 和").
  - Surname entries are skipped.
  - A common-word entry comes before a proper name with the same sound.
  - [`curation/meanings.tsv`](../curation/meanings.tsv) replaces misleading
    first senses, with cited evidence. 的 shows "particle marking possession
    or description, as in 我的 'my' and 新的 'the new one'". 在 shows "at;
    in; (before a verb) in the middle of doing" instead of "to exist; to be
    alive".
- **All dictionary entries**, collapsed by default, lists every CC-CEDICT
  reading, proper names and surnames included and labelled. 苹果 teaches
  "apple" and still lists "Apple (American tech company)".
- **Audio** uses the browser's speech, for whole words only:
  - Only a mainland Mandarin voice (`zh-CN`) is used. Taiwan voices aren't
    used, and Hong Kong voices speak Cantonese.
  - A character with several readings is never spoken alone. 的 plays 真的
    instead, labelled "🔊 真的".
  - Without a voice, or for the 53 lesson words with no safe stand-in, the
    card shows pinyin and no audio button.

## What the app records

Three kinds of knowledge are kept apart. None is inferred from another.

| Knowledge | Unit | Evidence |
|---|---|---|
| Pronunciation recall | Word and reading (不是 *bú shì*) | Lesson recognition; reading cards |
| Vocabulary | Word and reading | "Do you know this word when you hear it?"; meaning cards |
| Character reading | Character and reading (了 *le*) | Introduced by its lesson. First attempts at unlocked words are kept as evidence; choice cards follow in Phase 3. |

A word made of introduced characters is not treated as known. It needs its
own card and its own correct answers.

**Introduced and mastered.**
- **Introduced** means seen in a lesson or tried once.
- A reading card counts as **mastered** once it has been answered correctly
  at growing intervals until the next review is at least 16 days away.
  That takes three spaced successes after the first day.

This is an engineering definition for progress figures, not a measure of
long-term retention.

**The review log** is the only source of truth. It is a list of events in
the browser's local storage (`huiyi.events.v1`):

```json
{"at": "2026-12-18T09:14:03Z", "kind": "lesson", "lesson": 7, "word": "不", "pinyin": "bu4", "readings": ["不|bu4"], "recognition": "not_yet"}
{"at": "2026-12-18T09:14:03Z", "kind": "vocab", "word": "不", "pinyin": "bu4", "answer": "known"}
{"at": "2026-12-18T09:14:20Z", "kind": "review", "card": "read", "word": "不是", "pinyin": "bu4 shi4", "answer": "got", "first": true}
```

All state is rebuilt by replaying the log, so the scheduler can change
without losing history, and the log can be uploaded to a server later. A
damaged log is reported and left untouched. The home screen can download
the log or reset it.

**Scheduler (Phase 1).** A fixed ladder of intervals:

| Answer | Next review |
|---|---|
| Got it | Next step: 1 → 3 → 7 → 16 → 35 → 80 → 180 days |
| Close | Same step again, at least 1 day |
| Missed | Back to learning, shown again later in the session |

Phase 3 compares this with a scheduler that adapts each card's intervals.

## Placement (Phase 5)

Heritage knowledge is uneven: a learner may read 饺子 but not 的确.
Placement therefore never assigns a level:

1. The learner taps the words they can read. The words are sampled from
   every frequency band and from different kinds of word.
2. A sample of the tapped words gets reading cards, which checks for
   over-claiming.
3. A confirmed word's lesson becomes a quick check instead of new material.
   Words the learner didn't tap stay as normal lessons.

**Yes, test me** on each lesson card is the same mechanism, applied to one
word at a time.

## Data for the app

`python -m pipeline.mvp` reads the export (`words.json`,
`characters.json`) and the curated meanings, and writes to
`data/build/mvp/` together with the license files:

| File | Contents |
|---|---|
| `lessons.json` | For each lesson: its number, anchor word and reading, new character readings, "you say it in" words and unlocked words |
| `lesson_words.json` | Every word a lesson uses, plus audio stand-ins. Each has its simplified and traditional forms, lexical and display pinyin, meaning, all dictionary entries, character readings, rank, `depends_on_g2pw` and the audio choice (`word`, `via:真的` or `none`). |
| `lesson_characters.json` | Each taught character, with every reading, its meaning and the lesson that teaches it |
| `mvp_info.json` | Settings, counts (including why top words were left out), the dependency check result, and hashes of inputs, code and outputs |

The output is reproducible: the same inputs and code give byte-identical
files.

**g2pW setting.** `--include-g2pw` turns off the default exclusion. The
step stops if any word in its files depends on g2pW while g2pW is excluded.
Current lesson words must be in CC-CEDICT, and none of the 186
g2pW-dependent top words are, so the setting removes nothing extra today.
It guards every other way a word could get into these files. `words.json`
itself is never filtered.

**Other checks**, any of which stops the step:
- Every word used is eligible.
- Each reading is taught once, by a lesson whose word uses it.
- Each unlocked word becomes readable exactly at its lesson.
- Audio stand-ins exist.
- No proper-name reading is taught where a common word has the same sound.
- Stored pinyin keeps dictionary tones.
- Every curated meaning matches a real reading.

## First 10 lessons

| # | Anchor | Pinyin | Meaning on the card | You say it in | Audio | Unlocks |
|---|---|---|---|---|---|---|
| 1 | 的 | de | particle marking possession or description, as in 我的 "my" and 新的 "the new one" | 真的 · 的话 · 别的 | 真的 | |
| 2 | 了 | le | completed action marker | 为了 · 除了 · 不了 | 为了 | |
| 3 | 我 | wǒ | I; me; my | 我们 · 我国 · 自我 | word | |
| 4 | 是 | shì | to be | 不是 · 就是 · 但是 | word | |
| 5 | 你 | nǐ | you | 你们 · 你好 | word | |
| 6 | 在 | zài | at; in; (before a verb) in the middle of doing | 现在 · 存在 · 正在 | word | |
| 7 | 不 | bù | no; not so | 不是 · 不会 · 不能 | word | 不是 *bú shì* · 是不是 *shì bu shì* · 不了 *bù le* |
| 8 | 和 | hé | and; together with; with | 和平 · 和谐 | 和平 | |
| 9 | 就 | jiù | in that case; then | 就是 · 就算 · 就要 | word | 就是 *jiù shì* |
| 10 | 有 | yǒu | to have; there is | 没有 · 还有 · 只有 | word | |

The first lessons are very common grammatical characters that the learner
already says every day. Frequency order puts them first because they make
up most real text. The "you say it in" line links each one to words the
learner knows.

## Limitations

- **Meanings:** CC-CEDICT's first sense is sometimes not the everyday one,
  and only 的 and 在 have reviewed overrides so far. For example, 不过
  shows "only" rather than "but; however". The meanings of the most
  frequent anchors are reviewed in Phase 2.
- **Audio** quality depends on the device's voice. Multi-character words
  are spoken as written, so a voice can still misread a polyphonic
  character inside a word. Listening checks come in Phase 4c.
- **Self-grading:** reading and meaning cards rely on honest
  self-assessment. Only choice cards (Phase 3) are graded by the app.
- **Progress is stored per browser.** Clearing site data deletes it unless
  it has been downloaded first.
- **Sentence-only words** such as 一场 are not taught until HUIYI has
  example sentences.
