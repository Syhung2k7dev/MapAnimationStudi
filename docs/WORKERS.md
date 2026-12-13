# Background jobs

Long-running extraction, preprocessing, OSM download, GraphML loading, map rasterization, single-frame matching, sequence matching, and export operations run through app.workers.JobWorker on a Qt QThread.

- Worker progress and result/error callbacks are routed to MainWindow-owned Qt slots so UI updates run on the GUI thread.
- Only one background operation runs at a time.
- The progress dialog is modal and currently has no cancellation button because the worker operations do not yet share a cancellation token.
- MP4, GIF, and PNG exporters report frame/time-based progress through the same worker signal. FFmpeg progress is parsed from its machine-readable progress stream.
- Project settings can be changed between jobs. A running job uses the settings snapshot captured when it starts.

The remaining worker work is cooperative cancellation, safe shutdown, and finer-grained progress reporting.