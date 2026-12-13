# Timeline and MP4 export

The first timeline model is in `animation.timeline`. It validates output FPS, dimensions, background color, and H.264 quality. Frame durations are reconstructed from the extraction timestamps stored in the sequence manifest; if timestamps are absent or invalid, the recorded sample FPS is used.

The MP4 encoder in `render.ffmpeg_encoder` uses the FFmpeg concat demuxer to preserve the sampled frame timing, then converts the result to a constant output FPS and scales/pads it to the configured canvas. Output uses H.264, yuv420p, and fast-start metadata for broad playback compatibility.

## Desktop workflow

1. Import a video.
2. Extract and preprocess frames.
3. Download or load an OSM road graph.
4. Run **Match frame sequence**.
5. Choose **Export MP4**, **Export GIF**, or **Export PNG sequence** and select the output location.

After sequence matching, the desktop app loads the matched images into a basic timeline preview with a frame slider and play/pause control. Playback uses the sampled input FPS. The export action runs on a Qt worker thread. The default output path is `export/animation.mp4`. It reads `animation.output_fps` and `export.width` / `export.height` from the project manifest.

## FFmpeg requirement

FFmpeg must be installed separately and its executable must be available on the system PATH. The application reports a clear error if FFmpeg cannot be located. No FFmpeg Python wrapper or hosted API is required.

## Current limitations

- MP4/H.264, GIF, and PNG sequence export are implemented; the current timeline still has no clip editor, transitions, overlays, or keyframed effects.
- The current timeline has a fixed duration per sampled frame and no clip editor, transitions, overlays, or keyframed effects.
- Export uses the matched frame sequence as-is; no optical-flow interpolation is performed.
- The UI runs encoders in a background worker. Progress is currently coarse-grained because FFmpeg does not yet expose frame-level progress to the UI.
