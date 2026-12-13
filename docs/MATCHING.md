# Hybrid road-to-mask matching

The deterministic Hybrid matcher lives in matching.edge_matcher. Projected OSM edges are rasterized once into sparse pixel-index arrays; sequence runs reuse this representation across frames.

For each projected edge, the matcher computes:
- **Road drawing score:** mean exponential proximity to the target mask contour, controlled by contour_tolerance_px.
- **Foreground density score:** fraction of edge pixels overlapping the target foreground mask.
- **Multi-scale shape score:** contour distance evaluated at the original, half and quarter resolutions.
- **Skeleton score:** overlap with a bounded-resolution morphological skeleton of the target mask.
- **Optical-flow prior:** when a preceding frame exists, overlap with the previous selected-road raster warped into the current frame using backward Farneback flow.
- **Temporal bonus:** a configurable score bonus for edge IDs selected in the previous frame.

Road-edge pixel bounds are compared with the padded foreground bounding box before detailed scoring to cull distant candidates. Remaining candidates are sorted deterministically by score and stable edge identifier. A greedy pass selects up to max_edges, skips candidates below min_score, and avoids edges that add almost no new pixels to the current result.

The desktop settings dialog controls all score weights, viewport crop/rotation, contour tolerance, maximum edge count, minimum score and temporal continuity. Match target mask and Match frame sequence use these settings.

## Current limitations

- This is a deterministic greedy heuristic, not a globally optimal graph selection.
- The graph is fitted to its full extent before a shared normalized crop/rotation transform; geographic control-point registration remains unimplemented.
- Foreground-bounds culling reduces detailed scoring work, but a full spatial index and road-class prioritization remain future improvements.
- Optical flow is a local continuity prior and can be unreliable under occlusion, fast motion or large camera movement; global temporal optimization remains future work.
- Results need visual calibration against representative source footage before parameter defaults can be considered final.