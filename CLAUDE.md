# HUIYI
Free, open-source Hanzi trainer for heritage Mandarin speakers:
people who understand spoken Mandarin but can't read characters well.

## Naming
- Product name: HUIYI. Technical identifiers (repo, packages, user agents): `huiyi`.
- Parent brand: Project Hui (projecthui.com). App URL: learn.projecthui.com.
- Never append Chinese characters to the product name. Exception: the README
  heading may carry the subtitle "回忆 → 会意 · from remembering to understanding"
  as smaller text on its own line (`# HUIYI<br><sub><sub>…</sub></sub>`).

## Stack
- pipeline/: Python scripts that build the data. Runs locally only, never deployed.
- api/: FastAPI backend, deployed on Vercel as serverless functions (later)
- web/: React + Vite + TypeScript frontend, deployed on Vercel (later)
- Database: Neon Postgres (later)

## Project layout
- data/raw/   Downloaded source files. Never commit. Never edit by hand.
- data/build/ Generated JSON the app uses. Only scripts write here.
- tests/      pytest tests

## Commands
- Activate env: `source .venv/bin/activate`
- Run tests: `pytest`
- Install a package: `pip install X` then `pip freeze > requirements.txt`

## How we work
- Explain the plan in plain English first. Wait for my OK before writing code.
- Small steps: one function or one file at a time.
- Core algorithms (phonetic families, lookalikes, scheduling): I write the first
  version. You give hints, review, and point out bugs. Never write the first version.
- Boilerplate (downloading, parsing file formats, config) you may write. Explain it after.
- When I'm stuck, ask me a guiding question before giving the answer.
- Never commit or push. I review and commit everything myself.

## How to explain things to me
- Start from what the user of the app would experience: a short user story,
  with mockups or examples where they help. Technical details come after.
- I make every final decision. You recommend; you never decide for me or
  treat something as decided until I say so.
- For each choice, say whether it changes anything a user would notice. If it
  doesn't, say so plainly so I know it's low-stakes, but still let me choose.
- One choice at a time. Show your recommendation and the main alternative
  side by side, each with what it means in practice, then ask one plain question.
- No jargon (join, reference, schema, normalize) without a concrete example.
- When I ask how others do it (Pleco, dictionaries), look it up and cite it;
  don't answer from memory.

## Code conventions
- Python 3, standard library first. numpy/pillow only where needed.
- Type hints on every function. Short docstring saying input and output.
- Functions small and pure where possible: data in, data out, no hidden file reads.
- Pinyin stored with tone numbers (qing3), converted to tone marks only for display.
- Store both simplified and traditional forms for every character.
- Use full words in names: `simplified`/`traditional`, `definitions`, not
  abbreviations like `simp`/`trad`/`defs`.

## Testing
- Every function gets a test in tests/.
- Use real characters with known answers: 们 门 请 清 青 他 她 它 行 长.
- 行 and 长 have multiple pronunciations. Always test that case.

## Data and licenses
- Sources: CC-CEDICT (CC BY-SA), Make Me a Hanzi, Unihan, a spoken-frequency list,
  Kokoro TTS for audio, Tatoeba for example sentences (planned; license to confirm).
- Never add a new data source without telling me its license first.
- Every source and its license must be listed in README.md.

## Don'ts
- Don't add frameworks or libraries without asking.
- Don't change files outside the current task.
- Don't delete data or tests to make something pass.
- The API must not import pipeline-only libraries (Pillow, Kokoro).