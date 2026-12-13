# Map Animation Studio

Desktop application for transforming video into animations rendered from real-world road networks.

## Status

The initial desktop foundation and the first reusable video-processing layer are implemented on the `develop` branch:
- PySide6 desktop shell and project create/open flows.
- Versioned JSON project manifest and application directories.
- Video metadata inspection with OpenCV.
- Configurable sequential frame extraction with FPS sampling, aspect-ratio-preserving resize, progress/cancellation callbacks, and extraction metadata.
- Classical image preprocessing: grayscale, Otsu/fixed/adaptive foreground masks, contours, and normalized distance transforms.
- Optional OSMnx road-graph acquisition from validated WGS84 bounds, GraphML persistence, and download provenance metadata.
- Projected road-graph rasterization into a matching-ready monochrome image, with edge-ID and projection metadata.
- Desktop workflow to load a GraphML road graph into a project and display its raster preview.
- Hybrid rendering direction: road drawing + road density.

OSM graph acquisition, map workspace, road-to-image matching, animation, preview, and final export are not implemented yet. See [the roadmap](docs/ROADMAP.md) for phase status.

## Technology

- Python 3.11+
- PySide6
- OpenCV and NumPy
- NetworkX
- OSMnx / GeoPandas / Shapely (optional geospatial dependencies)
- FFmpeg for final encoding

## Run on Windows

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e .
    python main.py

Install geospatial dependencies with: `pip install -e ".[geo]"`. FFmpeg must be installed separately and available on PATH.

## Video processing modules

See [docs/VIDEO_PIPELINE.md](docs/VIDEO_PIPELINE.md) for extraction and preprocessing examples. The modules can be used independently:

- `map_animation_studio.video.frame_extractor.extract_frames`
- `map_animation_studio.video.preprocessing.preprocess_frame`
- `map_animation_studio.video.preprocessing.process_frame_file`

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
