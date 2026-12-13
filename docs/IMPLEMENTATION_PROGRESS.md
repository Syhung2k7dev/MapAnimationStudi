# Implementation progress log

## Current develop milestone

The latest implementation increment expands the first end-to-end workflow beyond the original MP4-only baseline.

### Desktop and project handling
- Added project settings for frame sampling, preprocessing thresholding/morphology, matching weights and budgets, temporal scene-cut settings, output dimensions/quality, and timeline effects.
- Added project integrity reporting for source video, GraphML, extracted frames, processed masks, and matched sequence outputs.
- Imported/relinked source videos are copied into the project and stored using relative paths.
- Added source-video relinking and manifest backup/recovery.
- Added an interactive zoom/pan map and frame canvas with a Fit view control.
- Added a persistent recent-project menu for the ten most recent valid project folders.
- Added persistent recent-project navigation (up to ten valid project folders) to the File menu.
- Moved graph loading, map rasterization, and single-frame matching into background jobs.
- Routed worker callbacks through MainWindow Qt slots and prevented closing the app while a job is active.

### Matching and caching
- Added a shared normalized viewport transform (crop + rotation) used by both map rasterization and edge preparation, so preview and matcher apply the same framing.
- Exposed viewport crop fractions and rotation in project settings and included them in matching configuration/cache fingerprints.
- Upgraded the Hybrid matcher with multi-scale contour distance, morphological skeleton alignment and optional optical-flow-warped previous-road priors; skeletonization uses a bounded working resolution.
- Added cooperative cancellation to frame extraction, preprocessing, sequence matching, GIF/PNG export and FFmpeg encoding; completed per-frame cache/output is retained where safe for reruns.
- Changed the Hybrid density score to foreground-mask occupancy.
- Added SHA-256/configuration-keyed preprocessing cache.
- Added sequence cache keys using source masks/grayscale, prepared graph raster fingerprint, matching settings, scene-cut state, and previous selected edge IDs.
- Sequence metadata and manifest writes are atomic.

### Timeline and export
- Added GIF and PNG sequence export alongside MP4.
- Added editable inclusive In/Out frame trim controls shared by MP4, GIF and PNG export.
- Added editable inclusive In/Out frame trim controls; the selected range is used consistently by MP4, GIF and PNG export.
- Added brightness, contrast, gamma, inversion, fade-in, and fade-out effects shared by all three export paths.
- Added per-frame GIF/PNG progress and FFmpeg machine-readable progress reporting.

### Windows distribution
- Added a module entry point, PyInstaller one-folder specification, PowerShell build script, and build documentation.
- FFmpeg remains a separate install requirement for MP4 export.

## Still outstanding
- Viewport registration is configurable as a normalized crop and rotation; geographic control-point registration between a chosen video frame and explicit WGS84 coordinates remains a separate advanced workflow.
- Road-class styling and spatial indexing for very large road graphs.
- Connectivity-aware/global edge selection and global sequence optimization.
- Inclusive In/Out frame trimming is available in the timeline and applies to MP4, GIF and PNG exports; per-frame duration editing, transitions, overlays, glow and keyframed effects remain.
- Cooperative cancellation is implemented for long-running jobs; cache cleanup/size limits and automatic partial-run continuation still remain.
- Deeper project/media checksum validation.
- Clean Windows machine build and runtime verification, installer, app icon, final licensing review.

No Windows runtime or visual-quality validation is claimed by this log. The code changes are committed to develop; runtime verification remains a separate step.
