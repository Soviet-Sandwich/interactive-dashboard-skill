"""Find candidate invoice files in the watched folder.

The only subtlety worth code: a file that is still being written. A daily run that
opens a PDF mid-upload reads a truncated document and extracts nonsense, so files
whose contents changed in the last few seconds are left for the next run.
"""

from __future__ import annotations

import time
from pathlib import Path

# Editors, sync clients, and browsers all leave partial files behind under these names.
IGNORED_PREFIXES = ("~$", ".~", "._", ".")
IGNORED_SUFFIXES = (".part", ".crdownload", ".tmp", ".download", ".partial")
SETTLE_SECONDS = 15


def scan(
    folder: Path,
    patterns: list[str],
    recursive: bool = True,
    settle_seconds: int = SETTLE_SECONDS,
) -> list[Path]:
    """Return files in `folder` matching `patterns`, oldest first.

    Files still settling (modified within `settle_seconds`) are skipped; they will
    be picked up by the next run once the write has finished.
    """
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise FileNotFoundError(f"Watch folder does not exist: {folder}")

    now = time.time()
    found: dict[Path, float] = {}
    for pattern in patterns:
        for path in folder.rglob(pattern) if recursive else folder.glob(pattern):
            if not path.is_file():
                continue
            if path.name.startswith(IGNORED_PREFIXES) or path.suffix.lower() in IGNORED_SUFFIXES:
                continue
            modified = path.stat().st_mtime
            if now - modified < settle_seconds:
                continue
            found[path.resolve()] = modified
    return sorted(found, key=lambda path: found[path])


def archive(path: Path, archive_folder: Path) -> Path:
    """Move a processed file into the archive, never overwriting an existing name."""
    archive_folder = Path(archive_folder).expanduser()
    archive_folder.mkdir(parents=True, exist_ok=True)
    target = archive_folder / path.name
    counter = 1
    while target.exists():
        target = archive_folder / f"{path.stem}-{counter}{path.suffix}"
        counter += 1
    return Path(path).rename(target)
