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
        "video_processing": {"sample_fps": 5.0, "max_width": 1280, "max_height": 720},
        "preprocessing": {
            "threshold_mode": "otsu",
            "fixed_threshold": 127,
            "invert": False,
            "blur_kernel": 3,
            "morph_kernel": 3,
        },
        "map": {"provider": "OpenStreetMap", "graph_file": None, "bounds": None},
        "registration": {
            "kind": "affine",
            "points": [],
            "matrix": None,
            "mean_error_px": None,
            "max_error_px": None,
        },
        "matching": {
            "mode": "hybrid",
            "road_drawing_weight": 0.55,
            "road_density_weight": 0.25,
            "multi_scale_weight": 0.15,
            "skeleton_weight": 0.10,
            "optical_flow_weight": 0.10,
            "connectivity_weight": 0.08,
            "highway_priority_weight": 0.05,
            "preferred_highways": [],
            "contour_tolerance_px": 5.0,
            "max_edges": 5000,
            "min_score": 0.05,
            "temporal_coherence": 0.7,
            "scene_cut_threshold": 0.32,
            "reset_on_scene_cut": True,
            "viewport_crop": [0.0, 0.0, 1.0, 1.0],
            "rotation_degrees": 0.0,
        },
        "animation": {"mode": "smooth", "output_fps": 15},
        "effects": {
            "brightness": 1.0,
            "contrast": 1.0,
            "gamma": 1.0,
            "invert": False,
            "fade_in_seconds": 0.0,
            "fade_out_seconds": 0.0,
        },
        "export": {
            "format": "mp4",
            "width": 1920,
            "height": 1080,
            "quality": 18,
            "gif_width": 960,
            "gif_height": 540,
            "png_width": 1920,
            "png_height": 1080,
            "background": "black",
        },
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
