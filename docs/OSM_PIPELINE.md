# OpenStreetMap road graph

The optional `map.osm_provider` module downloads a drivable/walkable/etc. road graph for a user-specified WGS84 bounding box using OSMnx.

```python
from pathlib import Path
from map_animation_studio.map.osm_provider import (
    GeographicBounds, OSMDownloadConfig, download_road_graph, save_road_graph,
)

bounds = GeographicBounds(north=37.79, south=37.77, east=-122.40, west=-122.43)
config = OSMDownloadConfig(network_type="drive", timeout_seconds=180)
graph = download_road_graph(bounds, config)
metadata = save_road_graph(graph, Path("project/map/roads.graphml"), bounds, config)
```

The provider validates bounds, supports OSMnx 1.x and 2.x bounding-box signatures, rejects empty graphs, saves GraphML, and writes a provenance sidecar containing bounds, download settings, timestamps, graph counts, and OSM attribution.

Install the optional dependencies with `pip install -e ".[geo]"`. Network access is required for downloading. Select reasonably sized areas and respect the OpenStreetMap/Overpass service policies; do not repeatedly request the same region. Cached project GraphML should be reused where possible.

OpenStreetMap data is © OpenStreetMap contributors and is available under the Open Database License (ODbL). Keep attribution with derived exports and review ODbL obligations before distributing derived databases.

This is the acquisition/storage foundation only. It does not yet provide an interactive map canvas, graph styling, geospatial matching, or tile rendering.


## Desktop download workflow

The main window's **Download road graph** action requests a WGS84 bounding box in this order:

`north,south,east,west`

It then lets the user choose a network type (drive, walk, bike, all, or drive service), downloads the graph using OSMnx on a background worker, and saves:
- `map/roads.graphml`
- `map/roads.metadata.json`
- The relative GraphML path and bounds in `project.json`

The coordinate field is intentionally blank: the application does not assume the user's location. Keep download areas reasonably sized, reuse project graph files, and follow OpenStreetMap/Overpass usage policies. The download worker currently reports completion but does not provide granular network progress or cancellation.
