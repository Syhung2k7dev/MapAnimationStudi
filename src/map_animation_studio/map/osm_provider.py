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
    """Lightweight fallback parser for OSM XML exports (roads only, one-pass)."""
    import xml.etree.ElementTree as ET
    import math
    import networkx as nx
    from shapely.geometry import LineString

    # One pass: keep node coords and highway ways. This uses more memory than two-pass
    # but is much faster for typical city exports.
    nodes: dict[str, tuple[float, float]] = {}
    highway_ways: list[tuple[str, list[str], dict[str, Any]]] = []
    way_count = 0
    for _, elem in ET.iterparse(str(path), events=("end",)):
        tag = elem.tag
        if tag == "node":
            nid = elem.attrib.get("id")
            if nid is not None and "lat" in elem.attrib and "lon" in elem.attrib:
                nodes[nid] = (float(elem.attrib["lon"]), float(elem.attrib["lat"]))
            elem.clear()
        elif tag == "way":
            tags = {t.attrib.get("k"): t.attrib.get("v") for t in elem.findall("tag")}
            highway = tags.get("highway")
            if highway:
                nds = [nd.attrib["ref"] for nd in elem.findall("nd") if "ref" in nd.attrib]
                if len(nds) >= 2:
                    highway_ways.append((
                        elem.attrib.get("id", ""),
                        nds,
                        {"highway": highway, "osmid": elem.attrib.get("id", ""), "name": tags.get("name", "")},
                    ))
            way_count += 1
            if way_count % 50000 == 0:
                logger.info("OSM parse progress: %s ways scanned, %s highway ways, %s nodes", way_count, len(highway_ways), len(nodes))
            elem.clear()
        elif tag == "relation":
            elem.clear()

    logger.info("OSM parse complete: %s ways scanned, %s highway ways, %s nodes", way_count, len(highway_ways), len(nodes))
    G = nx.MultiDiGraph(crs="epsg:4326")
    used_nodes: set[str] = set()
    for _, nds, _ in highway_ways:
        for n in nds:
            if n in nodes:
                used_nodes.add(n)
    for nid in used_nodes:
        lon, lat = nodes[nid]
        G.add_node(nid, x=lon, y=lat)
    for way_id, nds, attrs in highway_ways:
        coords = [(nodes[n][0], nodes[n][1]) for n in nds if n in nodes]
        ref_ids = [n for n in nds if n in nodes]
        if len(coords) < 2:
            continue
        oneway = str(attrs.get("oneway", "")).lower() in {"yes", "1", "true"}
        for i in range(len(coords) - 1):
            u = ref_ids[i]
            v = ref_ids[i + 1]
            lon1, lat1 = coords[i]
            lon2, lat2 = coords[i + 1]
            dx = (lon2 - lon1) * 111320 * math.cos(math.radians((lat1 + lat2) / 2))
            dy = (lat2 - lat1) * 110540
            length = math.hypot(dx, dy)
            geom = LineString([(lon1, lat1), (lon2, lat2)])
            edge_attrs = dict(attrs)
            edge_attrs.update({"length": length, "geometry": geom, "osmid": attrs.get("osmid", way_id)})
            G.add_edge(u, v, key=0, **edge_attrs)
            if not oneway:
                rev_attrs = dict(edge_attrs)
                rev_attrs["geometry"] = LineString([(lon2, lat2), (lon1, lat1)])
                G.add_edge(v, u, key=0, **rev_attrs)
    return G


def _graph_from_geojson(path: Path) -> Any:
    """Load a lightweight road graph from GeoJSON LineString/MultiLineString features."""
    import json
    import math
    import networkx as nx
    from shapely.geometry import shape, LineString, MultiLineString

    data = json.loads(path.read_text(encoding="utf-8"))
    features = data.get("features", []) if isinstance(data, dict) else []
    G = nx.MultiDiGraph(crs="epsg:4326")
    node_seq = 0

    def add_line(coords, attrs):
        nonlocal node_seq
        if len(coords) < 2:
            return
        prev = None
        prev_xy = None
        for x, y in coords:
            node_id = f"g{node_seq}"
            node_seq += 1
            G.add_node(node_id, x=float(x), y=float(y))
            if prev is not None:
                lon1, lat1 = prev_xy
                lon2, lat2 = float(x), float(y)
                dx = (lon2 - lon1) * 111320 * math.cos(math.radians((lat1 + lat2) / 2))
                dy = (lat2 - lat1) * 110540
                length = math.hypot(dx, dy)
                geom = LineString([(lon1, lat1), (lon2, lat2)])
                edge_attrs = dict(attrs)
                edge_attrs.update({"length": length, "geometry": geom})
                G.add_edge(prev, node_id, key=0, **edge_attrs)
                G.add_edge(node_id, prev, key=0, **{**edge_attrs, "geometry": LineString([(lon2, lat2), (lon1, lat1)])})
            prev = node_id
            prev_xy = (float(x), float(y))

    for feature in features:
        if not isinstance(feature, dict):
            continue
        geom_raw = feature.get("geometry")
        if not geom_raw:
            continue
        props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
        attrs = {
            "highway": props.get("highway", props.get("road_class", "road")),
            "name": props.get("name", ""),
            "osmid": props.get("osm_id", props.get("id", "")),
        }
        try:
            geom = shape(geom_raw)
        except Exception:
            continue
        if isinstance(geom, LineString):
            add_line(list(geom.coords), attrs)
        elif isinstance(geom, MultiLineString):
            for line in geom.geoms:
                add_line(list(line.coords), attrs)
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
        elif suffix in {".geojson", ".json"}:
            graph = _graph_from_geojson(path)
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
