# Development Roadmap

The project is organized into 12 major phases. Status reflects code present in the repository; it does not imply Windows runtime validation.

| Phase | Scope | Status |
|---|---|---|
| 1 | Project foundation, configuration, logging, persistence | Implemented baseline with manifest backup/recovery |
| 2 | Desktop GUI and navigation | In progress; project settings, portable source relinking, recent-project menu, map canvas, workers and preview exist |
| 3 | Video ingestion and preprocessing | In progress; extraction, CV preprocessing and cache exist |
| 4 | OSM acquisition and graph construction | In progress; download, GraphML and provenance exist |
| 5 | Map workspace and road visualization | In progress; zoom/pan canvas, shared crop/rotation and recent-project menu exist; geographic registration remains |
| 6 | Hybrid road-to-image matching | In progress; foreground density, multi-scale contour and skeleton scoring with sparse edge cache |
| 7 | Temporal matching and flicker reduction | In progress; previous-edge continuity, scene-cut reset, resumable per-frame cache and cooperative cancellation |
| 8 | Timeline and effects | In progress; timestamp timing, preview, In/Out frame trimming and export-time brightness/contrast/gamma/invert/fades; per-frame timing and transitions remain |
| 9 | Preview and rendering | In progress; frame preview and FFmpeg rendering |
| 10 | MP4, GIF and PNG export | Implemented first versions; output verification still required |
| 11 | Performance, caching and recovery | In progress; preprocessing and sequence caches, project backup/recovery |
| 12 | Windows packaging and documentation | In progress; PyInstaller spec, PowerShell build script and module entry point; clean-machine verification remains |

## Implemented

- PySide6 desktop application and project create/open workflow.
- Versioned JSON project manifest with atomic replacement, previous-manifest backup, and recovery from a valid backup.
- Video metadata inspection, sequential frame sampling, source timestamps, and frame extraction.
- Classical OpenCV preprocessing for grayscale, foreground masks, contours, and distance transforms.
- SHA-256/configuration-keyed preprocessing cache; unchanged source frames can skip decoding, preprocessing, and output writes.
- Per-frame sequence cache keyed by source masks, graph raster fingerprint, matching settings, scene-cut state, and previous selected edge IDs.
- Imported/relinked source video is copied into the project and stored as a relative path.
- OSMnx road graph download using validated WGS84 bounds, GraphML persistence, and OSM attribution metadata.
- Static road graph rasterization, interactive zoom/pan canvas, and shared normalized viewport crop/rotation for rasterization and matching.
- Hybrid matching using contour proximity and foreground occupancy; sparse road-pixel arrays are reused across a sequence.
- Sequence matching with prior-frame edge continuity, histogram scene-cut detection/reset, per-frame metadata, and sequence manifest.
- Timeline timing reconstructed from source timestamps, plus a frame slider and play/pause preview.
- Shared export-time brightness, contrast, gamma, inversion, and fade-in/fade-out effects across MP4, GIF, and PNG.
- MP4/H.264 export through FFmpeg.
- GIF export with frame durations and PNG sequence export with a timing manifest.
- Qt background workers with GUI-thread result/error/progress handling.
- Python module entry point, PyInstaller one-folder spec, and Windows PowerShell build script.
- README and implementation notes for all currently implemented subsystems.

## Remaining work

### Desktop and project workflow
- Persistent recent-project list, read-only project integrity report and missing-source relinking are implemented.
- Cooperative cancel controls are implemented for frame extraction, preprocessing, sequence matching and exports; safe shutdown waits for cancellation to reach a frame/progress boundary.
- Cache size/clear action is implemented (global + project-derived cache cleanup); automatic size limits/policies remain.

### Map workspace
- Normalized crop and rotation are persisted and shared by rasterization/matching; interactive rectangle crop selection exists on the map canvas.
- Control-point registration foundation exists (affine/projective transform, reprojection error, manifest storage, pipeline warp hook); click-to-pick UI, overlay preview, and full WGS84-grounded workflow remain.
- Road-class styling and optional road hierarchy weighting.
- Large-area graph simplification and spatial indexing.

### Matching and temporal quality
- Multi-scale contour, skeleton alignment, foreground-bounds culling and optical-flow-warped temporal priors are implemented; connectivity-aware/global selection remains.
- Add geographic control-point registration so map geometry and target image share an explicit WGS84 coordinate transform.
- Global sequence optimization and optical-flow parameter tuning against real footage.
- Tune against real sample footage and visually inspect outputs.

### Timeline, preview and effects
- In/Out trim is implemented; playback speed and loop controls are implemented; editable per-frame durations, transitions, overlays, glow and keyframed effects remain.
- Better preview scaling and richer playback controls remain.
- More responsive progress reporting for encoding and long jobs.

### Reliability and distribution
- Per-frame sequence cache resumes completed frames after interruption; cache cleanup/size limits and deeper integrity checks remain.
- Clean-machine Windows build verification, native dependency collection and installer.
- Final license review, application icon, versioning, and release notes.

## Important constraints

- No AI vision service or API key is required for the core pipeline.
- OpenStreetMap data requires ODbL attribution and compliance with provider usage policies.
- A successful source commit or PyInstaller invocation is not proof of runtime correctness. Mark Windows distribution complete only after checking it on a clean Windows environment.
