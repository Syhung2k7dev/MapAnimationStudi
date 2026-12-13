$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher 'py' was not found. Install Python 3.11 or newer."
}

py -3.11 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -e ".[geo,dev]"
& .\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm MapAnimationStudio.spec

if (Get-Command ffmpeg -ErrorAction SilentlyContinue) {
    Write-Host "FFmpeg detected. MP4 export should be available."
} else {
    Write-Warning "FFmpeg was not found on PATH. Install FFmpeg separately to enable MP4 export."
}

Write-Host "Build output: $Root\dist\MapAnimationStudio"
