# Background video processing

The desktop window now exposes **Extract frames** and **Preprocess frames** actions. Both run through the reusable `app.workers.JobWorker` on a Qt `QThread`, keeping the main window responsive while processing.

- Frame extraction reads the imported source video and writes sampled frames to `frames/source`.
- Preprocessing reads those extracted frames and writes grayscale, mask, contour, and distance outputs to `frames/processed`.
- Progress is reported to a modal progress dialog.
- Only one background job is allowed at a time.

The current UI uses a default sampling rate of 5 FPS and maximum frame dimensions of 1280×720. These are initial defaults; a settings panel for per-project overrides is still required. The first worker implementation does not yet expose cancellation.
