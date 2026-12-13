# Licenses and Attribution

## OpenStreetMap

When using OpenStreetMap data, comply with the Open Database License (ODbL) and provide attribution such as © OpenStreetMap contributors. Review current OSM attribution and licensing guidance before distributing data or derived databases.

## Map tiles and providers

Do not assume OSM data licensing grants permission to bulk-download tiles from a public tile server. Use a provider adapter and respect the chosen provider's terms, rate limits, and attribution requirements.

## Dependencies

Third-party Python packages retain their own licenses. The current runtime includes PySide6, NumPy, OpenCV, NetworkX, and Pillow; the optional geospatial extra includes OSMnx, GeoPandas, Shapely, and PyProj. Generate and review a complete dependency license inventory before release. PyInstaller is a build-time dependency and also has its own license.

## Application license

FFmpeg is an external executable used for MP4 encoding and is not bundled by the build script. Review the exact FFmpeg build configuration and its LGPL/GPL implications before redistributing it.

The application source license is intentionally not declared yet. Choose a license before publishing a distributable release.
