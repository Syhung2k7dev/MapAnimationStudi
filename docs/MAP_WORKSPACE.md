# Map rasterization and workspace preview

The `map.rasterizer` module turns a loaded OSMnx road graph into a single-channel raster image suitable for downstream frame matching.

The graph is projected to a metric CRS before drawing. The renderer computes projected bounds, fits the complete network into a configurable canvas while preserving aspect ratio, and draws edge geometries with optional antialiasing. A JSON sidecar records the projected CRS, bounds, scale, edge identifiers, dimensions, and raster settings.

```python
from pathlib import Path
from map_animation_studio.map.osm_provider import load_road_graph
from map_animation_studio.map.rasterizer import RasterConfig, rasterize_road_graph

graph = load_road_graph(Path("project/map/roads.graphml"))
metadata = rasterize_road_graph(
    graph,
    Path("project/map/roads_preview.png"),
    RasterConfig(width=1280, height=720, line_thickness=1),
)
```

## Desktop integration

The main window can now load an existing GraphML file into the project and build/display its raster preview. When the graph is inside the project folder, its relative path is stored in `project.json`; external graph paths are stored as absolute paths.

## Current limitations

- This is a static monochrome road raster, not yet a fully interactive map canvas.
- The UI currently loads an existing GraphML file; the network download dialog and background worker are not yet integrated.
- The raster is a geometric fit of the full graph extent. User-controlled crop, rotation, viewport selection, road classes, and styling are future workspace controls.
- No road-to-video matching is performed yet.
