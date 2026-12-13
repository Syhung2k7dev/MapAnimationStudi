# Map Animation Studio

Windows desktop application for transforming video into animations rendered from real-world road networks.

## Current implementation status

The `develop` branch contains an end-to-end first-pass pipeline for video preprocessing, OpenStreetMap road acquisition, hybrid road matching, temporal sequence matching, and MP4 export.

Implemented:
- PySide6 desktop shell with project create/open and versioned JSON persistence.
- Video metadata inspection, sequential frame extraction, and preprocessing into grayscale, masks, contours, and distance maps.
- Qt worker-thread execution for long-running frame extraction, preprocessing, OSM downloads, sequence matching, and MP4 export.
- OSMnx road graph download from user-entered WGS84 bounds, GraphML persistence, attribution metadata, graph loading, and static road raster preview.
- Hybrid edge matching using contour proximity and target grayscale intensity.
- Sequence matching with cached sparse road pixel indices, previous-frame edge continuity, histogram scene-cut detection/reset, per-frame output images, and a sequence manifest.
- Timeline duration reconstruction from extracted frame timestamps.
- MP4/H.264 export through the FFmpeg executable, with configurable output FPS and dimensions.

This is an early functional pipeline, not a finished polished product. Interactive map editing, advanced matching and optical-flow stabilization, clip/effect editing, preview playback controls, GIF/PNG export, robust cancellation/recovery, and Windows packaging remain in the roadmap. The code has been committed to GitHub but has not been verified by running the application on a Windows machine in this session.

## Technology

- Python 3.11+
- PySide6
- OpenCV and NumPy
- NetworkX
- OSMnx / GeoPandas / Shapely (optional geospatial dependencies)
- FFmpeg executable for MP4 encoding

The core video pipeline uses classical computer vision; no AI model or API key is required.

## Run on Windows

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[geo]"
python main.py
```

Install FFmpeg separately and ensure `ffmpeg.exe` is available on PATH before exporting MP4.

## Main workflow

1. Create or open a project.
2. Import a source video.
3. Extract frames and preprocess them.
4. Download a road graph by entering `north,south,east,west` WGS84 bounds, or load an existing GraphML file.
5. Run **Match frame sequence**.
6. Choose **Export MP4**.

## Project documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Algorithms](docs/ALGORITHMS.md)
- [Development roadmap](docs/ROADMAP.md)
- [Video pipeline](docs/VIDEO_PIPELINE.md)
- [OSM graph pipeline](docs/OSM_PIPELINE.md)
- [Map workspace and rasterization](docs/MAP_WORKSPACE.md)
- [Hybrid matching](docs/MATCHING.md)
- [Temporal sequence matching](docs/TEMPORAL_MATCHING.md)
- [Timeline and MP4 export](docs/EXPORT.md)
- [Background jobs](docs/WORKERS.md)
- [Licensing and attribution notes](docs/LICENSES.md)

## Data attribution

When using OpenStreetMap data, comply with ODbL and provide attribution, including © OpenStreetMap contributors. Respect the usage policies of data and tile providers.

The application source license will be finalized before public distribution.
