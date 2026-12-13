"""MP4 encoding for a completed road-animation sequence."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from map_animation_studio.animation.effects import EffectSettings
from map_animation_studio.animation.timeline import TimelineSettings, frame_durations


class ExportError(Exception):
    """Raised when an animation cannot be encoded."""


def _concat_quote(path: Path) -> str:
    value = str(path.resolve()).replace("\\", "/")
    return "'" + value.replace("'", "'\\''") + "'"


def _find_ffmpeg(explicit_path: str | None = None) -> str:
    if explicit_path:
        resolved = shutil.which(explicit_path)
        if resolved:
            return resolved
        candidate = Path(explicit_path).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        raise ExportError(f"FFmpeg executable was not found: {explicit_path}")
    resolved = shutil.which("ffmpeg")
    if not resolved:
        raise ExportError(
            "FFmpeg was not found on PATH. Install FFmpeg and restart the application."
        )
    return resolved


def encode_sequence(
    sequence_manifest: Path,
    output_path: Path,
    settings: TimelineSettings | None = None,
    ffmpeg_path: str | None = None,
    effects: EffectSettings | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    start_frame: int = 0,
    end_frame: int | None = None,
) -> dict[str, Any]:
    """Encode ordered sequence images to MP4 using FFmpeg's concat demuxer."""
    settings = settings or TimelineSettings()
    settings.validate()
    sequence_manifest = sequence_manifest.expanduser().resolve()
    output_path = output_path.expanduser().resolve()
    if output_path.suffix.lower() != ".mp4":
        raise ExportError("The current exporter supports MP4 output only")
    if not sequence_manifest.is_file():
        raise ExportError(f"Sequence manifest does not exist: {sequence_manifest}")
    try:
        manifest = json.loads(sequence_manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExportError(f"Could not read sequence manifest: {exc}") from exc

    records = manifest.get("frames", [])
    if not records:
        raise ExportError("The sequence manifest contains no matched frames")
    frame_paths: list[Path] = []
    timestamps: list[float | None] = []
    for record in records:
        name = record.get("output_image")
        if not name:
            raise ExportError("A sequence record is missing output_image")
        image_path = sequence_manifest.parent / name
        if not image_path.is_file():
            raise ExportError(f"Matched frame is missing: {image_path}")
        frame_paths.append(image_path)
        timestamp = record.get("timestamp_seconds")
        timestamps.append(None if timestamp is None else float(timestamp))

    if start_frame < 0 or (end_frame is not None and end_frame < start_frame):
        raise ExportError("Invalid clip frame range")
    all_durations = frame_durations(timestamps, float(manifest.get("input_fps", 5.0)))
    last_frame = len(frame_paths) - 1 if end_frame is None else min(end_frame, len(frame_paths) - 1)
    if start_frame > last_frame:
        raise ExportError("Clip start is beyond the available sequence")
    frame_paths = frame_paths[start_frame:last_frame + 1]
    durations = all_durations[start_frame:last_frame + 1]
    effects = effects or EffectSettings()
    effects.validate()
    output_duration = sum(durations)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = _find_ffmpeg(ffmpeg_path)
    concat_path = output_path.with_suffix(".ffconcat")
    try:
        lines = ["ffconcat version 1.0"]
        for image_path, duration in zip(frame_paths, durations):
            lines.append(f"file {_concat_quote(image_path)}")
            lines.append(f"duration {duration:.9f}")
        # concat demuxer needs the final image repeated for its final duration.
        lines.append(f"file {_concat_quote(frame_paths[-1])}")
        concat_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        filters = [
            f"eq=brightness={effects.brightness - 1.0:.4f}:"
            f"contrast={effects.contrast:.4f}:gamma={effects.gamma:.4f}"
        ]
        if effects.invert:
            filters.append("negate")
        if effects.fade_in_seconds > 0:
            filters.append(f"fade=t=in:st=0:d={effects.fade_in_seconds:.4f}")
        if effects.fade_out_seconds > 0:
            fade_start = max(0.0, output_duration - effects.fade_out_seconds)
            filters.append(
                f"fade=t=out:st={fade_start:.4f}:d={effects.fade_out_seconds:.4f}"
            )
        filters.extend([
            f"fps={settings.output_fps}",
            f"scale={settings.width}:{settings.height}:force_original_aspect_ratio=decrease",
            f"pad={settings.width}:{settings.height}:(ow-iw)/2:(oh-ih)/2:color={settings.background}",
            "format=yuv420p",
        ])
        video_filter = ",".join(filters)
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_path),
            "-vf", video_filter,
            "-progress", "pipe:1", "-nostats",
            "-c:v", settings.codec, "-preset", settings.preset,
            "-crf", str(settings.quality), "-r", str(settings.output_fps),
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
            str(output_path),
        ]
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if process.stdout is not None:
            for line in process.stdout:
                if cancelled and cancelled():
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    raise InterruptedError("MP4 export cancelled; partial output was discarded.")
                if progress and line.startswith("out_time_ms="):
                    try:
                        elapsed_ms = int(line.partition("=")[2].strip())
                        progress(min(elapsed_ms, round(output_duration * 1_000_000)) // 1000,
                                 max(1, round(output_duration * 1000)))
                    except ValueError:
                        continue
        stderr = process.stderr.read() if process.stderr is not None else ""
        return_code = process.wait()
        if return_code != 0:
            raise ExportError(f"FFmpeg failed: {(stderr or 'Unknown FFmpeg error')[-3500:]}")
        if progress:
            total_ms = max(1, round(output_duration * 1000))
            progress(total_ms, total_ms)
    except InterruptedError:
        try:
            output_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    except OSError as exc:
        raise ExportError(f"Could not run or prepare FFmpeg export: {exc}") from exc
    finally:
        try:
            concat_path.unlink(missing_ok=True)
        except OSError:
            pass

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise ExportError("FFmpeg completed without producing a valid MP4 file")
    return {
        "output_path": str(output_path),
        "frame_count": len(frame_paths),
        "duration_seconds": sum(durations),
        "output_fps": settings.output_fps,
        "width": settings.width,
        "height": settings.height,
        "size_bytes": output_path.stat().st_size,
    }
