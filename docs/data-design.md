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
  "pronunciation_status": "dictionary",
  "pronunciation_source": "cc-cedict"
}
```

- **Everyday phrases missing from CC-CEDICT** (很多, 两个, 来说: 29,555 of
  Shiberu's 80,000 words, 208 of the top 5,000) are kept, with
  `"in_dictionary": false` and no definitions. Their pinyin is settled at
  build time, never in the app (see "Pronunciation of phrases" below).
- **HSK words missing from Shiberu** (174, e.g. 一, 七, 不客气) are kept with
  no frequency, so their HSK level isn't lost.

Numbers in the example are placeholders. Field names follow CLAUDE.md: full
words, pinyin with tone numbers.

### Pronunciation of phrases

HUIYI teaches **mainland** pronunciation. Taiwan readings are valid regional
alternatives, never the default (decided 2026-12-16).

Every word has a `pronunciation_status` and a `pronunciation_source`:

| Status | Meaning | Sources | In the app |
|---|---|---|---|
| `dictionary` | from CC-CEDICT | `cc-cedict` | normal |
| `verified` | checked by hand; always wins | `manual` | normal |
| `inferred` | not checked, but two independent methods agree, or the 1985 审音表 settles it | `consensus`, `shenyin-1985` | normal |
| `unverified` | best guess | `g2pw`, `dictionary-guess` | shown with a marker in dictionary browsing; never in graded pronunciation exercises |

How a phrase is settled (`pipeline/resolve_pronunciations.py`):

1. Hand corrections in `curation/pronunciations.tsv` win. They can list
   several valid readings (一场: yī cháng in 一场雨, yī chǎng in 一场比赛).
2. Otherwise compare our own guess (the longest CC-CEDICT words inside the
   phrase, then Unihan's main reading of each leftover character; word
   frequency plays no part) with g2pW's. Same answer: `inferred`.
3. Different answers, character by character:
   - the 1985 审音表 reads the character one way in every word (统读) and
     that reading is one of the two answers: take it. If that settles every
     difference, the phrase is `inferred` with source `shenyin-1985`. Three
     统读 readings revised by the 2016 draft (荫, 粳, 剽) are never applied.
     Entries that only list example words (场 cháng in 一场雨) or rules with
     exceptions (结) are not applied automatically. The table never decides
     neutral vs full tone: it lists citation tones (戚 qī), while 亲戚 is
     qīn qi, so 亲戚家 goes to review instead.
   - g2pW gives CC-CEDICT's Taiwan reading where our guess gives the
     mainland one (综 zōng, Taiwan zòng): keep ours. Notes on surname
     entries don't count (应 Yīng, Taiwan Yìng, says nothing about 应
     'should'), and neither does a Taiwan reading that is also a mainland
     reading of the character (结 jié 'result').
   - otherwise g2pW's reading (长时间 cháng).
4. A phrase not settled by a hand correction, agreement or the 审音表 is
   `unverified` and listed in `data/review/pronunciation_queue.tsv`, most
   frequent first, labelled "neutral tone only" (两个 gè / ge) or "different
   reading". A fixed random sample of inferred phrases per frequency band,
   in `data/review/inferred_sample.tsv`, estimates how many are still wrong.

g2pW's answers stay in `data/raw/g2pw_readings.json`, apart from the hand
corrections. Known limitation: when a dictionary word inside a phrase has
several readings, our guess takes the first listed (结果显示 got jiē guǒ, "to
bear fruit"); such phrases end up unverified and in the review queue.

Every hand-checked syllable must be a sound some source gives that
character, so a typo (zhogn1) stops the build. A Taiwan reading is filed
under the mainland reading it belongs to (长堤 tí under 堤 dī), so the word
still appears on the character's page. The build warns about any reading
that can't be filed; one is left: 小作坊 fang5, where 坊 fāng and fáng
share the neutral tone and no source says which (CC-CEDICT's own 作坊 has
the same problem).

Pronunciation and learning eligibility are separate questions.
`curation/fragments.tsv` (read by `pipeline/learning_use.py` on every build)
lists phrases from the frequency lists that aren't ordinary standalone
words. Each row says what the phrase is (`kind`), whether it is real
Mandarin (`valid`), and what the app may do with it (`use`, stored on the
word record as `learning_use`):

| use | what the learner sees | examples |
|---|---|---|
| `standalone` (not listed) | flashcards and exercises | 银行, 自己 |
| `contextual` | searchable; exercises only inside a sentence | 一场 (cháng / chǎng), 这行, 之日起, 都值 |
| `reference` | searchable, no exercises | names (应勇), rare senses (时会, 的的), slang, variant spellings (什麽 -> 什么) |
| `excluded` | never shown | segmentation errors (了以), misspellings (自已 -> 自己) |

Only segmentation errors and misspellings can be excluded, and never a
CC-CEDICT word: its dictionary meaning stays available even when its corpus
count comes from pieces. Misspellings and variant spellings name a
`standard_form` for search to lead to, but stay separate words: 什麽 is a
real spelling, 自已 is a typo. Excluded phrases are not put in the review
queue. Names and slang are not excluded wholesale; each is judged on what
it's worth to a learner.

For a `dictionary word` row (时会, 的的), the frequency rank belongs to the
corpus string, which is mostly pieces of other words; it says nothing about
how common the dictionary sense is. The app must not present it as that
word's frequency.

Graded pronunciation exercises (`pronunciation_exercise` in
`pipeline/learning_use.py`): never for `excluded` or `reference` words, nor
for any word whose reading is `unverified` (the review queue); only inside a
sentence for `contextual` words; otherwise standalone. Spelling redirects
(`spelling_redirects`) include hidden misspellings, so a search for 自已
still leads to 自己; a redirect may not point at an excluded word.

Neutral tones follow documented usage, not character or repetition
patterns (2026-12-16):

- **Potential complements** (睡不着, 看不到, 回不去): 不 is written neutral
  first, full-tone bù kept as an alternative. This is the convention of most
  CC-CEDICT potential-complement entries (看不见 kan4 bu5 jian4, 来不及 lai2
  bu5 ji2; about 95 of 130), and each note cites a CC-CEDICT entry with the
  same verb where there is one. A directional 来 after it keeps its tone
  (CC-CEDICT 忙不过来 mang2 bu4 guo4 lai2). Questions (行不行, 去不去) and
  adverb + 不 (绝不会, 并不多) are not potential complements and are left as
  they are.
- **Reduplicated verbs** (想想, 问问): only where a dictionary gives that
  word a neutral second syllable (聊聊 liáo liao, 走走 zǒu zou, 瞧瞧 qiáo
  qiao in 汉典; 看看, 说说 in CC-CEDICT). Sources disagree word by word (汉典
  想想 xiǎng xiǎng), so other reduplicated verbs keep the full tone.
- **AABB adjectives** (清清楚楚): full tones, as 汉典 and Wiktionary give
  them, unless a dictionary says otherwise for that word (模模糊糊).
- 一 and 不 keep their dictionary tones in the data (一段 yi1 duan4, 不对
  bu4 dui4). Their spoken tone changes (yí duàn, bú duì) are handled
  separately, by the learning features that show or play them, never
  written into the readings.

Carry forward to steps 4–5 (character records and the learner-facing
JSON), and check there:

- excluded words don't appear, but their spelling redirects do;
- contextual words get no standalone exercise;
- unverified, excluded and reference words get no graded pronunciation
  exercise (the 15 words left in the review queue are all unverified);
- the first reading is the one taught and played;
- a `dictionary word` row's frequency isn't shown as its sense's frequency;
- 一 and 不 tone changes are applied for display and audio, not stored.

Remaining uncertainties (2026-12-16), recorded, not forced:

- **The review queue (15 words)**, all unverified, so never graded. Names:
  少华, 华天, 伽罗, 琍. Pieces whose reading depends on the next word:
  没当, 长点, 划到, 不中, 干死, 真得. No word-level source for the reading
  shown: 一斗, 噎着. Little learning value: 风子, 耶耶耶. 着名: a variant of
  著名, but 着 has no zhù reading in CC-CEDICT.
- **小作坊** xiao3 zuo1 fang5 isn't filed under either reading of 坊 (fāng
  or fáng); CC-CEDICT's 作坊 zuo1 fang5 has the same gap.
- **Weakly sourced verified readings:** 结结实实 jiē jiē shí shí follows the
  pattern of 汉典's 清清楚楚, with no page of its own; 规规矩矩 and 漂漂亮亮
  rest on Wiktionary alone.
- **Potential complements** (睡不着 shuì bu zháo) follow CC-CEDICT's usual
  convention rather than a source for each phrase; full-tone bù is kept as
  an alternative.
- **g2pW-only readings** (shown as unverified) and readings where g2pW agrees
  with our guess (inferred) haven't been checked by hand beyond the fixed
  sample in data/review/inferred_sample.tsv.

Sources evaluated and not used (2026-12-16): pypinyin and pypinyin-dict
(phrase data partly scraped from zdic.net with no stated terms; no better
than our own data); Taiwan MOE 國語辭典簡編本 / 重編國語辭典修訂本 (CC BY-ND
3.0 TW, and their terms forbid changing entries or converting them to
simplified characters; Taiwan pronunciation; cover 14% of the phrases);
NAER TBCL lists (CC BY, but cover 19 of the phrases).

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
