"""Ask g2pW for the pinyin of every phrase CC-CEDICT doesn't list; save the answers.

g2pW is a pronunciation model that reads the whole phrase (it knows 长时间
is chang2, not zhang3). It's a second opinion for our own dictionary-based
guess (pipeline/match_readings.py), never the final word: it follows Taiwan
pronunciation (研究 yan2 jiu4), and HUIYI teaches mainland pronunciation.

Run by hand, once per rebuild, in its own environment (about 2.3 GB):

  python3 -m venv .venv-g2pw
  .venv-g2pw/bin/pip install -r requirements-g2pw.txt
  .venv-g2pw/bin/python -m pipeline.predict_g2pw

It writes data/raw/g2pw_readings.json and records it in sources.json. The
rest of the pipeline only reads that file; nothing else imports g2pW, and the
API never does. Model-made readings stay in their own file, apart from the
hand-checked corrections.

The model (Apache-2.0) and its tokenizer (bert-base-chinese, Apache-2.0) are
pinned to exact revisions and checked by SHA-256. The model's training data
(MPB, the authors' in-house dataset) has no published license; see README.
"""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
import zipfile
from pathlib import Path
from typing import Any, Callable

from pipeline.download import (
    MANIFEST_NAME,
    RAW_DIR,
    fetch,
    make_record,
    save_atomic,
    sha256_hex,
)
from pipeline.match_readings import is_chinese
from pipeline.merge import WordRecord, load_words

MODEL_REPOSITORY = "YC-Chen/g2pW"
MODEL_REVISION = "fb4784f7dce8466a53dd4f3552f5a4c5b657b90c"
MODEL_FILE = "G2PWModel-v2-onnx.zip"
MODEL_URL = f"https://huggingface.co/{MODEL_REPOSITORY}/resolve/{MODEL_REVISION}/{MODEL_FILE}"
MODEL_SHA256 = "699f3c1fd7fb0e2c2d49ed2486826fd5bff233fee7759350a91c3b49aedc4ed2"
MODEL_DIR_NAME = "g2pw_model"
# The zip holds one folder; g2pW reads (and runs) its config.py, which is
# why the zip's checksum is checked before unpacking.
MODEL_ZIP_FOLDER = "G2PWModel"

TOKENIZER_REPOSITORY = "google-bert/bert-base-chinese"
TOKENIZER_REVISION = "8f23c25b06e129b6c986331a13d8d025a92cf0ea"
TOKENIZER_FILES = ("vocab.txt", "tokenizer_config.json", "config.json")
TOKENIZER_DIR_NAME = "bert_base_chinese"

OUT_NAME = "g2pw_readings.json"
MANIFEST_KEY = "g2pw-readings"
BATCH_SIZE = 256
CHUNK_SIZE = 1_000


def phrases_to_predict(words: list[WordRecord]) -> list[str]:
    """Word records in, the simplified form of every word not in CC-CEDICT out (很多, 更好)."""
    return [word["simplified"] for word in words if not word["in_dictionary"]]


def clean_syllables(word: str, syllables: list[str | None]) -> list[str | None]:
    """A phrase and g2pW's answer in, the answer in our pinyin style out.

    Lower case, v written as ü (nv3 -> nü3). Letters stay as written, the
    way our own guess keeps them (B型: None -> "B"). A Chinese character
    g2pW couldn't read stays None.
    """
    cleaned: list[str | None] = []
    for character, syllable in zip(word, syllables):
        if not is_chinese(character):
            cleaned.append(character)
        elif syllable is None:
            cleaned.append(None)
        else:
            cleaned.append(syllable.lower().replace("v", "ü"))
    return cleaned


def readings_file(predictions: dict[str, list[str | None]], created_at: str) -> dict[str, Any]:
    """g2pW's cleaned answers in, the saved file's contents (answers plus provenance) out."""
    return {
        "created_at": created_at,
        "model": {
            "repository": MODEL_REPOSITORY,
            "revision": MODEL_REVISION,
            "file": MODEL_FILE,
            "sha256": MODEL_SHA256,
            "license": "Apache-2.0",
        },
        "tokenizer": {
            "repository": TOKENIZER_REPOSITORY,
            "revision": TOKENIZER_REVISION,
            "license": "Apache-2.0",
        },
        "training_data_license": "unknown (in-house MPB dataset, no published license)",
        "phrase_count": len(predictions),
        "readings": predictions,
    }


