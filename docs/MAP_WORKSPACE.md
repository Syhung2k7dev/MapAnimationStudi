# Map workspace and preview canvas

The OSM rasterizer projects the road graph to a metric CRS and fits the complete graph extent into a monochrome raster while preserving aspect ratio. Its JSON sidecar records projected CRS, bounds, scale, edge identifiers, dimensions, and rendering settings.

## Desktop workspace

The desktop app can download or load a GraphML road graph, build a raster preview, and display the map or matched animation frames in a shared graphics canvas.

The canvas supports:
- Mouse-wheel zoom anchored around the pointer, with bounded zoom levels.
- Click-and-drag panning.
- Fit-to-view after loading a new image and through the Fit view control.
- Frame preview through the same canvas.

The Project settings dialog exposes video sampling dimensions/FPS, thresholding and morphology, matching weights and edge budget, temporal settings, output FPS, background color, and export dimensions/quality.

## Remaining map work

- Select a geographic viewport independently from the downloaded graph bounds.
- Persist a stable viewport transform and use it for both graph rendering and target-frame registration.
- Add road-class styling and road hierarchy weights.
- Add spatial indexing and graph simplification for large regions.
- Add optional map tile/background layers through a provider adapter that respects provider policies.

The current canvas is an interactive image viewer, not a GIS editor. It does not yet georeference arbitrary video frames or provide a rectangle crop/rotation tool.