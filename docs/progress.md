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
