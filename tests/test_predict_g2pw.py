"""Tests for pipeline/predict_g2pw.py. g2pW itself isn't needed: downloads are faked."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from pipeline import predict_g2pw
from pipeline.download import sha256_hex
from pipeline.merge import build_words
from pipeline.parse_cedict import parse_cedict
from pipeline.predict_g2pw import (
    check_sha256,
    clean_syllables,
    ensure_model,
    ensure_tokenizer,
    phrases_to_predict,
    readings_file,
)

# Real CC-CEDICT lines and Shiberu rows. 更好 and 就行了 aren't in CC-CEDICT.
CEDICT = parse_cedict("""\
不行 不行 [bu4 xing2] /won't do/
銀行 银行 [yin2 hang2] /bank/
""")
SIMPLIFIED = [
    {"word": "更好", "rank": 703, "per_million": 158.937},
    {"word": "银行", "rank": 769, "per_million": 143.681},
    {"word": "不行", "rank": 362, "per_million": 277.234},
    {"word": "就行了", "rank": 1525, "per_million": 73.084},
]


def test_phrases_to_predict_only_words_not_in_dictionary() -> None:
    words = build_words(SIMPLIFIED, [], CEDICT, [])
    assert sorted(phrases_to_predict(words)) == ["就行了", "更好"]


@pytest.mark.parametrize(
    ("word", "answer", "expected"),
    [
        # Real g2pW answers.
        ("长时间", ["chang2", "shi2", "jian1"], ["chang2", "shi2", "jian1"]),
        ("小女孩", ["xiao3", "nv3", "hai2"], ["xiao3", "nü3", "hai2"]),
        ("B型", [None, "xing2"], ["B", "xing2"]),
        ("T恤衫", [None, "xu4", "shan1"], ["T", "xu4", "shan1"]),
        # A Chinese character it couldn't read stays None.
        ("行们", ["xing2", None], ["xing2", None]),
    ],
)
def test_clean_syllables(word: str, answer: list, expected: list) -> None:
    assert clean_syllables(word, answer) == expected


def test_readings_file_keeps_provenance() -> None:
    contents = readings_file({"长时间": ["chang2", "shi2", "jian1"]}, "2026-12-16T00:00:00+00:00")
    assert contents["model"]["revision"] == predict_g2pw.MODEL_REVISION
    assert contents["model"]["sha256"] == predict_g2pw.MODEL_SHA256
    assert contents["tokenizer"]["revision"] == predict_g2pw.TOKENIZER_REVISION
    assert "unknown" in contents["training_data_license"]
    assert contents["phrase_count"] == 1
    assert contents["readings"] == {"长时间": ["chang2", "shi2", "jian1"]}


def test_urls_are_pinned_to_a_revision() -> None:
    assert predict_g2pw.MODEL_REVISION in predict_g2pw.MODEL_URL
    assert "/main/" not in predict_g2pw.MODEL_URL


def test_check_sha256() -> None:
    check_sha256(b"abc", sha256_hex(b"abc"), "x")
    with pytest.raises(ValueError, match="expected SHA-256"):
        check_sha256(b"abc", sha256_hex(b"abd"), "x")


def fake_model_zip() -> bytes:
    """A tiny zip shaped like the real one: G2PWModel/version and G2PWModel/config.py."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("G2PWModel/version", "v2\n")
        archive.writestr("G2PWModel/config.py", "batch_size = 32\n")
    return buffer.getvalue()


def test_ensure_model_downloads_checks_and_unpacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = fake_model_zip()
    monkeypatch.setattr(predict_g2pw, "MODEL_SHA256", sha256_hex(archive))
    requested: list[str] = []

    def get(url: str) -> bytes:
        requested.append(url)
        return archive

    model_dir = ensure_model(tmp_path, get)
    assert (model_dir / "version").read_text() == "v2\n"
    assert requested == [predict_g2pw.MODEL_URL]
    # Second run: already there, no download.
    ensure_model(tmp_path, get)
    assert len(requested) == 1


def test_ensure_model_wrong_checksum_is_never_unpacked(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="expected SHA-256"):
        ensure_model(tmp_path, lambda url: fake_model_zip())
    assert not (tmp_path / predict_g2pw.MODEL_DIR_NAME).exists()


def test_ensure_tokenizer_downloads_pinned_files_once(tmp_path: Path) -> None:
    requested: list[str] = []

    def get(url: str) -> bytes:
        requested.append(url)
        return url.rsplit("/", 1)[-1].encode()

    folder, hashes = ensure_tokenizer(tmp_path, get)
    assert sorted(hashes) == sorted(predict_g2pw.TOKENIZER_FILES)
    assert hashes["vocab.txt"] == sha256_hex(b"vocab.txt")
    assert all(predict_g2pw.TOKENIZER_REVISION in url for url in requested)
    ensure_tokenizer(tmp_path, get)
    assert len(requested) == len(predict_g2pw.TOKENIZER_FILES)
    assert (folder / "vocab.txt").exists()
