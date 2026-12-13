# Hybrid road-to-mask matching

The first deterministic matching baseline lives in `matching.edge_matcher`.

For each projected OSM edge, the matcher draws a temporary edge mask in the target image coordinate system and computes:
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
- Each candidate edge is rasterized independently; large networks may be slow and should be spatially filtered/cached.
- The density term currently samples target grayscale values; neighborhood density fields and explicit tonal quantization remain future improvements.
- Temporal support currently accepts previous edge IDs but the GUI does not yet run a sequence or preserve temporal state.
- The matcher expects the target mask and graph raster extent to correspond; automatic map crop/registration is not yet implemented.
