"""Small deterministic cache helpers for derived project artifacts."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def file_fingerprint(path: Path) -> str:
    """Return a stable content fingerprint for a file using streaming SHA-256."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def cache_key(*, source: Path, settings: dict[str, Any], version: int = 1) -> str:
    payload = {
        "source_sha256": file_fingerprint(source),
        "settings": settings,
        "cache_version": version,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def read_cache_metadata(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def write_cache_metadata(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temporary.replace(path)


def directory_size_bytes(path: Path) -> int:
    """Return total size of files under path. Missing paths count as zero."""
    total = 0
    if not path.exists():
        return 0
    for root, _, files in os.walk(path):
        root_path = Path(root)
        for name in files:
            try:
                total += (root_path / name).stat().st_size
            except OSError:
                continue
    return total


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(max(0, size))
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def clear_directory_contents(path: Path, *, keep_root: bool = True) -> tuple[int, int]:
    """Delete files/subdirectories under path. Returns (removed_items, freed_bytes)."""
    removed = 0
    freed = 0
    if not path.exists():
        return removed, freed
    for child in sorted(path.iterdir(), key=lambda p: str(p)):
        try:
            if child.is_file() or child.is_symlink():
                size = child.stat().st_size
                child.unlink()
                removed += 1
                freed += size
            elif child.is_dir():
                size = directory_size_bytes(child)
                import shutil

                shutil.rmtree(child)
                removed += 1
                freed += size
        except OSError:
            continue
    if not keep_root:
        try:
            path.rmdir()
        except OSError:
            pass
    return removed, freed
