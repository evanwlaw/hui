# HUIYI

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

Notes:
- MDBG does not allow scripted downloads of CC-CEDICT. Download
  `cedict_1_0_ts_utf-8_mdbg.txt.gz` by hand from the link above into `data/raw/`.
- Only Make Me a Hanzi's `dictionary.txt` is used. Its `graphics.txt` (stroke
  data) has a different license (Arphic Public License) and is not used.
