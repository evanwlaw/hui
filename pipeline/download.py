"""Fetch raw source data into data/raw/ and record where it came from.

Sources:
- CC-CEDICT (CC BY-SA 4.0). MDBG prohibits scripted access, so you download
  the .gz by hand into data/raw/. This script checks it and unzips it.
- Make Me a Hanzi dictionary.txt, fetched from GitHub at a pinned commit.

Usage: python -m pipeline.download [--force]
"""

from __future__ import annotations

import argparse
import datetime
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
MANIFEST_NAME = "sources.json"
USER_AGENT = "huiyi-data-pipeline/0.1"
TIMEOUT_SECONDS = 60

CEDICT_PAGE = "https://www.mdbg.net/chinese/dictionary?page=cedict"
CEDICT_URL = "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz"
CEDICT_GZ_NAME = "cedict_1_0_ts_utf-8_mdbg.txt.gz"
CEDICT_OUT_NAME = "cedict_ts.u8"
CEDICT_MIN_ENTRIES = 100_000

MMAH_COMMIT = "bddc96d41bef78427ed0e034e9f7e31d71fd1b92"
MMAH_URL = (
    "https://raw.githubusercontent.com/skishore/makemeahanzi/"
    f"{MMAH_COMMIT}/dictionary.txt"
)
MMAH_OUT_NAME = "makemeahanzi_dictionary.txt"
MMAH_MIN_ENTRIES = 9_000

# Traditional Simplified [pin1 yin1] /def 1/def 2/
CEDICT_LINE = re.compile(r"^\S+ \S+ \[[^\]]*\] /.*/$")


def fetch(url: str) -> bytes:
    """Download url and return the response body. Raises on HTTP errors."""
    response = requests.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return response.content


def gunzip(data: bytes) -> bytes:
    """Gzip-compressed bytes in, decompressed bytes out."""
    return gzip.decompress(data)


def sha256_hex(data: bytes) -> str:
    """Bytes in, hex SHA-256 digest out."""
    return hashlib.sha256(data).hexdigest()


def check_cedict(text: str, min_entries: int = CEDICT_MIN_ENTRIES) -> dict[str, str]:
    """CC-CEDICT text in, its '#! key=value' header as a dict out.

    Raises ValueError if the header has no date, a data line is malformed,
    or there are fewer than min_entries entries.
    """
    header: dict[str, str] = {}
    entries = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if line.startswith("#! ") and "=" in line:
            key, _, value = line[3:].partition("=")
            header[key.strip()] = value.strip()
        elif line.startswith("#") or not line.strip():
            continue
        elif CEDICT_LINE.match(line):
            entries += 1
        else:
            raise ValueError(f"CC-CEDICT line {number} is malformed: {line!r}")
    if "date" not in header:
        raise ValueError("CC-CEDICT header has no '#! date=' line")
    if entries < min_entries:
        raise ValueError(f"CC-CEDICT has {entries} entries, expected >= {min_entries}")
    return header


def check_mmah(text: str, min_entries: int = MMAH_MIN_ENTRIES) -> int:
    """Make Me a Hanzi dictionary.txt text in, number of entries out.

    Raises ValueError if a line isn't a JSON object with a 'character' key,
    or there are fewer than min_entries entries.
    """
    entries = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"Make Me a Hanzi line {number} is not JSON") from error
        if not isinstance(entry, dict) or "character" not in entry:
            raise ValueError(f"Make Me a Hanzi line {number} has no 'character'")
        entries += 1
    if entries < min_entries:
        raise ValueError(
            f"Make Me a Hanzi has {entries} entries, expected >= {min_entries}"
        )
    return entries


def save_atomic(data: bytes, dest: Path) -> None:
    """Write data to dest so that dest is either the old file or the full new one."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp"
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(data)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, dest)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def make_record(
    url: str, data: bytes, retrieved_at: str, extra: dict[str, Any]
) -> dict[str, Any]:
    """Source details in, one manifest entry (url, date, hash, size, extras) out."""
    return {
        "url": url,
        "retrieved_at": retrieved_at,
        "sha256": sha256_hex(data),
        "bytes": len(data),
        **extra,
    }


def prepare_cedict(raw_dir: Path, force: bool, now: str) -> dict[str, Any] | None:
    """Check and unzip the hand-downloaded CC-CEDICT .gz in raw_dir.

    Returns a manifest record, or None if skipped or the .gz is missing.
    """
    gz_path = raw_dir / CEDICT_GZ_NAME
    out_path = raw_dir / CEDICT_OUT_NAME
    if out_path.exists() and not force:
        print(f"skip  {out_path.name} (exists; use --force to redo)")
        return None
    if not gz_path.exists():
        print(
            f"MISSING {gz_path}\n"
            f"  MDBG does not allow scripted downloads. Download it by hand from\n"
            f"  {CEDICT_PAGE}\n"
            f"  ({CEDICT_URL})\n"
            f"  and save it as {gz_path}, then run this again."
        )
        return None
    data = gunzip(gz_path.read_bytes())
    header = check_cedict(data.decode("utf-8"))
    save_atomic(data, out_path)
    print(f"ok    {out_path.name} (CC-CEDICT {header.get('date')})")
    return make_record(
        CEDICT_URL,
        data,
        now,
        {
            "file": out_path.name,
            "license": "CC BY-SA 4.0",
            "cedict_date": header["date"],
            "cedict_entries_header": header.get("entries", ""),
        },
    )


def download_mmah(raw_dir: Path, force: bool, now: str) -> dict[str, Any] | None:
    """Fetch Make Me a Hanzi dictionary.txt into raw_dir.

    Returns a manifest record, or None if skipped.
    """
    out_path = raw_dir / MMAH_OUT_NAME
    if out_path.exists() and not force:
        print(f"skip  {out_path.name} (exists; use --force to redo)")
        return None
    data = fetch(MMAH_URL)
    entries = check_mmah(data.decode("utf-8"))
    save_atomic(data, out_path)
    print(f"ok    {out_path.name} ({entries} entries)")
    return make_record(
        MMAH_URL,
        data,
        now,
        {"file": out_path.name, "commit": MMAH_COMMIT, "entries": entries},
    )


def main(argv: list[str] | None = None, raw_dir: Path = RAW_DIR) -> int:
    """Command-line args in, exit code out (1 if a source is still missing)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="redo existing files")
    args = parser.parse_args(argv)

    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    manifest_path = raw_dir / MANIFEST_NAME
    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    )

    for name, record in [
        ("cc-cedict", prepare_cedict(raw_dir, args.force, now)),
        ("makemeahanzi-dictionary", download_mmah(raw_dir, args.force, now)),
    ]:
        if record is not None:
            manifest[name] = record

    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    save_atomic(text.encode("utf-8"), manifest_path)

    missing = not (raw_dir / CEDICT_OUT_NAME).exists()
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
