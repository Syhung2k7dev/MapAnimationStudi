# Map Animation Studio

Windows desktop application for transforming video into animations drawn from real-world road networks.

## Current implementation status

The develop branch now contains a first usable end-to-end workflow: import video, extract and preprocess frames, obtain an OpenStreetMap road graph, match roads to a frame sequence, preview the result, and export MP4, GIF, or PNG frames.

Implemented:
- PySide6 desktop application with project create/open, editable per-project processing/export settings, JSON persistence, automatic manifest backup, and backup recovery.
- Video metadata inspection and sequential frame extraction with source timestamps.
- Classical OpenCV preprocessing: grayscale, threshold masks, contours, and distance maps.
- SHA-256/configuration-keyed preprocessing cache to skip unchanged frame work.
- OSMnx road graph download from user-entered WGS84 bounds, GraphML persistence, and OSM attribution metadata.
- Interactive map/preview canvas with mouse-wheel zoom and drag panning, visual rectangle crop selection saved to project settings, and shared normalized crop/rotation applied consistently to rasterization and matching.
- Persistent recent-project menu for the last ten valid projects.
- Hybrid matching based on contour proximity, foreground occupancy, multi-scale contour shape, morphological skeleton alignment and optional optical-flow temporal priors, with cached sparse road-pixel indices.
- Sequence matching with previous-frame continuity, histogram scene-cut detection, per-frame content/config/graph cache keys, reuse of unchanged results, and a sequence manifest.
- Timeline frame slider, play/pause preview, playback speed and loop controls, and editable inclusive In/Out trim controls; selected clip range is honored by MP4, GIF and PNG export.
- Shared brightness, contrast, gamma, inversion and fade effects applied at export.
- MP4/H.264 export through FFmpeg with machine-readable progress reporting.
- GIF export with per-frame timing and PNG sequence export with timing metadata; both report per-frame progress.
- Qt background workers for long-running extraction, preprocessing, map download, matching, and export; worker callbacks are marshaled back to GUI-thread slots.
- Project settings dialog for sampling, preprocessing, matching, temporal behavior, and output dimensions/quality.
- Control-point registration dialog (affine/projective) with reprojection error reporting; saved transform can be applied in viewport/raster/matching pipeline (foundation, not full GIS georeferencing UI).
- Read-only project integrity report for source, graph, extracted frames, processed masks, matched sequence outputs, and registration status.
- Cooperative cancellation for frame extraction, preprocessing, sequence matching and MP4/GIF/PNG export; the app waits for safe cancellation before shutdown.
- Imported/relinked source videos are copied into the project and referenced by relative path.
- Windows PyInstaller build specification and PowerShell build script.

This is a working implementation baseline, not a claim that the application has been validated on every Windows machine. Full geographic control-point registration (click-to-pick on map/frame, overlay preview, WGS84-grounded workflow), connectivity-aware global matching, global temporal optimization beyond the local optical-flow prior, per-frame timing edits, transitions, overlays, glow, keyframed effects, deeper cache policy, and clean-machine packaging verification remain open work.

## Technology

- Python 3.11+
- PySide6
- OpenCV, NumPy, Pillow
- NetworkX
- OSMnx, GeoPandas, Shapely, PyProj
- FFmpeg executable for MP4 encoding

The core video-to-road matching pipeline uses classical computer vision; no AI model or API key is required.

## Run on Windows

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[geo]"
python -m map_animation_studio
```

FFmpeg must be installed separately and available on PATH for MP4 export. GIF and PNG export do not require FFmpeg.

## Build a Windows application folder

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\build_windows.ps1
```

The PyInstaller one-folder output is written to dist/MapAnimationStudio. See [Windows build notes](docs/WINDOWS_BUILD.md).

## Main workflow

1. Create or open a project.
2. Import a source video.
3. Extract frames and preprocess them.
4. Download a road graph using north,south,east,west WGS84 bounds, or load a GraphML file.
5. Build a road preview and run Match frame sequence.
6. Review the sequence with the timeline slider and play/pause controls.
7. Export MP4, GIF, or a PNG sequence.

## Project documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Algorithms](docs/ALGORITHMS.md)
- [Development roadmap](docs/ROADMAP.md)
- [Implementation progress log](docs/IMPLEMENTATION_PROGRESS.md)
- [Video pipeline](docs/VIDEO_PIPELINE.md)
- [OSM graph pipeline](docs/OSM_PIPELINE.md)
- [Map workspace](docs/MAP_WORKSPACE.md)
- [Hybrid matching](docs/MATCHING.md)
- [Temporal sequence matching](docs/TEMPORAL_MATCHING.md)
- [Timeline and MP4 export](docs/EXPORT.md)
- [GIF and PNG export](docs/IMAGE_EXPORT.md)
- [Cache and project recovery](docs/CACHE_RECOVERY.md)
- [Project integrity report](docs/PROJECT_VALIDATION.md)
- [Windows packaging](docs/WINDOWS_BUILD.md)
- [Background jobs](docs/WORKERS.md)
- [Licensing and attribution](docs/LICENSES.md)

## Data attribution

When using OpenStreetMap data, comply with ODbL and provide attribution, including © OpenStreetMap contributors. Respect data and tile-provider usage policies.

The application source license must be finalized before public distribution.
