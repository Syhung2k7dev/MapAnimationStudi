# Map workspace and preview canvas

The OSM rasterizer projects the road graph to a metric CRS and fits the complete graph extent into a monochrome raster while preserving aspect ratio. Its JSON sidecar records projected CRS, bounds, scale, edge identifiers, dimensions, and rendering settings.

## Desktop workspace

The desktop app can download or load a GraphML road graph, build a raster preview, and display the map or matched animation frames in a shared graphics canvas.

The canvas supports:
- Mouse-wheel zoom anchored around the pointer, with bounded zoom levels.
- Click-and-drag panning.
- Fit-to-view after loading a new image and through the Fit view control.
- Rectangle crop selection (`Select crop`) that saves normalized `matching.viewport_crop` to the project.
- Frame preview through the same canvas.

The Project settings dialog exposes video sampling dimensions/FPS, thresholding and morphology, matching weights and edge budget, temporal settings, output FPS, background color, and export dimensions/quality.

A Registration dialog can store control-point pairs (map pixel -> frame pixel, optional lat/lon), compute affine/projective transforms, report reprojection error, and save the transform in the project manifest. When present, the transform is applied in the shared viewport/raster/matching pipeline.

## Remaining map work

- Full click-to-pick control points on map/frame previews with overlay preview.
- WGS84-grounded geographic registration workflow and explicit coordinate transform evaluation.
- Road-class styling and road hierarchy weights.
- Spatial indexing and graph simplification for large regions.
- Optional map tile/background layers through a provider adapter that respects provider policies.

The current canvas is an interactive image viewer with basic crop selection, not a full GIS editor.