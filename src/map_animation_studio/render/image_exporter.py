"""GIF and PNG-sequence export for matched animation frames."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from PIL import Image

from map_animation_studio.animation.effects import EffectSettings, apply_image_effects
from map_animation_studio.animation.timeline import frame_durations


class ImageExportError(Exception):
    """Raised when image-sequence export fails."""


def _read_sequence(manifest_path: Path, start_frame: int = 0, end_frame: int | None = None) -> tuple[dict[str, Any], list[Path], list[float]]:
    manifest_path = manifest_path.expanduser().resolve()
    if not manifest_path.is_file():
        raise ImageExportError(f"Sequence manifest does not exist: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImageExportError(f"Could not read sequence manifest: {exc}") from exc
    records = manifest.get("frames", [])
    if not records:
        raise ImageExportError("The sequence contains no frames")
    paths: list[Path] = []
    timestamps: list[float | None] = []
    for record in records:
        name = record.get("output_image")
        if not name:
            raise ImageExportError("A frame record is missing output_image")
        path = (manifest_path.parent / name).resolve()
        if not path.is_file() or manifest_path.parent.resolve() not in path.parents:
            raise ImageExportError(f"Matched frame is missing or outside sequence folder: {path}")
        paths.append(path)
        value = record.get("timestamp_seconds")
        timestamps.append(None if value is None else float(value))
    durations = frame_durations(timestamps, float(manifest.get("input_fps", 5.0)))
    if start_frame < 0 or (end_frame is not None and end_frame < start_frame):
        raise ImageExportError("Invalid clip frame range")
    last_frame = len(paths) - 1 if end_frame is None else min(end_frame, len(paths) - 1)
    if start_frame > last_frame:
        raise ImageExportError("Clip start is beyond the available sequence")
    return manifest, paths[start_frame:last_frame + 1], durations[start_frame:last_frame + 1]


def _fit_image(image: Image.Image, width: int | None, height: int | None) -> Image.Image:
    if width is None and height is None:
        return image
    if not width or not height or width < 1 or height < 1:
        raise ImageExportError("Both output width and height must be positive")
    image = image.convert("RGBA")
    image.thumbnail((width, height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 255))
    canvas.alpha_composite(image, ((width - image.width) // 2, (height - image.height) // 2))
    return canvas


def export_gif(
    sequence_manifest: Path,
    output_path: Path,
    width: int | None = None,
    height: int | None = None,
    loop: int = 0,
    effects: EffectSettings | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    start_frame: int = 0,
    end_frame: int | None = None,
) -> dict[str, Any]:
    """Write an optimized looping GIF using extracted source-frame durations."""
    _, paths, durations = _read_sequence(sequence_manifest, start_frame, end_frame)
    output_path = output_path.expanduser().resolve()
    if output_path.suffix.lower() != ".gif":
        raise ImageExportError("GIF output path must end in .gif")
    if loop < 0:
        raise ImageExportError("loop must be zero (infinite) or a positive count")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    frames: list[Image.Image] = []
    try:
        elapsed = 0.0
        total_duration = sum(durations)
        for index, (path, duration) in enumerate(zip(paths, durations), start=1):
            if cancelled and cancelled():
                raise InterruptedError("GIF export cancelled.")
            with Image.open(path) as source:
                frame = _fit_image(source.convert("RGBA"), width, height)
                frame = apply_image_effects(frame, elapsed, total_duration, effects)
                frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=256))
            elapsed += duration
            if progress:
                progress(index, len(paths))
        durations_ms = [max(20, round(value * 1000)) for value in durations]
        frames[0].save(
            output_path, save_all=True, append_images=frames[1:],
            duration=durations_ms, loop=loop, optimize=True, disposal=2,
        )
    except InterruptedError:
        raise
    except (OSError, ValueError) as exc:
        raise ImageExportError(f"Could not encode GIF: {exc}") from exc
    finally:
        for frame in frames:
            frame.close()
    return {
        "output_path": str(output_path),
        "frame_count": len(paths),
        "duration_seconds": sum(durations),
        "size_bytes": output_path.stat().st_size,
    }


def export_png_sequence(
    sequence_manifest: Path,
    output_dir: Path,
    width: int | None = None,
    height: int | None = None,
    effects: EffectSettings | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    start_frame: int = 0,
    end_frame: int | None = None,
) -> dict[str, Any]:
    """Copy matched frames into a numbered PNG sequence with timing metadata."""
    manifest, paths, durations = _read_sequence(sequence_manifest, start_frame, end_frame)
    output_dir = output_dir.expanduser().resolve()
    if output_dir == Path(sequence_manifest).expanduser().resolve().parent:
        raise ImageExportError("Choose a PNG output folder different from the matched sequence folder")
    output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    source_records = manifest.get("frames", [])
    elapsed = 0.0
    total_duration = sum(durations)
    for index, (source_path, duration) in enumerate(zip(paths, durations)):
        if cancelled and cancelled():
            raise InterruptedError("PNG sequence export cancelled; completed images are retained.")
        destination = output_dir / f"frame_{index:06d}.png"
        try:
            with Image.open(source_path) as source:
                image = _fit_image(source.convert("RGBA"), width, height)
                image = apply_image_effects(image, elapsed, total_duration, effects)
                image.save(destination, format="PNG", optimize=True)
            elapsed += duration
        except (OSError, ValueError) as exc:
            raise ImageExportError(f"Could not write PNG frame {destination}: {exc}") from exc
        if progress:
            progress(index + 1, len(paths))
        records.append({
            "index": index,
            "file": destination.name,
            "duration_seconds": duration,
            "source_timestamp_seconds": source_records[start_frame + index].get("timestamp_seconds"),
        })
    output_manifest = {
        "format": "png-sequence",
        "frame_count": len(records),
        "input_fps": manifest.get("input_fps", 5.0),
        "frames": records,
    }
    (output_dir / "sequence.json").write_text(
        json.dumps(output_manifest, indent=2), encoding="utf-8"
    )
    return {
        "output_dir": str(output_dir),
        "frame_count": len(records),
        "duration_seconds": sum(durations),
    }
