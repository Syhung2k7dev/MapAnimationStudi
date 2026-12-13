"""OpenStreetMap road-network acquisition using optional OSMnx."""
from __future__ import annotations

import inspect
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class MapDataError(Exception):
    """Raised for invalid map requests or OSM acquisition/storage failures."""


@dataclass(frozen=True)
class GeographicBounds:
    """WGS84 bounds in degrees."""
    north: float
    south: float
    east: float
    west: float

    def validate(self) -> None:
        if not (-90 <= self.south < self.north <= 90):
            raise ValueError("Latitude bounds must satisfy -90 <= south < north <= 90")
        if not (-180 <= self.west < self.east <= 180):
            raise ValueError("Longitude bounds must satisfy -180 <= west < east <= 180")


@dataclass(frozen=True)
class OSMDownloadConfig:
    network_type: str = "drive"
    simplify: bool = True
    retain_all: bool = False
    truncate_by_edge: bool = False
    timeout_seconds: int = 60

    def validate(self) -> None:
        allowed = {"all", "all_public", "bike", "drive", "drive_service", "walk"}
        if self.network_type not in allowed:
            raise ValueError(f"network_type must be one of: {', '.join(sorted(allowed))}")
        if self.timeout_seconds < 1:
            raise ValueError("timeout_seconds must be positive")


def _load_osmnx() -> Any:
    try:
        import osmnx as ox
    except ImportError as exc:
        raise MapDataError(
            'OSMnx is optional. Install geospatial dependencies with: pip install -e ".[geo]"'
        ) from exc
    return ox


def download_road_graph(
    bounds: GeographicBounds,
    config: OSMDownloadConfig | None = None,
) -> Any:
    """Download and return an OSMnx MultiDiGraph for the selected WGS84 bounds."""
    config = config or OSMDownloadConfig()
    bounds.validate()
    config.validate()
    ox = _load_osmnx()
    # OSMnx exposes its request timeout through a package-level setting.
    ox.settings.requests_timeout = config.timeout_seconds
    endpoints = [
        getattr(ox.settings, "overpass_url", None),
        "https://overpass-api.de/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter",
        "https://z.overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
    ]
    # keep order but dedupe
    seen = set()
    endpoints = [e for e in endpoints if e and not (e in seen or seen.add(e))]
    last_exc: Exception | None = None
    for endpoint in endpoints:
        ox.settings.overpass_url = endpoint
        logger.info(
            "Downloading OSM graph: north=%s south=%s east=%s west=%s network=%s timeout=%ss endpoint=%s",
            bounds.north, bounds.south, bounds.east, bounds.west,
            config.network_type, config.timeout_seconds, endpoint,
        )
        try:
            # OSMnx 2.x accepts one bbox tuple; 1.x used four positional bounds.
            parameters = inspect.signature(ox.graph_from_bbox).parameters
            if "bbox" in parameters:
                graph = ox.graph_from_bbox(
                    (bounds.west, bounds.south, bounds.east, bounds.north),
                    network_type=config.network_type,
                    simplify=config.simplify,
                    retain_all=config.retain_all,
                    truncate_by_edge=config.truncate_by_edge,
                )
            else:
                graph = ox.graph_from_bbox(
                    bounds.north, bounds.south, bounds.east, bounds.west,
                    network_type=config.network_type,
                    simplify=config.simplify,
                    retain_all=config.retain_all,
                    truncate_by_edge=config.truncate_by_edge,
                )
            if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
                raise MapDataError("The selected area did not contain a usable road network")
            logger.info("OSM graph downloaded: nodes=%s edges=%s endpoint=%s", graph.number_of_nodes(), graph.number_of_edges(), endpoint)
            return graph
        except MapDataError:
            raise
        except Exception as exc:
            last_exc = exc
            logger.warning("OSM download attempt failed via %s: %s", endpoint, exc)
            continue
    logger.exception("OpenStreetMap download failed on all endpoints")
    raise MapDataError(f"OpenStreetMap download failed: {last_exc}") from last_exc


def save_road_graph(
    graph: Any,
    destination: Path,
    bounds: GeographicBounds,
    config: OSMDownloadConfig | None = None,
) -> dict[str, Any]:
    """Persist a graph as GraphML and write provenance metadata beside it."""
    config = config or OSMDownloadConfig()
    destination = destination.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    ox = _load_osmnx()
    try:
        ox.save_graphml(graph, filepath=destination)
    except Exception as exc:
        raise MapDataError(f"Could not save road graph to {destination}: {exc}") from exc

    metadata = {
        "provider": "OpenStreetMap",
        "attribution": "© OpenStreetMap contributors",
        "license": "Open Database License (ODbL)",
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "bounds_wgs84": asdict(bounds),
        "download_config": asdict(config),
        "nodes": int(graph.number_of_nodes()),
        "edges": int(graph.number_of_edges()),
        "graph_file": destination.name,
    }
    metadata_path = destination.with_suffix(".metadata.json")
    try:
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    except OSError as exc:
        raise MapDataError(f"Could not save graph metadata: {exc}") from exc
    return metadata


def load_road_graph(path: Path) -> Any:
    """Load a previously saved GraphML road graph or an .osm XML/PBF export."""
    path = path.expanduser().resolve()
    if not path.is_file():
        raise MapDataError(f"Graph file does not exist: {path}")
    ox = _load_osmnx()
    suffix = path.suffix.lower()
    logger.info("Loading road graph from %s", path)
    try:
        if suffix == ".graphml":
            graph = ox.load_graphml(filepath=path)
        elif suffix in {".osm", ".xml"}:
            # graph_from_xml reads OSM XML exports (e.g. from openstreetmap.org export).
            graph = ox.graph_from_xml(path, simplify=True, retain_all=False)
        elif suffix == ".pbf":
            graph_from_pbf = getattr(ox, "graph_from_pbf", None) or getattr(ox.graph, "graph_from_pbf", None)
            if graph_from_pbf is None:
                raise MapDataError(
                    "This OSMnx version does not support .pbf loading. Install pyosmium or convert to .graphml/.osm."
                )
            graph = graph_from_pbf(path, simplify=True, retain_all=False)
        else:
            # Try GraphML first for unknown extensions.
            graph = ox.load_graphml(filepath=path)
    except MapDataError:
        raise
    except Exception as exc:
        logger.exception("Could not load road graph")
        raise MapDataError(f"Could not load road graph: {exc}") from exc
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise MapDataError("Saved graph contains no usable road edges")
    logger.info("Loaded road graph: nodes=%s edges=%s", graph.number_of_nodes(), graph.number_of_edges())
    return graph
