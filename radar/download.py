"""Fetch NHTSA's flat files into RAW_ROOT/<date>/, skipping files that have not changed."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.request
import zipfile
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

from radar.layouts import SOURCES

BASE = "https://static.nhtsa.gov/odi/ffdd/"
USER_AGENT = "recall-radar/1.0"


def raw_root() -> Path:
    return Path(os.environ.get("RAW_ROOT") or "data/raw")


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def zip_is_whole(path: Path) -> bool:
    """A half-written zip has no directory at its end; a damaged one fails its checksums."""
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.testzip() is None
    except zipfile.BadZipFile:
        return False


def fetch(source: str, root: Path) -> tuple[Path, bool]:
    """Return (local path, downloaded now). The folder is the date NHTSA last changed the file."""
    request = urllib.request.Request(BASE + source, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        changed = parsedate_to_datetime(response.headers["Last-Modified"])
        target = root / changed.date().isoformat() / Path(source).name
        if target.exists():
            return target, False
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".part")
        with partial.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
    if not zip_is_whole(partial):
        partial.unlink()
        raise OSError(f"{source}: the download is incomplete; skipping it until the next run")
    partial.rename(target)
    return target, True


def latest(name: str, root: Path) -> Path | None:
    found = sorted(root.glob(f"*/{name}"))
    return found[-1] if found else None


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    root = raw_root()
    for source in SOURCES:
        for attempt in range(3):
            try:
                path, fresh = fetch(source, root)
                break
            except OSError as error:
                if attempt == 2:
                    raise
                print(f"retrying {source}: {error}")
                time.sleep(5 * (attempt + 1))
        entry = {
            "file": str(path),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "downloaded": fresh,
            "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        print(json.dumps(entry))


if __name__ == "__main__":
    main()
