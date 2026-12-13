# Map Animation Studio

Desktop application for transforming video into animations rendered from real-world road networks.

## Status

Initial foundation: PySide6 desktop shell, project persistence, video metadata inspection, architecture documents, and Hybrid rendering direction (road drawing + road density).

## Technology

- Python 3.11+
- PySide6
- OpenCV and NumPy
- NetworkX
- OSMnx / GeoPandas / Shapely (optional geospatial dependencies)
- FFmpeg for final encoding

## Run on Windows

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e .
    python main.py

Install geospatial dependencies with: pip install -e ".[geo]". FFmpeg must be installed separately and available on PATH.

## Project documentation

See docs/ARCHITECTURE.md, docs/ALGORITHMS.md, and docs/ROADMAP.md.

## Data attribution

When using OpenStreetMap data, comply with ODbL and provide attribution, including © OpenStreetMap contributors. Respect the usage policies of data and tile providers.

The application source license will be finalized before public distribution.
