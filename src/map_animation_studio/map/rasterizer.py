"""Project OSM road graphs and rasterize their edges for matching."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np

from map_animation_studio.map.viewport import apply_viewport, validate_viewport


class RasterizationError(Exception):
    """Raised when a road graph cannot be converted to a raster canvas."""


@dataclass(frozen=True)
class RasterConfig:
    width: int = 1280
    height: int = 720
    margin: int = 24
    line_thickness: int = 1
    background: int = 0
    road_value: int = 255
    antialias: bool = True
    viewport_crop: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    rotation_degrees: float = 0.0
    registration: dict[str, Any] | None = None

    def validate(self) -> None:
        if self.width < 32 or self.height < 32:
            raise ValueError("Raster dimensions must be at least 32 pixels")
        if self.margin < 0 or self.margin * 2 >= min(self.width, self.height):
            raise ValueError("Margin must leave a non-empty drawing area")
        if self.line_thickness < 1:
            raise ValueError("line_thickness must be positive")
        if not 0 <= self.background <= 255 or not 0 <= self.road_value <= 255:
            raise ValueError("Pixel values must be between 0 and 255")
        validate_viewport(self.viewport_crop, self.rotation_degrees)


def _load_osmnx() -> Any:
    try:
        import osmnx as ox
    except ImportError as exc:
        raise RasterizationError(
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


def rasterize_road_graph(
    graph: Any,
    output_path: Path,
    config: RasterConfig | None = None,
) -> dict[str, Any]:
    """Project a graph to metric coordinates and draw its edge geometries.

    The result is a single-channel image with white roads on a black background.
    A sidecar JSON preserves projection, bounds, and edge identifiers.
    """
    config = config or RasterConfig()
    config.validate()
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise RasterizationError("Cannot rasterize an empty road graph")

    ox = _load_osmnx()
    try:
        projected = ox.project_graph(graph)
        _, edges = ox.graph_to_gdfs(projected, nodes=True, edges=True, fill_edge_geometry=True)
    except Exception as exc:
        raise RasterizationError(f"Could not project or read graph geometries: {exc}") from exc

    geometries = [geometry for geometry in edges.geometry if geometry is not None and not geometry.is_empty]
    if not geometries:
        raise RasterizationError("The graph has no usable edge geometries")
    min_x = min(geom.bounds[0] for geom in geometries)
    min_y = min(geom.bounds[1] for geom in geometries)
    max_x = max(geom.bounds[2] for geom in geometries)
    max_y = max(geom.bounds[3] for geom in geometries)
    span_x, span_y = max_x - min_x, max_y - min_y
    if span_x <= 0 or span_y <= 0:
        raise RasterizationError("Road graph has degenerate spatial bounds")

    draw_width = config.width - 2 * config.margin
    draw_height = config.height - 2 * config.margin
    scale = min(draw_width / span_x, draw_height / span_y)
    offset_x = (config.width - span_x * scale) / 2
    offset_y = (config.height - span_y * scale) / 2
    canvas = np.full((config.height, config.width), config.background, dtype=np.uint8)
    line_type = cv2.LINE_AA if config.antialias else cv2.LINE_8
    edge_ids: list[str] = []

    for edge_id, row in edges.iterrows():
        geometry = row.geometry
        drew_edge = False
        for line in _iter_lines(geometry):
            coords = np.asarray(line.coords, dtype=np.float64)
            if len(coords) < 2:
                continue
            px = offset_x + (coords[:, 0] - min_x) * scale
            py = config.height - (offset_y + (coords[:, 1] - min_y) * scale)
            points = np.rint(np.column_stack((px, py))).astype(np.int32)
            cv2.polylines(
                canvas, [points.reshape((-1, 1, 2))], False,
                config.road_value, config.line_thickness, line_type,
            )
            drew_edge = True
        if drew_edge:
            edge_ids.append("|".join(str(part) for part in edge_id) if isinstance(edge_id, tuple) else str(edge_id))

    canvas = apply_viewport(
        canvas, config.viewport_crop, config.rotation_degrees, registration=config.registration
    )

    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(output_path), canvas):
        raise RasterizationError(f"Could not write raster image: {output_path}")

    metadata = {
        "width": config.width,
        "height": config.height,
        "crs": str(projected.graph.get("crs", "unknown")),
        "bounds_projected": [min_x, min_y, max_x, max_y],
        "pixels_per_map_unit": scale,
        "viewport_crop": list(config.viewport_crop),
        "rotation_degrees": config.rotation_degrees,
        "edge_count": len(edge_ids),
        "edge_ids": edge_ids,
        "raster": output_path.name,
        "config": asdict(config),
    }
    try:
        output_path.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    except OSError as exc:
        raise RasterizationError(f"Could not save raster metadata: {exc}") from exc
    return metadata
