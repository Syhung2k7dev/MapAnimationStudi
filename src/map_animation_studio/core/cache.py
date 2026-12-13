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


def prune_directory(
    path: Path,
    *,
    max_total_bytes: int | None = None,
    max_age_days: int | None = None,
) -> tuple[int, int]:
    """Prune cache files by age/size. Oldest files removed first. Returns (removed, freed)."""
    import time

    if not path.exists():
        return 0, 0
    files: list[tuple[float, Path, int]] = []
    for root, _, names in os.walk(path):
        root_path = Path(root)
        for name in names:
            file_path = root_path / name
            try:
                stat = file_path.stat()
            except OSError:
                continue
            files.append((stat.st_mtime, file_path, stat.st_size))
    files.sort(key=lambda item: item[0])  # oldest first
    now = time.time()
    removed = 0
    freed = 0
    total = sum(size for _, _, size in files)
    for mtime, file_path, size in files:
        too_old = max_age_days is not None and (now - mtime) > max_age_days * 86400
        too_big = max_total_bytes is not None and total > max_total_bytes
        if not too_old and not too_big:
            continue
        try:
            file_path.unlink()
            removed += 1
            freed += size
            total -= size
        except OSError:
            continue
    # remove empty dirs
    for root, dirs, names in os.walk(path, topdown=False):
        if names or dirs:
            continue
        root_path = Path(root)
        if root_path == path:
            continue
        try:
            root_path.rmdir()
        except OSError:
            pass
    return removed, freed
