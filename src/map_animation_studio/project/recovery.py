"""Project manifest backup and recovery helpers."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from map_animation_studio.project.manager import PROJECT_FILE, ProjectError, PROJECT_VERSION


def recover_project_manifest(folder: Path) -> tuple[dict[str, Any], bool]:
    """Load the primary project manifest or recover from its last valid backup."""
    folder = folder.expanduser().resolve()
    primary = folder / PROJECT_FILE
    backup = folder / f"{PROJECT_FILE}.bak"
    primary_error: Exception | None = None
    for candidate, recovered in ((primary, False), (backup, True)):
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Project manifest root must be an object")
            if data.get("schema_version") != PROJECT_VERSION:
                raise ValueError(f"Unsupported project schema version: {data.get('schema_version')}")
            if recovered:
                shutil.copy2(candidate, primary)
            return data, recovered
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            if not recovered:
                primary_error = exc
    raise ProjectError(
        f"Project manifest and backup are unreadable. "
        f"Primary error: {primary_error}; backup: {backup}"
    )
