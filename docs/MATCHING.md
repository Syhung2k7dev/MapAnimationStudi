# Hybrid road-to-mask matching

The deterministic Hybrid matcher lives in matching.edge_matcher. Projected OSM edges are rasterized once into sparse pixel-index arrays; sequence runs reuse this representation across frames.

For each projected edge, the matcher computes:
- **Road drawing score:** mean exponential proximity to the target mask contour, controlled by contour_tolerance_px.
- **Foreground density score:** fraction of edge pixels overlapping the target foreground mask. This is less sensitive to source exposure than raw grayscale brightness.
- **Temporal bonus:** a configurable small score bonus for edge IDs selected in the previous frame.

Candidates are sorted deterministically by score and stable edge identifier. A greedy pass selects up to max_edges, skips candidates below min_score, and avoids edges that add almost no new pixels to the current result.

The desktop settings dialog controls drawing/density weights, contour tolerance, maximum edge count, minimum score, and temporal coherence. Match target mask and Match frame sequence use these settings.

## Current limitations

- This is a deterministic greedy heuristic, not a globally optimal graph selection.
- The graph is currently fitted to its full extent; viewport-aware crop and video/map registration are not implemented.
- Candidate evaluation still scans all prepared edges; spatial indexing and road-class prioritization are future improvements.
- Temporal consistency currently uses prior-frame edge IDs and histogram scene-cut resets; optical-flow assistance and global temporal optimization remain future work.
- Results need visual calibration against representative source footage before parameter defaults can be considered final.