# Algorithm Design

## Input preprocessing

- Decode frames at a configurable output sampling rate.
- Resize while preserving aspect ratio.
- Generate grayscale masks using configurable thresholding.
- Support adaptive thresholding for non-monochrome sources.
- Extract contours and distance transforms as structural signals.
- Optionally calculate optical flow for motion-aware temporal matching.

## Map representation

Represent the selected OSM road network as a projected graph. Each edge retains geometry, road attributes, and a stable identifier. Rasterize edge geometries into a working canvas.

## Hybrid matching

Score candidate road segments using a weighted combination of foreground-mask overlap, proximity to target contours, contribution to local road density, connectivity, and stability relative to the previous frame. Start with deterministic greedy selection, then add local-search or graph-aware optimization. Avoid a full combinatorial optimization for every frame.

## Temporal coherence

Reuse prior-frame selections when compatible with the current mask. Penalize unnecessary edge toggles and use motion estimates to guide updates. Reset temporal state at scene cuts.

## Performance

Use bounded frame batches, reusable raster layers, and cache keys derived from source video metadata, preprocessing settings, graph identity, and matching parameters.
