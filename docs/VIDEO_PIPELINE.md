# Video preprocessing pipeline

The first video-processing layer is implemented with OpenCV and NumPy; it does not call an AI service.

## Frame extraction

`video.frame_extractor.extract_frames` decodes the source sequentially, samples at a configurable target FPS, preserves aspect ratio within maximum dimensions, and writes numbered images plus `frames.json`. Sequential decoding avoids depending on codec-specific random-seek behavior. A progress callback and cancellation callback are supported for a future GUI worker.

Example:

```python
from pathlib import Path
from map_animation_studio.video.frame_extractor import (
    FrameExtractionConfig,
    extract_frames,
)

frames = extract_frames(
    Path("input.mp4"),
    Path("project/frames/source"),
    FrameExtractionConfig(sample_fps=5, max_width=1280, max_height=720),
)
```

## Classical image preprocessing

`video.preprocessing.preprocess_frame` produces:
- Grayscale image, with optional Gaussian blur.
- Foreground mask using Otsu, fixed, or adaptive thresholding.
- Contour raster for road-drawing similarity.
- Normalized distance transform for contour-proximity scoring.

Foreground is white by default. Set `invert=True` for dark foreground on a bright background. Morphological closing is optional and controlled by the kernel size.

`process_frame_file` persists grayscale, mask, contour, and distance images for inspection and later matching.

## Current limitations

- This layer does not yet download or query OpenStreetMap.
- It does not yet match roads to frames or render a finished animation.
- GUI integration should run extraction in a worker thread; do not run a long decode loop on the Qt UI thread.
- Threshold parameters are exposed in Python now; a GUI settings panel is a later phase.
