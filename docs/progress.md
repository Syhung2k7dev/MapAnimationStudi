# Progress

## 2026-12-14

### OSM download stuck issue (user-reported)
- Reproduced locally: `download_road_graph()` timed out against `overpass-api.de` (30s) and some alternates were slow/broken.
- Confirmed root cause: Overpass endpoint slowness/timeouts; old in-process download could not be cancelled cleanly.
- Fixes implemented:
  - `src/map_animation_studio/map/osm_provider.py`: fallback across multiple Overpass endpoints, logging per endpoint, default timeout 60s.
  - `src/map_animation_studio/ui/main_window.py`: run OSM download in subprocess so Cancel works; load saved graph/metadata after success.
  - Added `run_dev.bat` / `run_dev.ps1` for one-click local run.
- Local verification:
  - `python -m compileall -q src/map_animation_studio` passed.
  - GUI smoke: `MainWindow` instantiated successfully with PySide6 offscreen/desktop init (`MAINWINDOW_OK`).
  - Real OSM download test (small HCMC bbox, `drive`, 60s timeout): succeeded (`nodes 24 edges 41`).

### Remaining risks
- Overpass can still be slow/rate-limited depending on network/time; user may need retry/smaller bbox.
- No full end-to-end GUI manual test on real user workflow/video in this session.
- Remaining product gaps from roadmap still open (full registration click-pick UI, global temporal optimization, advanced timeline, packaging verification).

### Graph loading stuck (.osm manual load)
- Reproduced: small .osm XML loads fine; large OSM exports can block in ox.graph_from_xml() with no cancel/feedback.
- Fix: load_graph now runs in cancellable subprocess (same pattern as download), converts .osm/.xml to cached .graphml in project map/ for faster reload, then loads graph.
- Verified: compile pass; small .osm and .graphml load smoke tests pass.
- Extra fix: removed blocking in-process graph reload after subprocess load; subprocess now returns graph via temp pickle and main process deserializes it (cancellable heavy step).
- Added .pbf loading support (when OSMnx/pyosmium available), clearer load logging, and file dialog support.
- UI fix: split action/preview controls into multiple rows, smaller button styles, scrollable central area, adaptive default window size for small screens.
- OSM load alternative: added lightweight OSM XML parser (roads-only, two-pass, low memory) used first for .osm/.xml; fallback to osmnx.graph_from_xml. Verified rasterization works with parsed graph.
- Rechecked load pipeline: subprocess load works for small .osm; likely user file is large/slow. Switched to one-pass lightweight OSM XML parser (roads only) as primary for .osm/.xml, with graph_from_xml fallback.
- UI made responsive for small screens (2-row controls, scroll area, adaptive window size).
