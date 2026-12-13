"""Project asset integrity checks."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from map_animation_studio.core.cache import file_fingerprint


def _resolve(folder: Path, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = folder / path
    return path.resolve()


def inspect_project(folder: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Inspect project references without modifying any project files."""
    folder = folder.expanduser().resolve()
    checks: list[dict[str, Any]] = []

    source = _resolve(folder, manifest.get("source_video"))
    source_status = "ok" if source and source.is_file() else ("missing" if source else "not_set")
    source_detail: dict[str, Any] = {
        "name": "Source video",
        "status": source_status,
        "path": str(source) if source else None,
    }
    expected_sha = manifest.get("source_video_sha256")
    if source and source.is_file() and expected_sha:
        try:
            actual = file_fingerprint(source)
            source_detail["sha256"] = actual
            if actual != expected_sha:
                source_detail["status"] = "changed"
                source_detail["expected_sha256"] = expected_sha
        except OSError:
            source_detail["status"] = "invalid"
    checks.append(source_detail)

    map_settings = manifest.get("map")
    if not isinstance(map_settings, dict):
        map_settings = {}
    graph = _resolve(folder, map_settings.get("graph_file"))
    graph_status = "ok" if graph and graph.is_file() else ("missing" if graph else "not_set")
    graph_detail: dict[str, Any] = {
        "name": "OSM road graph",
        "status": graph_status,
        "path": str(graph) if graph else None,
    }
    if graph and graph.is_file():
        if graph.suffix.lower() != ".graphml":
            graph_detail["status"] = "invalid"
        else:
            try:
                # lightweight validation: parseable XML header/size
                size = graph.stat().st_size
                graph_detail["bytes"] = size
                if size <= 0:
                    graph_detail["status"] = "invalid"
            except OSError:
                graph_detail["status"] = "invalid"
    checks.append(graph_detail)

    source_frames = folder / "frames" / "source"
    source_count = len(list(source_frames.glob("frame_*.*"))) if source_frames.is_dir() else 0
    checks.append({
        "name": "Extracted frames",
        "status": "ok" if source_count else "not_ready",
        "count": source_count,
        "path": str(source_frames),
    })

    processed_frames = folder / "frames" / "processed"
    mask_count = len(list(processed_frames.glob("*_mask.png"))) if processed_frames.is_dir() else 0
    checks.append({
        "name": "Preprocessed masks",
        "status": "ok" if mask_count else "not_ready",
        "count": mask_count,
        "path": str(processed_frames),
    })

    sequence_manifest = folder / "matching" / "sequence" / "sequence.json"
    sequence_status = "not_ready"
    sequence_count = 0
    if sequence_manifest.is_file():
        try:
            sequence_data = json.loads(sequence_manifest.read_text(encoding="utf-8"))
            sequence_count = len(sequence_data.get("frames", []))
            missing = []
            for item in sequence_data.get("frames", []):
                name = item.get("output_image") if isinstance(item, dict) else None
                output = (sequence_manifest.parent / name).resolve() if name else None
                if (
                    output is None
                    or sequence_manifest.parent.resolve() not in output.parents
                    or not output.is_file()
                ):
                    missing.append(name or "<missing output_image>")
            sequence_status = "ok" if sequence_count and not missing else "missing"
        except (OSError, json.JSONDecodeError, TypeError):
            sequence_status = "invalid"
    checks.append({
        "name": "Matched sequence",
        "status": sequence_status,
        "count": sequence_count,
        "path": str(sequence_manifest),
    })

    reg = manifest.get("registration") if isinstance(manifest.get("registration"), dict) else {}
    points = reg.get("points", []) if isinstance(reg.get("points"), list) else []
    checks.append({
        "name": "Registration",
        "status": "ok" if reg.get("matrix") else ("not_set" if not points else "incomplete"),
        "count": len(points),
    })

    blocking = [item for item in checks if item["status"] in {"missing", "invalid"}]
    ready = all(item["status"] == "ok" for item in checks)
    return {
        "project": str(folder),
        "ready": ready,
        "blocking_issues": len(blocking),
        "checks": checks,
    }
