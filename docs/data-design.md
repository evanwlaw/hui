# Data design: merged character and word records

How the pipeline's merge step combines the sources into the data the app uses,
and why. Decided 2026-12-16.

## Principle: frequency first, HSK as a label

HUIYI's learners are heritage speakers. They already understand much of the
spoken language, and their skills are uneven across speaking, listening,
reading and writing. A fixed exam order (HSK level 1, then 2, ...) doesn't
match that. HUIYI orders learning by **how often words and characters are
actually used**, and shows the HSK level only as an optional label.

Measured on the Shiberu simplified list (web, forums, subtitles, Wikipedia):

| Top words by frequency | Share of running text | Characters used | Characters not in HSK |
|---|---|---|---|
| 1,000 | 64.5% | 690 | 2 |
| 3,000 | 77.0% | 1,376 | 9 |
| 5,000 | 82.3% | 1,810 | 22 |
| 10,000 | 88.4% | 2,556 | 122 |

- The 1,000 most frequent characters cover 91.6% of characters in running
  text; the top 2,000 cover 98.2%; the top 3,000 cover 99.6%.
- HSK's 3,000 characters cover 99.3%, but leave out frequent chat characters
  heritage speakers need for WeChat and Weibo: 嗯 啥 呃 咋 噢 哟 诶 咯 嗨.

## Sources and what each provides

| Source | Provides |
|---|---|
| Shiberu frequency lists (simplified, mainland; traditional, Taiwan) | Which words exist in the dictionary, and their frequency |
| CC-CEDICT | Pinyin readings, definitions, traditional forms, surname entries |
| Make Me a Hanzi (`dictionary.txt`) | Decomposition, radical, etymology (sound and meaning components) |
| HSK 3.0 lists | Optional HSK level of each word and character; handwriting stage |
| Unihan (`Unihan_Readings.txt`) | How often each reading of a character is used (个: gè 11,693, gě 18), and readings CC-CEDICT lacks (钥 yào, 血 xiě) |

Licenses and credits: see [README.md](../README.md) and
[data/build/LICENSE](../data/build/LICENSE).

## Dictionary and learning set

- **Dictionary:** all 80,000 words in the Shiberu simplified list, joined with
  CC-CEDICT. Nothing is cut from the dictionary itself.
- **Learning set:** the most frequent words and characters come first. The
  initial curriculum is the top ~3,000–5,000 words, which use about 2,000
  characters (98% of running text).
- **Character frequency** is the sum of the frequencies (per million) of the
  words that contain the character.

## Character record

```json
{
  "simplified": "行",
  "traditional": ["行"],
  "frequency_rank": 120,
  "per_million": 1234.5,
  "hsk_level": 1,
  "handwriting": "elementary",
  "readings": [
    {"pinyin": "xing2", "is_surname": false, "definitions": ["to walk; to go"], "first_word": "不行"},
    {"pinyin": "hang2", "is_surname": false, "definitions": ["row; line", "profession"], "first_word": "银行"},
    {"pinyin": "heng2", "is_surname": false, "definitions": ["used in 道行"], "first_word": "道行"}
  ],
  "decomposition": "⿰彳亍",
  "radical": "行",
  "etymology": {"type": "ideographic", "phonetic": null, "semantic": null, "hint": "..."},
  "words": [
    {"word": "不行", "reading": "xing2"},
    {"word": "银行", "reading": "hang2"}
  ]
}
```

## Word record

Each word is stored **once**, in its own record. A character's `words` list
only names the word and the reading the character has in it; the app looks up
the word's details from its record. Pleco works the same way: compounds are
their own dictionary entries, and a character's "Words" tab lists them.

```json
{
  "simplified": "银行",
  "traditional": ["銀行"],
  "readings": [
    {"pinyin": "yin2 hang2", "traditional": "銀行", "definitions": ["bank"], "is_surname": false}
  ],
  "frequency_rank": 769,
  "per_million": 143.681,
  "traditional_frequency": [{"traditional": "銀行", "rank": 854, "per_million": 130.809}],
  "hsk_level": 2,
  "in_dictionary": true,
  "pinyin_guessed": false
}
```

- **Everyday phrases missing from CC-CEDICT** (很多, 两个, 来说: 29,555 of
  Shiberu's 80,000 words, 208 of the top 5,000) are kept, with
  `"in_dictionary": false`, no definitions, and pinyin built from each
  character's most common reading (`"pinyin_guessed": true`).
- **HSK words missing from Shiberu** (174, e.g. 一, 七, 不客气) are kept with
  no frequency, so their HSK level isn't lost.

Numbers in the example are placeholders. Field names follow CLAUDE.md: full
words, pinyin with tone numbers.

### Decisions

- **Traditional is a list.** Some simplified characters have several
  traditional forms (发 → 發, 髮; 干 → 乾, 幹, 干). The app shows both the
  simplified and traditional forms. `traditional_frequency` gives each
  traditional form's rank in the Shiberu traditional list (Mandarin written
  in Traditional characters), one entry per form found (发 → 發 and 髮).
- **Surname readings are kept**, marked `"is_surname": true` (门 `Men2`,
  清 `Qing1`). Heritage speakers meet surnames constantly. A reading counts
  as a surname when any of its CC-CEDICT definitions starts with "surname ".
- **Words with Latin letters are kept** (T恤 T-shirt, U盘 USB drive, 阿Q:
  29 words). They are everyday words, so T恤 appears under 恤.
- **Each word records which reading of the character it uses** (银行 → 行
  `hang2`), found by matching the word's pinyin syllable by syllable. Each
  reading then has a first-needed word, so characters with several readings
  (行, 长) can be taught one reading at a time.
- **`words` holds every word containing the character**, sorted by frequency,
  each with its reading. Nothing is cut; the app decides what to show.

## How the app shows words under a character

```
行  xíng / háng

Common words      不行 · 银行 · 自行车 · 流行 · 行为 · 进行 · 旅行 · 行业 · …
More compounds ▸
  xíng   运行 · 行动 · 罪行 · 品行 · …
  háng   外行 · 同行 · 行情 · …
  héng   道行
```

- **Common words:** the character's words that are in the top 5,000 words
  overall, sorted by frequency. At least 1 (so rare characters still show
  their most frequent word), at most 20.
- **More compounds:** all remaining words, grouped by reading, sorted by
  frequency within each group.
- The cutoff (5,000), minimum (1) and cap (20) are **app settings**, not baked
  into the data, so they can be tuned with real learners.

## How the app shows a word's characters

A learner taps 银行:

```
银行  (銀行)
yínháng · bank

Characters in this word
  银  yín   silver
  行  háng  row, profession     also: xíng, héng
```

- Each character shows **the reading it has in this word**, in full.
- The character's **other readings** follow in small text after "also:".
  Characters with one reading (银) show no "also".
- Tapping a character opens its full page with every reading.

## Known gaps

- Shiberu leaves out numbers (一, 二十三, 第一), so they have no frequency;
  their HSK level still places them.
- 27 HSK words (e.g. 车上, 不太, 见过) are phrases with no CC-CEDICT entry;
  the merge step must decide how to define them.
- Make Me a Hanzi lists only some readings (行 only xíng), so readings come
  from CC-CEDICT; its pinyin is a fallback.
- The HSK lists were OCR'd and not fully proofread; every HSK word is checked
  against CC-CEDICT during the merge.
