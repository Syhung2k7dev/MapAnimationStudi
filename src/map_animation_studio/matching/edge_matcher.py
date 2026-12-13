"""Deterministic hybrid road-to-image edge selection baseline."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np

from map_animation_studio.map.viewport import apply_viewport, validate_viewport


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
    viewport_crop: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    rotation_degrees: float = 0.0
    multi_scale_weight: float = 0.15
    skeleton_weight: float = 0.10
    optical_flow_weight: float = 0.10
    registration: dict[str, Any] | None = None
    connectivity_weight: float = 0.08
    highway_priority_weight: float = 0.05
    preferred_highways: tuple[str, ...] = ()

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
        validate_viewport(self.viewport_crop, self.rotation_degrees)
        if self.multi_scale_weight < 0 or self.skeleton_weight < 0 or self.optical_flow_weight < 0:
            raise ValueError("Shape and optical-flow weights cannot be negative")


@dataclass
class PreparedRoadEdge:
    edge_id: str
    pixel_indices: np.ndarray
    image_shape: tuple[int, int]
    bounds: tuple[int, int, int, int]
    u: str = ""
    v: str = ""
    highway: str = ""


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


def prepare_road_edges(
    graph: Any,
    image_shape: tuple[int, int],
    line_thickness: int = 1,
    viewport_crop: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
    rotation_degrees: float = 0.0,
    registration: dict[str, Any] | None = None,
) -> list[PreparedRoadEdge]:
    """Project and rasterize each road edge once for repeated frame matching."""
    height, width = image_shape
    if height < 1 or width < 1 or line_thickness < 1:
        raise MatchingError("Invalid target dimensions or line thickness")
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise MatchingError("Cannot prepare an empty road graph")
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
    prepared: list[PreparedRoadEdge] = []

    for edge_id, row in edges.iterrows():
        edge_canvas = np.zeros((height, width), dtype=np.uint8)
        for line in _iter_lines(row.geometry):
            coords = np.asarray(line.coords, dtype=np.float64)
            if len(coords) < 2:
                continue
            px = offset_x + (coords[:, 0] - min_x) * scale
            py = height - (offset_y + (coords[:, 1] - min_y) * scale)
            points = np.rint(np.column_stack((px, py))).astype(np.int32)
            cv2.polylines(
                edge_canvas, [points.reshape((-1, 1, 2))], False,
                255, line_thickness, cv2.LINE_8,
            )
        edge_canvas = apply_viewport(
            edge_canvas, viewport_crop, rotation_degrees, registration=registration
        )
        ys, xs = np.nonzero(edge_canvas)
        if len(xs):
            pixel_indices = (ys.astype(np.int64) * width + xs).astype(np.int32)
            bounds = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
            u = str(edge_id[0]) if isinstance(edge_id, tuple) and len(edge_id) > 0 else ""
            v = str(edge_id[1]) if isinstance(edge_id, tuple) and len(edge_id) > 1 else ""
            highway = row.get("highway", "") if hasattr(row, "get") else ""
            if isinstance(highway, list):
                highway = str(highway[0]) if highway else ""
            prepared.append(PreparedRoadEdge(
                _edge_key(edge_id), pixel_indices, (height, width), bounds,
                u=u, v=v, highway=str(highway or ""),
            ))
    if not prepared:
        raise MatchingError("Road graph has no rasterizable edges")
    return prepared


def match_road_graph_to_mask(
    graph: Any,
    target_mask: np.ndarray,
    target_gray: np.ndarray | None = None,
    config: MatchingConfig | None = None,
    previous_edge_ids: set[str] | None = None,
    previous_motion_mask: np.ndarray | None = None,
    prepared_edges: list[PreparedRoadEdge] | None = None,
) -> MatchResult:
    """Select road edges that best reproduce a target foreground mask."""
    config = config or MatchingConfig()
    config.validate()
    if target_mask is None or target_mask.ndim != 2 or target_mask.size == 0:
        raise MatchingError("target_mask must be a non-empty single-channel image")
    height, width = target_mask.shape
    if target_gray is not None and (
        target_gray.ndim != 2 or target_gray.shape != target_mask.shape
    ):
        raise MatchingError("target_gray must have the same dimensions as target_mask")
    if prepared_edges is None:
        prepared_edges = prepare_road_edges(
            graph, (height, width), config.line_thickness,
            config.viewport_crop, config.rotation_degrees,
            registration=config.registration,
        )
    elif any(edge.image_shape != (height, width) for edge in prepared_edges):
        raise MatchingError("Prepared road edges do not match target image dimensions")

    if previous_motion_mask is not None and previous_motion_mask.shape != target_mask.shape:
        raise MatchingError("previous_motion_mask must match target_mask dimensions")
    mask = np.where(target_mask > 0, 255, 0).astype(np.uint8)
    contour_map = np.zeros_like(mask)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        cv2.drawContours(contour_map, contours, -1, 255, 1)
    distance_to_contour = cv2.distanceTransform(
        cv2.bitwise_not(contour_map), cv2.DIST_L2, 3
    )
    # Multi-scale contour distances preserve both broad silhouette and local detail.
    multi_scale_maps = []
    for factor in (0.5, 0.25):
        scaled_size = (max(8, round(width * factor)), max(8, round(height * factor)))
        scaled_contour = cv2.resize(contour_map, scaled_size, interpolation=cv2.INTER_AREA)
        scaled_contour = np.where(scaled_contour > 0, 255, 0).astype(np.uint8)
        scaled_distance = cv2.distanceTransform(
            cv2.bitwise_not(scaled_contour), cv2.DIST_L2, 3
        )
        multi_scale_maps.append(cv2.resize(
            scaled_distance, (width, height), interpolation=cv2.INTER_LINEAR
        ))
    multi_scale_distance = (distance_to_contour + multi_scale_maps[0] + multi_scale_maps[1]) / 3.0
    # Morphological skeletonization provides a centerline alignment signal.
    skeleton_scale = min(1.0, 512.0 / max(width, height))
    skeleton_width = max(1, round(width * skeleton_scale))
    skeleton_height = max(1, round(height * skeleton_scale))
    skeleton_source = cv2.resize(
        mask, (skeleton_width, skeleton_height), interpolation=cv2.INTER_AREA
    )
    skeleton_source = np.where(skeleton_source > 0, 255, 0).astype(np.uint8)
    skeleton = np.zeros_like(skeleton_source)
    skeleton_kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    while cv2.countNonZero(skeleton_source):
        eroded = cv2.erode(skeleton_source, skeleton_kernel)
        opened = cv2.dilate(eroded, skeleton_kernel)
        residue = cv2.subtract(skeleton_source, opened)
        skeleton = cv2.bitwise_or(skeleton, residue)
        skeleton_source = eroded
    skeleton = cv2.resize(skeleton, (width, height), interpolation=cv2.INTER_NEAREST)
    skeleton_flat = skeleton.reshape(-1)
    distance_flat = distance_to_contour.reshape(-1)
    multi_scale_flat = multi_scale_distance.reshape(-1)
    gray = (
        mask
        if target_gray is None
        else np.clip(target_gray, 0, 255).astype(np.uint8)
    ).reshape(-1)

    foreground_y, foreground_x = np.nonzero(mask)
    if not len(foreground_x):
        blank = np.zeros((height, width), dtype=np.uint8)
        return MatchResult(blank, [], [], {
            "algorithm": "hybrid-greedy-v5-flow-multiscale-skeleton",
            "input_width": width, "input_height": height,
            "candidate_edges": 0, "selected_edges": 0,
            "config": asdict(config), "spatially_culled_edges": len(prepared_edges),
        })
    padding = max(2, int(np.ceil(config.contour_tolerance_px * 6)))
    target_bounds = (
        max(0, int(foreground_x.min()) - padding),
        max(0, int(foreground_y.min()) - padding),
        min(width - 1, int(foreground_x.max()) + padding),
        min(height - 1, int(foreground_y.max()) + padding),
    )
    candidates: list[dict[str, Any]] = []
    culled_edges = 0
    weight_sum = (config.road_drawing_weight + config.road_density_weight
                  + config.multi_scale_weight + config.skeleton_weight
                  + config.optical_flow_weight
                  + config.highway_priority_weight)
    motion_flat = (
        np.where(previous_motion_mask > 0, 255, 0).astype(np.uint8).reshape(-1)
        if previous_motion_mask is not None else None
    )
    preferred = {str(v).strip().lower() for v in config.preferred_highways if str(v).strip()}
    major_highways = {
        "motorway", "trunk", "primary", "secondary", "tertiary",
        "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link",
        "residential", "living_street", "unclassified",
    }
    for edge in prepared_edges:
        left, top, right, bottom = edge.bounds
        if (
            right < target_bounds[0] or bottom < target_bounds[1]
            or left > target_bounds[2] or top > target_bounds[3]
        ):
            culled_edges += 1
            continue
        pixels = edge.pixel_indices
        proximity = float(
            np.exp(-distance_flat[pixels] / config.contour_tolerance_px).mean()
        )
        multi_scale = float(
            np.exp(-multi_scale_flat[pixels] / (config.contour_tolerance_px * 1.5)).mean()
        )
        skeleton_score = float(skeleton_flat[pixels].mean() / 255.0)
        motion_score = (
            float(motion_flat[pixels].mean() / 255.0) if motion_flat is not None else 0.0
        )
        # Foreground occupancy is a more stable signal than raw brightness:
        # the source grayscale is affected by exposure and scene lighting.
        density = float(mask.reshape(-1)[pixels].mean() / 255.0)
        highway_name = str(edge.highway or "").lower()
        if preferred:
            highway_priority = 1.0 if highway_name in preferred else 0.0
        else:
            highway_priority = 1.0 if highway_name in major_highways else (0.5 if highway_name else 0.3)
        score = (
            config.road_drawing_weight * proximity
            + config.road_density_weight * density
            + config.multi_scale_weight * multi_scale
            + config.skeleton_weight * skeleton_score
            + config.highway_priority_weight * highway_priority
            + (config.optical_flow_weight * motion_score if motion_flat is not None else 0.0)
        ) / max(weight_sum, 1e-9)
        if previous_edge_ids and edge.edge_id in previous_edge_ids:
            score = min(1.0, score + config.temporal_coherence * 0.1)
        candidates.append({
            "id": edge.edge_id,
            "score": float(score),
            "drawing": proximity,
            "density": density,
            "multi_scale": multi_scale,
            "skeleton": skeleton_score,
            "motion": motion_score,
            "highway": highway_name,
            "highway_priority": highway_priority,
            "u": edge.u,
            "v": edge.v,
            "pixels": edge.pixel_indices,
        })

    candidates.sort(key=lambda item: (-item["score"], item["id"]))
    considered_candidates = len(candidates)
    selected: list[dict[str, Any]] = []
    output = np.zeros(height * width, dtype=np.uint8)
    selected_nodes: set[str] = set()
    remaining = list(candidates)
    while remaining and len(selected) < config.max_edges:
        best_index = None
        best_value = None
        # Evaluate a limited window so connectivity can influence near-ties.
        window = remaining[:250]
        for index, candidate in enumerate(window):
            if candidate["score"] < config.min_score:
                continue
            connectivity = 0.0
            if config.connectivity_weight > 0 and selected_nodes:
                if candidate.get("u") in selected_nodes or candidate.get("v") in selected_nodes:
                    connectivity = 1.0
            adjusted = candidate["score"] + (config.connectivity_weight * connectivity)
            if best_value is None or adjusted > best_value:
                best_value = adjusted
                best_index = index
        if best_index is None:
            # No candidate met min_score in the window; stop.
            break
        candidate = remaining.pop(best_index)
        pixels = candidate["pixels"]
        new_pixels = int(np.count_nonzero(output[pixels] == 0))
        total_pixels = max(1, len(pixels))
        if new_pixels / total_pixels < 0.08:
            continue
        output[pixels] = 255
        selected.append(candidate)
        if candidate.get("u"):
            selected_nodes.add(str(candidate["u"]))
        if candidate.get("v"):
            selected_nodes.add(str(candidate["v"]))

    selected_ids = [item["id"] for item in selected]
    score_rows = [
        {
            "edge_id": item["id"],
            "score": item["score"],
            "drawing_score": item["drawing"],
            "density_score": item["density"],
            "multi_scale_score": item["multi_scale"],
            "skeleton_score": item["skeleton"],
            "optical_flow_score": item["motion"],
            "highway": item.get("highway", ""),
            "highway_priority": item.get("highway_priority", 0.0),
        }
        for item in selected
    ]
    metadata = {
        "algorithm": "hybrid-greedy-v6-connectivity-highway",
        "input_width": width,
        "input_height": height,
        "candidate_edges": considered_candidates,
        "spatially_culled_edges": culled_edges,
        "selected_edges": len(selected),
        "config": asdict(config),
    }
    return MatchResult(output.reshape((height, width)), selected_ids, score_rows, metadata)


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
