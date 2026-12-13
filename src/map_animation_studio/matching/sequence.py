"""Frame-sequence matching with temporal edge continuity and scene-cut resets."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from map_animation_studio.core.cache import file_fingerprint, write_cache_metadata
from map_animation_studio.matching.edge_matcher import (
    MatchingConfig,
    MatchingError,
    match_road_graph_to_mask,
    prepare_road_edges,
    save_match_result,
)


@dataclass(frozen=True)
class SequenceMatchingConfig:
    matching: MatchingConfig = MatchingConfig()
    scene_cut_threshold: float = 0.32
    reset_on_scene_cut: bool = True
    start_index: int = 0
    max_frames: int | None = None

    def validate(self) -> None:
        self.matching.validate()
        if not 0 <= self.scene_cut_threshold <= 1:
            raise ValueError("scene_cut_threshold must be between 0 and 1")
        if self.start_index < 0:
            raise ValueError("start_index cannot be negative")
        if self.max_frames is not None and self.max_frames < 1:
            raise ValueError("max_frames must be positive when provided")


@dataclass
class SequenceMatchSummary:
    frame_count: int
    output_dir: str
    manifest_path: str
    records: list[dict[str, Any]]


def _scene_difference(previous: np.ndarray | None, current: np.ndarray) -> float:
    if previous is None:
        return 0.0
    if previous.shape != current.shape:
        current = cv2.resize(current, (previous.shape[1], previous.shape[0]))
    previous_hist = cv2.calcHist([previous], [0], None, [32], [0, 256])
    current_hist = cv2.calcHist([current], [0], None, [32], [0, 256])
    cv2.normalize(previous_hist, previous_hist)
    cv2.normalize(current_hist, current_hist)
    correlation = cv2.compareHist(previous_hist, current_hist, cv2.HISTCMP_CORREL)
    return float(np.clip((1.0 - correlation) / 2.0, 0.0, 1.0))


def _optical_flow_prior(
    previous_gray: np.ndarray,
    current_gray: np.ndarray,
    previous_roads_path: Path,
) -> np.ndarray | None:
    """Warp the previous selected-road image into the current frame using backward flow."""
    previous_roads = cv2.imread(str(previous_roads_path), cv2.IMREAD_GRAYSCALE)
    if previous_roads is None:
        return None
    if previous_gray.shape != current_gray.shape:
        previous_gray = cv2.resize(
            previous_gray, (current_gray.shape[1], current_gray.shape[0]),
            interpolation=cv2.INTER_AREA,
        )
    if previous_roads.shape != current_gray.shape:
        previous_roads = cv2.resize(
            previous_roads, (current_gray.shape[1], current_gray.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        )
    flow = cv2.calcOpticalFlowFarneback(
        current_gray, previous_gray, None, 0.5, 3, 15, 3, 5, 1.2, 0
    )
    grid_x, grid_y = np.meshgrid(
        np.arange(current_gray.shape[1], dtype=np.float32),
        np.arange(current_gray.shape[0], dtype=np.float32),
    )
    map_x = grid_x + flow[:, :, 0]
    map_y = grid_y + flow[:, :, 1]
    warped = cv2.remap(
        previous_roads, map_x, map_y, cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT, borderValue=0,
    )
    return np.where(warped > 0, 255, 0).astype(np.uint8)


def match_frame_sequence(
    graph: Any,
    processed_dir: Path,
    output_dir: Path,
    config: SequenceMatchingConfig | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> SequenceMatchSummary:
    """Match all *_mask.png files in order and persist per-frame results.

    Previous selected edge IDs are passed into the next frame as a continuity
    preference. A histogram-based scene-cut detector can clear that state.
    """
    config = config or SequenceMatchingConfig()
    config.validate()
    processed_dir = processed_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if not processed_dir.is_dir():
        raise MatchingError(f"Processed frame folder does not exist: {processed_dir}")
    masks = sorted(processed_dir.glob("*_mask.png"))
    masks = masks[config.start_index:]
    if config.max_frames is not None:
        masks = masks[:config.max_frames]
    if not masks:
        raise MatchingError(f"No *_mask.png files found in {processed_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    extraction_manifest = processed_dir.parent / "source" / "frames.json"
    extraction_records: dict[int, float] = {}
    input_fps = 5.0
    if extraction_manifest.is_file():
        try:
            extraction_data = json.loads(extraction_manifest.read_text(encoding="utf-8"))
            input_fps = float(extraction_data.get("config", {}).get("sample_fps", input_fps))
            extraction_records = {
                int(item["index"]): float(item["timestamp_seconds"])
                for item in extraction_data.get("frames", [])
            }
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            extraction_records = {}
    first_mask = cv2.imread(str(masks[0]), cv2.IMREAD_GRAYSCALE)
    if first_mask is None:
        raise MatchingError(f"Could not read processed mask: {masks[0]}")
    prepared_edges = prepare_road_edges(
        graph, first_mask.shape, config.matching.line_thickness,
        config.matching.viewport_crop, config.matching.rotation_degrees,
    )
    graph_digest = hashlib.sha256()
    for edge in prepared_edges:
        graph_digest.update(edge.edge_id.encode("utf-8"))
        graph_digest.update(edge.pixel_indices.tobytes())
    prepared_fingerprint = graph_digest.hexdigest()
    previous_ids: set[str] = set()
    previous_gray: np.ndarray | None = None
    previous_output_path: Path | None = None
    records: list[dict[str, Any]] = []
    total = len(masks)

    for index, mask_path in enumerate(masks, start=1):
        if cancelled and cancelled():
            raise InterruptedError("Sequence matching cancelled; completed frame cache is retained for resume.")
        mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
        gray_path = mask_path.with_name(mask_path.name.replace("_mask.png", "_gray.png"))
        gray = cv2.imread(str(gray_path), cv2.IMREAD_GRAYSCALE)
        if mask is None:
            raise MatchingError(f"Could not read processed mask: {mask_path}")
        if gray is None:
            gray = mask.copy()

        scene_difference = _scene_difference(previous_gray, gray)
        scene_cut = bool(
            previous_gray is not None
            and scene_difference >= config.scene_cut_threshold
        )
        if scene_cut and config.reset_on_scene_cut:
            previous_ids.clear()

        output_path = output_dir / f"{mask_path.stem.replace('_mask', '')}_roads.png"
        metadata_path = output_path.with_suffix(".json")
        cache_digest = hashlib.sha256()
        cache_digest.update(file_fingerprint(mask_path).encode("ascii"))
        if gray_path.is_file():
            cache_digest.update(file_fingerprint(gray_path).encode("ascii"))
        cache_digest.update(prepared_fingerprint.encode("ascii"))
        cache_digest.update(json.dumps(asdict(config.matching), sort_keys=True).encode("utf-8"))
        cache_digest.update(json.dumps(sorted(previous_ids)).encode("utf-8"))
        if previous_output_path is not None and previous_output_path.is_file():
            cache_digest.update(file_fingerprint(previous_output_path).encode("ascii"))
        cache_digest.update(str(scene_cut).encode("ascii"))
        sequence_cache_key = cache_digest.hexdigest()
        metadata = None
        if output_path.is_file() and metadata_path.is_file():
            try:
                cached_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                if cached_metadata.get("sequence_cache_key") == sequence_cache_key:
                    metadata = cached_metadata
            except (OSError, json.JSONDecodeError):
                metadata = None
        if metadata is None:
            motion_prior = None
            if (
                previous_gray is not None
                and previous_output_path is not None
                and previous_output_path.is_file()
                and not (scene_cut and config.reset_on_scene_cut)
                and config.matching.optical_flow_weight > 0
            ):
                motion_prior = _optical_flow_prior(
                    previous_gray, gray, previous_output_path
                )
            result = match_road_graph_to_mask(
                graph,
                mask,
                target_gray=gray,
                config=config.matching,
                previous_edge_ids=previous_ids,
                previous_motion_mask=motion_prior,
                prepared_edges=prepared_edges,
            )
            metadata = save_match_result(result, output_path)
            metadata["sequence_cache_key"] = sequence_cache_key
            write_cache_metadata(metadata_path, metadata)
        previous_ids = set(metadata.get("selected_edge_ids", []))
        previous_gray = gray
        previous_output_path = output_path
        records.append({
            "index": index - 1 + config.start_index,
            "source_mask": mask_path.name,
            "output_image": output_path.name,
            "timestamp_seconds": extraction_records.get(index - 1 + config.start_index),
            "scene_difference": scene_difference,
            "scene_cut": scene_cut,
            "selected_edges": metadata["selected_edges"],
            "candidate_edges": metadata["candidate_edges"],
            "selected_edge_ids": metadata.get("selected_edge_ids", []),
        })
        if progress:
            progress(index, total)

    manifest = {
        "algorithm": "hybrid-sequence-v3-resumable-cache",
        "processed_dir": str(processed_dir),
        "output_dir": str(output_dir),
        "frame_count": len(records),
        "input_fps": input_fps,
        "config": {
            "matching": asdict(config.matching),
            "scene_cut_threshold": config.scene_cut_threshold,
            "reset_on_scene_cut": config.reset_on_scene_cut,
            "start_index": config.start_index,
            "max_frames": config.max_frames,
        },
        "frames": records,
    }
    manifest_path = output_dir / "sequence.json"
    try:
        temporary_manifest = manifest_path.with_suffix(".json.tmp")
        temporary_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        temporary_manifest.replace(manifest_path)
    except OSError as exc:
        raise MatchingError(f"Could not save sequence manifest: {exc}") from exc
    return SequenceMatchSummary(
        frame_count=len(records),
        output_dir=str(output_dir),
        manifest_path=str(manifest_path),
        records=records,
    )
