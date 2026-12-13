# GIF and PNG sequence export

The image exporter reads the matched sequence manifest and reconstructs frame durations from source timestamps, falling back to the extraction sample FPS when timestamps are unavailable.

## GIF

GIF export writes an infinitely looping animation by default. The exporter uses a shared output canvas, preserves per-frame timing to the nearest 10 ms supported by GIF, and converts frames to an adaptive 256-color palette. Optional width and height settings scale frames proportionally and pad them to a fixed canvas.

## PNG sequence

PNG export writes numbered lossless frames and a sequence.json sidecar containing per-frame duration and source timestamp metadata. This is suitable for external compositing and editing workflows.

## Limitations

- GIF is palette-limited and may show banding on detailed imagery.
- Very long or high-resolution GIFs can consume significant memory because frames are assembled before encoding.
- Exported PNG files are lossless; output folder size depends on frame count and dimensions.
