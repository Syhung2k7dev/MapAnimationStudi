import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_FILE = "project.json"
PROJECT_VERSION = 1


class ProjectError(Exception):
    pass


def create_project(folder: Path, name: str) -> dict[str, Any]:
    folder = folder.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / PROJECT_FILE).exists():
        raise ProjectError(f"A project already exists in {folder}")
    now = datetime.now(timezone.utc).isoformat()
    manifest: dict[str, Any] = {
        "schema_version": PROJECT_VERSION,
        "name": name.strip() or folder.name,
        "created_at": now,
        "updated_at": now,
        "source_video": None,
        "video": {"fps": None, "width": None, "height": None, "duration_seconds": None},
        "map": {"provider": "OpenStreetMap", "graph_file": None, "bounds": None},
        "matching": {"mode": "hybrid", "road_drawing_weight": 0.5, "road_density_weight": 0.5, "temporal_coherence": 0.7},
        "animation": {"mode": "smooth", "output_fps": 15},
        "export": {"format": "mp4", "width": 1920, "height": 1080},
    }
    save_project(folder, manifest)
    for child in ("source", "map", "frames", "matching", "preview", "export"):
        (folder / child).mkdir(exist_ok=True)
    return manifest


def save_project(folder: Path, manifest: dict[str, Any]) -> None:
    folder = folder.expanduser().resolve()
    folder.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    temporary = folder / (PROJECT_FILE + ".tmp")
    primary = folder / PROJECT_FILE
    backup = folder / (PROJECT_FILE + ".bak")
    try:
        temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        if primary.is_file():
            shutil.copy2(primary, backup)
        temporary.replace(primary)
    except OSError as exc:
        raise ProjectError(f"Could not save project: {exc}") from exc


def load_project(folder: Path) -> dict[str, Any]:
    from map_animation_studio.project.recovery import recover_project_manifest

    manifest, recovered = recover_project_manifest(folder)
    if recovered:
        manifest["_recovered_from_backup"] = True
    return manifest
