from pathlib import Path

APP_DIR = Path.home() / ".map-animation-studio"
PROJECTS_DIR = APP_DIR / "projects"
CACHE_DIR = APP_DIR / "cache"
EXPORTS_DIR = APP_DIR / "exports"


def ensure_app_dirs() -> None:
    for path in (APP_DIR, PROJECTS_DIR, CACHE_DIR, EXPORTS_DIR):
        path.mkdir(parents=True, exist_ok=True)
