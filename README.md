# HUIYI<br><sub><sub>回忆 → 会意 · from remembering to understanding</sub></sub>

A full-stack Chinese learning platform built for heritage speakers.

Inspired by 回忆 (remembering) and 会意 (understanding), HUIYI helps heritage speakers build upon their existing familiarity with Chinese to develop stronger literacy, comprehension, and conversational fluency.

## Data pipeline

```mermaid
flowchart LR
    A["Download<br/>raw source files"] --> B["Parse<br/>one parser per source"]
    B --> C["Merge<br/>one record per character"]
    C --> D["Algorithms<br/>phonetic families, lookalikes"]
    D --> E["Build<br/>JSON in data/build/"]
    E --> F["App<br/>API + web"]
```

## License

- **Code** in this repository is licensed under the GNU Affero General Public
  License v3.0. See [LICENSE](LICENSE).
- **Generated data** in `data/build/` is not covered by the AGPL. Each part keeps
  the license of the source it was derived from. See
  [data/build/LICENSE](data/build/LICENSE).
- **Raw source files** in `data/raw/` are not included in this repository.
  Run `python -m pipeline.download` to fetch them.

## Data sources

| Source | Used for | License |
|---|---|---|
| [CC-CEDICT](https://www.mdbg.net/chinese/dictionary?page=cedict) (published by MDBG) | Words, pinyin, definitions, simplified/traditional forms | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [Make Me a Hanzi](https://github.com/skishore/makemeahanzi) `dictionary.txt` (commit `bddc96d`) | Character decomposition, radicals, etymology hints | [LGPL-3.0-or-later](https://www.gnu.org/licenses/lgpl-3.0.html) |
| [HSK 3.0 word and character lists](https://github.com/elkmovie/hsk30) by Pleco Inc. (commit `7f3d4fd`), from the official standard GF0025-2021 (source: [www.chinesetest.cn](https://www.chinesetest.cn)) | Learning order: HSK level of each word and character, handwriting lists | [MIT](https://github.com/elkmovie/hsk30/blob/master/LICENSE), © 2021 Pleco Inc. See note below. |
| [Shiberu Chinese (Mandarin) Word Frequency List 2026](https://shiberu.app/chinese-frequency-list) by Shiberu | Word frequency, Simplified (mainland) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [Shiberu Traditional Chinese (Taiwan) Word Frequency List 2026](https://shiberu.app/traditional-chinese-frequency-list) by Shiberu | Word frequency, Traditional (Taiwan) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [Unihan database](https://www.unicode.org/reports/tr38/) (Unicode 18.0.0) `Unihan_Readings.txt`, by Unicode, Inc. | Character readings and how often each reading is used, to tell which reading a word uses (一个 → 个 gè) and to add readings CC-CEDICT lacks (钥 yào) | [Unicode License v3](https://www.unicode.org/license.txt) |

Notes:
- MDBG does not allow scripted downloads of CC-CEDICT. Download
  `cedict_1_0_ts_utf-8_mdbg.txt.gz` by hand from the link above into `data/raw/`.
- Only Make Me a Hanzi's `dictionary.txt` is used. Its `graphics.txt` (stroke
  data) has a different license (Arphic Public License) and is not used.
- The HSK lists come from the Chinese Proficiency Grading Standards for
  International Chinese Language Education (GF0025-2021), published by the
  Ministry of Education of the People's Republic of China. Pleco Inc. OCR'd
  them from the official PDF and published them under the MIT license. The
  official standard itself has no stated license for its lists; only the
  word-to-level mapping is used here.
- The Shiberu lists are built from FineWeb-2, HPLT, CC-100, forum and Q&A
  collections (Zhihu, Baidu Tieba, Hupu, PTT, Dcard), OpenSubtitles and Chinese
  Wikipedia. Their full source credits are in
  [data/build/LICENSE](data/build/LICENSE).
- From Unihan only these reading fields are used: `kHanyuPinlu` (reading
  frequencies from the *Xiandai Hanyu Pinlu Cidian*), `kXHC1983` (readings in
  the *Xiandai Hanyu Cidian*), `kHanyuPinyin` (readings in the *Hanyu Da
  Zidian*) and `kMandarin` (most customary reading).
