# Architecture

## Principles

1. Keep Qt UI separate from image, map, matching, and rendering algorithms.
2. Keep project files portable and versioned.
3. Treat map acquisition, matching, animation, and encoding as independent services.
4. Run long operations in workers; never block the GUI thread.
5. Cache expensive intermediate artifacts with explicit provenance and invalidation.

## Layers

- UI: PySide6 windows, pages, timeline, preview, and dialogs.
- Application: project workflow, job orchestration, and configuration.
- Video: decoding, frame sampling, preprocessing, and audio metadata.
- Maps: OSM acquisition, graph normalization, projection, and rasterization.
- Matching: hybrid road drawing + road-density scoring, optimization, and temporal coherence.
- Animation: timeline, transitions, and compositing.
- Rendering: frame output and FFmpeg encoding.
- Infrastructure: cache, persistence, logging, and background workers.

## Hybrid image representation

Combine two signals: selected road segments reproduce contours and internal strokes; local road coverage approximates grayscale intensity. Keep these as separately weighted terms so users can tune the result.

## Project format

A project directory contains project.json and managed subdirectories for source media, map data, extracted frames, matching cache, previews, and exports. The manifest has a schema version and can be migrated as the application evolves.
