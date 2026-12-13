# Temporal sequence matching

The sequence runner matches the preprocessed video masks in filename order and keeps the selected road-edge IDs from one frame as a continuity preference for the next.

## Pipeline

1. Load all `*_mask.png` files from `frames/processed`.
2. Project the OSM graph and rasterize its edge geometries once for the frame dimensions. Prepared roads are stored as sparse pixel-index arrays rather than one full-size bitmap per edge, limiting memory growth.
3. For each frame, load its matching grayscale image (falling back to the mask if absent).
4. Compare 32-bin grayscale histograms against the previous frame.
5. If the normalized scene difference reaches `scene_cut_threshold`, clear the previous edge selection when scene-cut resets are enabled.
6. When enabled, calculate backward Farneback optical flow and warp the preceding selected-road raster into the current frame; use this as an additional continuity score alongside the previous edge-ID bonus.
7. Run the Hybrid matcher with contour proximity, foreground density, multi-scale contour distance, skeleton alignment and the optional warped temporal prior.
8. Check the per-frame cache key (source mask/grayscale hashes, prepared graph raster fingerprint, matching settings, previous selected edge IDs, previous output fingerprint and scene-cut state). Reuse a valid result or recompute it.
9. Save each frame result and atomically write `matching/sequence/sequence.json`.

## Configuration

- `road_drawing_weight` and `road_density_weight`: Hybrid score weights.
- `temporal_coherence`: score bonus for edges selected in the preceding frame.
- `optical_flow_weight`: optional score weight for overlap with the previous selected-road image warped by dense optical flow.
- `multi_scale_weight` and `skeleton_weight`: additional shape-alignment terms.
- `scene_cut_threshold`: histogram-difference threshold in the range 0–1.
- `reset_on_scene_cut`: prevents selections carrying across unrelated shots.
- `start_index` and `max_frames`: allow partial sequence runs.

The desktop app exposes **Match frame sequence**. It runs on a Qt worker thread and reports frame progress.

## Current limitations

- Optical flow is a local prior, not a global optimizer; fast motion, occlusion, camera cuts and large camera movement can still produce incorrect flow fields. Scene-cut reset suppresses the prior when enabled.
- Histogram scene-cut detection is deliberately lightweight and can be tuned for footage with rapid lighting changes.
- All frames in a sequence must have the same dimensions.
- Sparse road pixel-index arrays are cached in memory for one sequence run; very large graphs or high-resolution videos can still consume substantial memory.
- Per-frame results are resumable when their source, graph raster, matching settings, and previous-frame state are unchanged.
- Matching is still greedy and does not guarantee a globally optimal road subset.
