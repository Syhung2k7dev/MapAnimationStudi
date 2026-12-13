"""Deterministic hybrid road-to-image edge selection baseline."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np


class MatchingError(Exception):
    """Raised when matching inputs are incompatible or unusable."""


@dataclass(frozen=True)
class MatchingConfig:
    road_drawing_weight: float = 0.65
    road_density_weight: float = 0.35
    contour_tolerance_px: float = 5.0
    max_edges: int = 5000
    min_score: float = 0.05
    temporal_coherence: float = 0.0
    line_thickness: int = 1

    def validate(self) -> None:
        if self.road_drawing_weight < 0 or self.road_density_weight < 0:
            raise ValueError("Matching weights cannot be negative")
        if self.road_drawing_weight + self.road_density_weight <= 0:
            raise ValueError("At least one matching weight must be positive")
        if self.contour_tolerance_px <= 0:
            raise ValueError("contour_tolerance_px must be positive")
        if self.max_edges < 1 or self.line_thickness < 1:
            raise ValueError("max_edges and line_thickness must be positive")
        if not 0 <= self.min_score <= 1 or not 0 <= self.temporal_coherence <= 1:
            raise ValueError("min_score and temporal_coherence must be between 0 and 1")


@dataclass
class MatchResult:
    image: np.ndarray
    selected_edge_ids: list[str]
    scores: list[dict[str, float | str]]
    metadata: dict[str, Any]


def _load_osmnx() -> Any:
    try:
        import osmnx as ox
    except ImportError as exc:
        raise MatchingError(
            'OSMnx is optional. Install geospatial dependencies with: pip install -e ".[geo]"'
        ) from exc
    return ox


def _iter_lines(geometry: Any) -> Iterable[Any]:
    if geometry is None or geometry.is_empty:
        return
    if geometry.geom_type == "LineString":
        yield geometry
    elif geometry.geom_type == "MultiLineString":
        yield from geometry.geoms
    elif geometry.geom_type == "GeometryCollection":
        for part in geometry.geoms:
            yield from _iter_lines(part)


def _edge_key(value: Any) -> str:
    return "|".join(str(part) for part in value) if isinstance(value, tuple) else str(value)


def match_road_graph_to_mask(
    graph: Any,
    target_mask: np.ndarray,
    target_gray: np.ndarray | None = None,
    config: MatchingConfig | None = None,
    previous_edge_ids: set[str] | None = None,
) -> MatchResult:
    """Select road edges that best reproduce a target foreground mask.

    Drawing score rewards edges close to target contours. Density score rewards
    edges crossing brighter target pixels. A small temporal bonus can retain
    previously selected edges to reduce flicker between adjacent frames.
    """
    config = config or MatchingConfig()
    config.validate()
    if target_mask is None or target_mask.ndim != 2 or target_mask.size == 0:
        raise MatchingError("target_mask must be a non-empty single-channel image")
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise MatchingError("Cannot match an empty road graph")
    height, width = target_mask.shape
    if target_gray is not None and (
        target_gray.ndim != 2 or target_gray.shape != target_mask.shape
    ):
        raise MatchingError("target_gray must have the same dimensions as target_mask")

    ox = _load_osmnx()
    try:
        projected = ox.project_graph(graph)
        _, edges = ox.graph_to_gdfs(projected, nodes=True, edges=True, fill_edge_geometry=True)
    except Exception as exc:
        raise MatchingError(f"Could not prepare graph geometries: {exc}") from exc

    geometries = [geom for geom in edges.geometry if geom is not None and not geom.is_empty]
    if not geometries:
        raise MatchingError("Road graph has no usable geometries")
    min_x = min(geom.bounds[0] for geom in geometries)
    min_y = min(geom.bounds[1] for geom in geometries)
    max_x = max(geom.bounds[2] for geom in geometries)
    max_y = max(geom.bounds[3] for geom in geometries)
    span_x, span_y = max_x - min_x, max_y - min_y
    if span_x <= 0 or span_y <= 0:
        raise MatchingError("Road graph has degenerate spatial bounds")

    margin = max(2, min(width, height) // 30)
    scale = min((width - 2 * margin) / span_x, (height - 2 * margin) / span_y)
    offset_x = (width - span_x * scale) / 2
    offset_y = (height - span_y * scale) / 2

    mask = np.where(target_mask > 0, 255, 0).astype(np.uint8)
    contour_map = np.zeros_like(mask)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        cv2.drawContours(contour_map, contours, -1, 255, 1)
    distance_to_contour = cv2.distanceTransform(
        cv2.bitwise_not(contour_map), cv2.DIST_L2, 3
    )
    gray = (
        np.where(mask > 0, 255, 0).astype(np.uint8)
        if target_gray is None
        else np.clip(target_gray, 0, 255).astype(np.uint8)
    )

    candidates: list[dict[str, Any]] = []
    line_type = cv2.LINE_8
    for edge_id, row in edges.iterrows():
        edge_canvas = np.zeros_like(mask)
        drew = False
        for line in _iter_lines(row.geometry):
            coords = np.asarray(line.coords, dtype=np.float64)
            if len(coords) < 2:
                continue
            px = offset_x + (coords[:, 0] - min_x) * scale
            py = height - (offset_y + (coords[:, 1] - min_y) * scale)
            points = np.rint(np.column_stack((px, py))).astype(np.int32)
            cv2.polylines(
                edge_canvas, [points.reshape((-1, 1, 2))], False,
                255, config.line_thickness, line_type,
            )
            drew = True
        if not drew:
            continue
        ys, xs = np.nonzero(edge_canvas)
        if len(xs) == 0:
            continue
        proximity = float(np.exp(-distance_to_contour[ys, xs] / config.contour_tolerance_px).mean())
        density = float(gray[ys, xs].mean() / 255.0)
        drawing = proximity
        combined = (
            config.road_drawing_weight * drawing
            + config.road_density_weight * density
        ) / (config.road_drawing_weight + config.road_density_weight)
        key = _edge_key(edge_id)
        if previous_edge_ids and key in previous_edge_ids:
            combined = min(1.0, combined + config.temporal_coherence * 0.1)
        candidates.append({
            "id": key,
            "score": float(combined),
            "drawing": drawing,
            "density": density,
            "mask": edge_canvas,
        })

    candidates.sort(key=lambda item: (-item["score"], item["id"]))
    selected: list[dict[str, Any]] = []
    output = np.zeros_like(mask)
    for candidate in candidates:
        if len(selected) >= config.max_edges or candidate["score"] < config.min_score:
            break
        # Avoid spending the edge budget on roads that add almost no new pixels.
        edge_mask = candidate["mask"]
        new_pixels = cv2.countNonZero(cv2.bitwise_and(edge_mask, cv2.bitwise_not(output)))
        total_pixels = max(1, cv2.countNonZero(edge_mask))
        if new_pixels / total_pixels < 0.08:
            continue
        output = cv2.bitwise_or(output, edge_mask)
        selected.append(candidate)

    selected_ids = [item["id"] for item in selected]
    score_rows = [
        {
            "edge_id": item["id"],
            "score": item["score"],
            "drawing_score": item["drawing"],
            "density_score": item["density"],
        }
        for item in selected
    ]
    metadata = {
        "algorithm": "hybrid-greedy-v1",
        "input_width": width,
        "input_height": height,
        "candidate_edges": len(candidates),
        "selected_edges": len(selected),
        "config": asdict(config),
    }
    return MatchResult(output, selected_ids, score_rows, metadata)


def save_match_result(result: MatchResult, output_path: Path) -> dict[str, Any]:
    """Save the matched road image and its reproducibility metadata."""
    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), result.image):
        raise MatchingError(f"Could not write matching result: {output_path}")
    metadata = {
        **result.metadata,
        "selected_edge_ids": result.selected_edge_ids,
        "scores": result.scores,
        "output_image": output_path.name,
    }
    try:
        output_path.with_suffix(".json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )
    except OSError as exc:
        raise MatchingError(f"Could not save matching metadata: {exc}") from exc
    return metadata
