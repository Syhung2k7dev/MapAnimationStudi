# Timeline and export

The timeline model in animation.timeline reconstructs frame durations from source timestamps and validates output FPS, dimensions, background color, and H.264 quality. If timestamps are missing or invalid, the recorded extraction sample FPS is used. The desktop timeline exposes inclusive In and Out frame indices; the same selected range is passed to MP4, GIF and PNG exporters.

## MP4

The MP4 encoder in render.ffmpeg_encoder uses the FFmpeg concat demuxer to preserve sampled frame timing, then converts the result to a constant output FPS and scales/pads it to the configured canvas. Output uses H.264, yuv420p, and fast-start metadata.

## GIF and PNG

GIF export uses the same per-frame durations, an adaptive 256-color palette, and a configurable output canvas. PNG sequence export writes numbered lossless frames and a sequence.json timing sidecar. See IMAGE_EXPORT.md for details.

## Desktop workflow

1. Import a video into the project.
2. Extract and preprocess frames.
3. Download or load an OSM road graph.
4. Run Match frame sequence.
5. Review the matched images using the frame slider, play/pause, zoom and pan controls.
6. Choose Export MP4, Export GIF, or Export PNG sequence.

The Project settings dialog controls output FPS, canvas dimensions, H.264 quality, background color, GIF dimensions, brightness, contrast, gamma, inversion, and fade-in/fade-out. These effects are applied consistently by MP4, GIF, and PNG exporters. Export operations run on a Qt worker thread, report progress and support cooperative cancellation.

## External FFmpeg requirement

FFmpeg must be installed separately and its executable must be available on PATH for MP4 encoding. GIF and PNG export use Pillow and do not require FFmpeg.

## Remaining timeline work

- Inclusive In/Out clip trimming is implemented. Editable per-frame durations, transitions, overlays, glow, and keyframed effects remain.
- More advanced frame-level timing and transition controls.
- Preview speed control and timeline markers.