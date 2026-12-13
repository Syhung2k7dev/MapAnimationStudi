# Windows build and distribution

## Development launch

Use Python 3.11 or newer:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[geo]"
python -m map_animation_studio
```

## Build a Windows application folder

Run PowerShell from the repository root:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\build_windows.ps1
```

The script installs the optional geospatial stack and PyInstaller, then creates a one-folder build in dist/MapAnimationStudio. The build bundles Python and application dependencies; it does not bundle FFmpeg.

## External FFmpeg dependency

MP4 export requires ffmpeg.exe to be installed separately and discoverable on PATH. The application reports a useful error if it is missing. GIF and PNG sequence export use Pillow and do not require FFmpeg.

## Distribution checklist

- Build on a supported Windows machine using the intended Python architecture.
- Test on a clean Windows account without a development Python environment.
- Confirm Qt platform plugins and geospatial native libraries are collected.
- Verify OSM graph download, GraphML load, frame extraction, matching, GIF, PNG, and MP4 workflows.
- Include OpenStreetMap attribution and comply with ODbL.
- Review third-party package licenses before redistributing the build.
- Add a code-signing certificate and installer only when distribution requirements are known.

A successful PyInstaller invocation alone does not establish that every workflow works on a clean Windows machine.
