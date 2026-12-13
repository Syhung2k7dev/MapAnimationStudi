# Hybrid road-to-mask matching

The deterministic Hybrid matching engine lives in `matching.edge_matcher`. Road geometries are projected and rasterized once into sparse pixel-index arrays; a sequence run reuses this prepared representation across frames.

For each projected OSM edge, the matcher stores its rasterized pixel positions in the target image coordinate system and computes:
- **Road drawing score:** mean exponential proximity to the target mask contour, controlled by `contour_tolerance_px`.
- **Road density score:** mean target grayscale intensity along the edge. If no grayscale image is supplied, the binary target mask is used.
- **Temporal bonus:** an optional small score bonus for edge IDs selected in the previous frame.

Candidates are sorted deterministically by score and stable edge identifier. A greedy pass selects up to `max_edges`, skips candidates below `min_score`, and avoids selecting edges that add almost no new pixels to the current result.

```python
from pathlib import Path
import cv2
from map_animation_studio.map.osm_provider import load_road_graph
from map_animation_studio.matching.edge_matcher import (
    MatchingConfig, match_road_graph_to_mask, save_match_result,
)

graph = load_road_graph(Path("project/map/roads.graphml"))
mask = cv2.imread("project/frames/frame_000000_mask.png", cv2.IMREAD_GRAYSCALE)
result = match_road_graph_to_mask(
    graph,
    mask,
    config=MatchingConfig(road_drawing_weight=0.65, road_density_weight=0.35),
)
save_match_result(result, Path("project/matching/frame_000000_matched.png"))
```

The desktop app exposes this baseline through **Match target mask** after a road graph has been loaded. Choose a preprocessed mask image; the result and JSON metadata are saved in the project's `matching` folder.

## Limitations and next algorithm work

- This is an initial heuristic, not a globally optimal graph selection.
- The current full-extent projection still needs viewport filtering for very large networks; sparse pixel arrays reduce memory compared with storing one full image per edge.
- The density term currently samples target grayscale values; neighborhood density fields and explicit tonal quantization remain future improvements.
- Sequence matching now reuses prepared edges, applies previous-frame edge-ID continuity, detects histogram scene cuts, and resets continuity when configured. Optical-flow tracking and global temporal optimization remain future work.
- The matcher expects the target mask and graph raster extent to correspond; automatic map crop/registration is not yet implemented.
