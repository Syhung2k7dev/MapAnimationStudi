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


def _graph_from_osm_xml_simple(path: Path) -> Any:
    """Lightweight fallback parser for OSM XML exports (roads only)."""
    import xml.etree.ElementTree as ET
    import math
    import networkx as nx
    from shapely.geometry import LineString

    highway_ways: list[tuple[str, list[str], dict[str, Any]]] = []
    nodes: dict[str, tuple[float, float]] = {}
    needed_nodes: set[str] = set()
    # First pass: collect highway ways and needed node ids.
    context = ET.iterparse(str(path), events=("end",))
    for _, elem in context:
        if elem.tag == "way":
            tags = {t.attrib.get("k"): t.attrib.get("v") for t in elem.findall("tag")}
            highway = tags.get("highway")
            if highway:
                nds = [nd.attrib["ref"] for nd in elem.findall("nd") if "ref" in nd.attrib]
                if len(nds) >= 2:
                    highway_ways.append((elem.attrib.get("id", ""), nds, {"highway": highway, "osmid": elem.attrib.get("id", ""), "name": tags.get("name", "")}))
                    needed_nodes.update(nds)
            elem.clear()
        elif elem.tag == "relation":
            elem.clear()
    del context
    # Second pass: collect needed node coords.
    context = ET.iterparse(str(path), events=("end",))
    for _, elem in context:
        if elem.tag == "node":
            nid = elem.attrib.get("id")
            if nid in needed_nodes and "lat" in elem.attrib and "lon" in elem.attrib:
                nodes[nid] = (float(elem.attrib["lon"]), float(elem.attrib["lat"]))
            elem.clear()
        elif elem.tag in {"way", "relation"}:
            elem.clear()
    del context

    G = nx.MultiDiGraph(crs="epsg:4326")
    for nid, (lon, lat) in nodes.items():
        G.add_node(nid, x=lon, y=lat)
    for way_id, nds, attrs in highway_ways:
        coords = [(nodes[n][0], nodes[n][1]) for n in nds if n in nodes]
        if len(coords) < 2:
            continue
        # add edges between consecutive nodes
        for i in range(len(coords) - 1):
            u = nds[i]
            v = nds[i + 1]
            if u not in nodes or v not in nodes:
                continue
            lon1, lat1 = coords[i]
            lon2, lat2 = coords[i + 1]
            # rough length in meters
            dx = (lon2 - lon1) * 111320 * math.cos(math.radians((lat1 + lat2) / 2))
            dy = (lat2 - lat1) * 110540
            length = math.hypot(dx, dy)
            geom = LineString([(lon1, lat1), (lon2, lat2)])
            edge_attrs = dict(attrs)
            edge_attrs.update({"length": length, "geometry": geom})
            G.add_edge(u, v, key=0, **edge_attrs)
            if not edge_attrs.get("oneway"):
                G.add_edge(v, u, key=0, **{**edge_attrs, "geometry": LineString([(lon2, lat2), (lon1, lat1)])})
    return G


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
            # Prefer lightweight parser for .osm exports (faster, less memory) then fallback.
            try:
                graph = _graph_from_osm_xml_simple(path)
                if graph.number_of_edges() == 0:
                    raise MapDataError("Simple OSM parser found no road edges")
            except Exception as simple_exc:
                logger.warning("Simple OSM parser failed, trying osmnx.graph_from_xml: %s", simple_exc)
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
