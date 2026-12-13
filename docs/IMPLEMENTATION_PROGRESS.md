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
- Moved graph loading, map rasterization, and single-frame matching into background jobs.
- Routed worker callbacks through MainWindow Qt slots and prevented closing the app while a job is active.

### Matching and caching
- Added a shared normalized viewport transform (crop + rotation) used by both map rasterization and edge preparation, so preview and matcher apply the same framing.
- Exposed viewport crop fractions and rotation in project settings and included them in matching configuration/cache fingerprints.
- Upgraded the Hybrid matcher with multi-scale contour distance, morphological skeleton alignment, foreground-bounds culling and optional optical-flow-warped previous-road priors; skeletonization uses a bounded working resolution.
- Added cooperative cancellation to frame extraction, preprocessing, sequence matching, GIF/PNG export and FFmpeg encoding; completed per-frame cache/output is retained where safe for reruns.
- Changed the Hybrid density score to foreground-mask occupancy.
- Added SHA-256/configuration-keyed preprocessing cache.
- Added sequence cache keys using source masks/grayscale, prepared graph raster fingerprint, matching settings, scene-cut state, and previous selected edge IDs.
- Sequence metadata and manifest writes are atomic.

### Timeline and export
- Added GIF and PNG sequence export alongside MP4.
- Added editable inclusive In/Out frame trim controls shared by MP4, GIF and PNG export.
- Added brightness, contrast, gamma, inversion, fade-in, and fade-out effects shared by all three export paths.
- Added per-frame GIF/PNG progress and FFmpeg machine-readable progress reporting.

### Windows distribution
- Added a module entry point, PyInstaller one-folder specification, PowerShell build script, and build documentation.
- FFmpeg remains a separate install requirement for MP4 export.

## Still outstanding
- Viewport registration is configurable as a normalized crop and rotation; geographic control-point registration between a chosen video frame and explicit WGS84 coordinates remains a separate advanced workflow.
- Road-class styling and spatial indexing for very large road graphs.
- Connectivity-aware/global edge selection and global sequence optimization.
- Per-frame duration editing, transitions, overlays, glow and keyframed effects remain.
- Cooperative cancellation is implemented for long-running jobs; cache cleanup/size limits and automatic partial-run continuation still remain.
- Deeper project/media checksum validation.
- Clean Windows machine build and runtime verification, installer, app icon, final licensing review.

No Windows runtime or visual-quality validation is claimed by this log. The code changes are committed to develop; runtime verification remains a separate step.

## Increment: viewport selection UI, registration foundation, cache/playback controls

### Map / viewport selection
- Added interactive crop selection on the map canvas (Select crop mode): drag a rectangle on the map preview to set normalized matching.viewport_crop, saved to project manifest. Added Clear crop to reset crop/rotation.
- Kept existing pan/zoom/fit behavior when selection mode is off.

### Geographic registration foundation (priority A, partial)
- Added map/registration.py with control-point model, affine/projective transform computation (cv2), reprojection error reporting, and image warp application.
- Added Registration dialog (UI) to enter/edit control-point pairs (map pixel <-> frame pixel, optional lat/lon), compute transform, and save to manifest.
- Added egistration field to project manifest defaults (backward compatible; old projects load with no registration).
- Wired optional registration warp through viewport/rasterizer/matching config so the same transform is applied consistently when present.
- Validation report now shows registration status.

### Cache / playback
- Added global/project derived cache size/clear helpers (core/cache.py) and a Clear cache action (keeps source video, manifest, saved graph).
- Added preview playback speed control and loop toggle.

### Checks
- python -m compileall -q src/map_animation_studio passed.
- Smoke-tested registration transform computation/warp and cache helpers via Python scripts.
- No Windows GUI runtime/manual visual validation performed in this environment.

## Increment: matching connectivity/highway priority, cache prune, validation checksum

- Matching: added highway tag capture + configurable highway priority weight and connectivity bonus (prefer edges connected to selected network) in dge_matcher.py; config/manifest wired.
- Cache policy: added prune_directory() (age/size policy) and Prune cache UI action (default: >30 days or >2GB global cache).
- Validation: source SHA-256 stored on import/relink and checked by integrity report; missing/changed/invalid states surfaced. Basic GraphML file checks added.
- Checks: python -m compileall -q src/map_animation_studio passed after changes.
