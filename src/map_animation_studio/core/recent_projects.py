"""Small persistent recent-project index for desktop navigation."""
from __future__ import annotations

import json
from pathlib import Path

from map_animation_studio.core.config import APP_DIR
from map_animation_studio.project.manager import PROJECT_FILE


RECENT_FILE = APP_DIR / "recent_projects.json"
MAX_RECENT_PROJECTS = 10


def load_recent_projects() -> list[Path]:
    try:
        values = json.loads(RECENT_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(values, list):
        return []
    result: list[Path] = []
    for value in values:
        try:
            folder = Path(str(value)).expanduser().resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if (folder / PROJECT_FILE).is_file() and folder not in result:
            result.append(folder)
        if len(result) >= MAX_RECENT_PROJECTS:
            break
    return result


def add_recent_project(folder: Path) -> list[Path]:
    folder = folder.expanduser().resolve()
    if not (folder / PROJECT_FILE).is_file():
        return load_recent_projects()
    values = [folder, *(item for item in load_recent_projects() if item != folder)]
    values = values[:MAX_RECENT_PROJECTS]
    try:
        RECENT_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = RECENT_FILE.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps([str(item) for item in values], indent=2), encoding="utf-8"
        )
        temporary.replace(RECENT_FILE)
    except OSError:
        return load_recent_projects()
    return values