def check_sha256(data: bytes, expected: str, name: str) -> None:
    """Bytes, their expected SHA-256 and a name in; raises ValueError if they don't match."""
    actual = sha256_hex(data)
    if actual != expected:
        raise ValueError(f"{name}: expected SHA-256 {expected}, got {actual}")


def ensure_model(raw_dir: Path, get: Callable[[str], bytes] = fetch) -> Path:
    """Raw data folder in, the unpacked g2pW model folder out.

    Downloads and checks the pinned zip only if the folder isn't there yet.
    A zip with the wrong checksum is never unpacked.
    """
    model_dir = raw_dir / MODEL_DIR_NAME / MODEL_ZIP_FOLDER
    if (model_dir / "version").exists():
        return model_dir
    archive = get(MODEL_URL)
    check_sha256(archive, MODEL_SHA256, MODEL_FILE)
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        zipped.extractall(raw_dir / MODEL_DIR_NAME)
    return model_dir


def ensure_tokenizer(raw_dir: Path, get: Callable[[str], bytes] = fetch) -> tuple[Path, dict[str, str]]:
    """Raw data folder in; the tokenizer folder and each file's SHA-256 out.

    Files come from the pinned revision and are downloaded only if missing.
    """
    tokenizer_dir = raw_dir / TOKENIZER_DIR_NAME
    hashes: dict[str, str] = {}
    for name in TOKENIZER_FILES:
        path = tokenizer_dir / name
        if not path.exists():
            url = f"https://huggingface.co/{TOKENIZER_REPOSITORY}/resolve/{TOKENIZER_REVISION}/{name}"
            save_atomic(get(url), path)
        hashes[name] = sha256_hex(path.read_bytes())
    return tokenizer_dir, hashes


def predict(phrases: list[str], model_dir: Path, tokenizer_dir: Path) -> dict[str, list[str | None]]:
    """Phrases in, g2pW's cleaned answer for each out. Needs requirements-g2pw.txt installed."""
    # Never reach the network from here: everything is pinned and already downloaded.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from g2pw import G2PWConverter  # only installed in the g2pW environment

    converter = G2PWConverter(
        model_dir=str(model_dir),
        style="pinyin",
        model_source=str(tokenizer_dir),
        enable_non_tradional_chinese=True,  # (sic) lets it read simplified characters
        num_workers=0,
        batch_size=BATCH_SIZE,
    )
    predictions: dict[str, list[str | None]] = {}
    for start in range(0, len(phrases), CHUNK_SIZE):
        chunk = phrases[start : start + CHUNK_SIZE]
        for phrase, answer in zip(chunk, converter(chunk)):
            predictions[phrase] = clean_syllables(phrase, answer)
        print(f"g2pW  {start + len(chunk)}/{len(phrases)}", flush=True)
    return predictions


def main(raw_dir: Path = RAW_DIR) -> int:
    """Run g2pW on every phrase not in CC-CEDICT; save the file and its manifest record. Exit code out."""
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    model_dir = ensure_model(raw_dir)
    tokenizer_dir, tokenizer_hashes = ensure_tokenizer(raw_dir)
    phrases = phrases_to_predict(load_words(raw_dir))
    contents = readings_file(predict(phrases, model_dir, tokenizer_dir), now)
    contents["tokenizer"]["sha256"] = tokenizer_hashes
    data = (json.dumps(contents, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
    save_atomic(data, raw_dir / OUT_NAME)

    manifest_path = raw_dir / MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    manifest[MANIFEST_KEY] = make_record(
        MODEL_URL,
        data,
        now,
        {
            "file": OUT_NAME,
            "generated_by": "pipeline/predict_g2pw.py",
            "model_revision": MODEL_REVISION,
            "model_sha256": MODEL_SHA256,
            "tokenizer_revision": TOKENIZER_REVISION,
            "license": "Apache-2.0 (model and tokenizer); training data license unknown",
            "phrase_count": len(phrases),
        },
    )
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    save_atomic(text.encode("utf-8"), manifest_path)
    print(f"ok    {OUT_NAME} ({len(phrases)} phrases)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
