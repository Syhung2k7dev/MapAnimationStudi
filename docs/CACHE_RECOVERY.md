# Cache and project recovery

## Preprocessing cache

Each processed source frame receives a sidecar cache record. The cache key combines:
- SHA-256 of the source frame bytes.
- The complete preprocessing configuration.
- A cache schema version.

A cache hit is accepted only when all expected grayscale, mask, contour, and distance images still exist. If the source bytes or settings change, or an output is missing, the frame is processed again. The cache metadata is written atomically after all output images have been created.

## Sequence matching cache

Each matched frame has a sidecar cache key derived from the mask and grayscale source hashes, the prepared road-graph raster fingerprint, matching configuration, prior selected edge IDs, and scene-cut state. Re-running an unchanged sequence reuses valid frame results; if an earlier frame changes, its changed selected-edge set invalidates dependent later frames naturally.

The sequence manifest is written through a temporary file and atomically replaced after the run completes.

## Project manifest recovery

Before replacing project.json, the application copies the last manifest to project.json.bak and then atomically replaces the primary manifest from a temporary file.

When opening a project:
1. The primary manifest is read and its schema version is checked.
2. If it is unreadable or unsupported, the backup is checked.
3. A valid backup is copied back to project.json and the UI displays a recovery warning.
4. If both copies are invalid, opening fails with a project error.

The application copies imported/relinked source video into the project source folder and stores a relative path, making normal project moves more reliable. The backup protects project settings and paths, not the large video, graph, extracted frames, or matching outputs. Those files should be backed up separately.

## Remaining reliability work

- Add a cache size limit and cleanup controls.
- Resume an interrupted run from a partially completed sequence manifest, not only reuse complete prior frame outputs.
- Add cancellation tokens and safe partial-output cleanup.
- Add project integrity scanning for missing referenced files.
- Add optional cache size limits and cleanup controls.
