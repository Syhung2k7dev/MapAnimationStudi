@echo off
cd /d "%~dp0"
set PYTHONPATH=%~dp0src
python -m map_animation_studio
pause
