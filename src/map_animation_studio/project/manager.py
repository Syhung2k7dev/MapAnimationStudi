import json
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
    try:
        temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary.replace(folder / PROJECT_FILE)
    except OSError as exc:
        raise ProjectError(f"Could not save project: {exc}") from exc


def load_project(folder: Path) -> dict[str, Any]:
    path = folder.expanduser().resolve() / PROJECT_FILE
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Could not load project at {path}: {exc}") from exc
    if manifest.get("schema_version") != PROJECT_VERSION:
        raise ProjectError(f"Unsupported project schema version: {manifest.get('schema_version')}")
    return manifest
