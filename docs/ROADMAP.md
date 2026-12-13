# Development Roadmap

The project is organized into 12 major phases. Status reflects code currently present in the repository, not planned work.

| Phase | Scope | Status |
|---|---|---|
| 1 | Project foundation, configuration, logging, project persistence | Complete (initial foundation) |
| 2 | PySide6 desktop GUI and navigation | In progress |
| 3 | Video ingestion and frame preprocessing | In progress |
| 4 | OpenStreetMap acquisition and graph construction | In progress |
| 5 | Map workspace and road visualization | In progress |
| 6 | Hybrid road-to-image matching engine | In progress (cached edge preparation added) |
| 7 | Temporal matching and flicker reduction | In progress (sequence baseline) |
| 8 | Animation timeline and effects | In progress (timing model) |
| 9 | Preview and rendering engine | In progress (FFmpeg encoder) |
| 10 | MP4, GIF, and PNG export | In progress (MP4 baseline) |
| 11 | Performance, caching, and recovery | Planned |
| 12 | Windows packaging and product documentation | Planned |

## Implemented

- Repository initialized with `main` and working branch `develop`.
- PySide6 desktop shell.
- Create/open project manifest with schema version.
- Video import and metadata persistence.
- Configurable sequential frame sampling and image extraction.
- Extraction manifest with source metadata and per-frame timestamps.
- Grayscale, threshold mask, contour, and distance-transform preprocessing.
- Optional OSMnx graph download from validated WGS84 bounds, GraphML persistence, and provenance/attribution sidecar.
- Projected road graph rasterization to a configurable monochrome canvas with edge-ID/projection metadata.
- Desktop UI can load a GraphML graph, attach it to a project, and display its raster preview.
- Initial hybrid greedy matcher scores road drawing/contour proximity, target intensity, and optional previous-frame preference; saves selected edge IDs and score metadata.
- Desktop UI can run the baseline matcher against a selected preprocessed mask.
- Sequence matching now prepares projected road edges once per run as sparse pixel-index arrays, applies previous-frame edge continuity, detects scene cuts with grayscale histograms, resets temporal state when needed, and saves a sequence manifest.
- Timeline durations are reconstructed from sampled frame timestamps; a frame-slider/play-pause preview displays matched frames.
- Desktop MP4 export uses FFmpeg H.264 encoding with configurable output dimensions and FPS.
- Qt worker-thread integration for frame extraction and preprocessing with progress reporting.
- Desktop OSM graph download using user-entered WGS84 bounds and selectable network type, persisted in the project.
- Architecture, algorithm, licensing, and video-pipeline documentation.

## Remaining in current phases

- GUI: interactive map workspace and project settings; basic sequence timeline slider and playback preview are implemented.
- Video: configurable extraction/preprocessing settings and validation across representative codecs and footage.
- Map: viewport selection, crop/registration, road-class styling, and large-area graph handling.
- Matching: viewport-aware candidate filtering, better tonal/density scoring, and more robust optimization.
- Temporal: optical-flow assistance and stronger flicker reduction beyond the current edge-ID continuity bonus.
- Export: GIF and PNG sequence output, richer quality controls, and visible FFmpeg progress.

## Deferred phases

Crash recovery, reusable cross-run caches, performance profiling on large road graphs, installer creation, and Windows packaging.

## Development notes

- Core video processing uses OpenCV/NumPy; no vision AI service or API key is required.
- Extraction currently runs as a Python API. A Qt worker integration is required before exposing long jobs directly from the GUI.
- Do not mark rendering or export complete until those implementations exist.
