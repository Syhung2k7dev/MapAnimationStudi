"""Timeline timing and output settings."""
from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class TimelineSettings:
    output_fps: int = 15
    width: int = 1920
    height: int = 1080
    background: str = "black"
    codec: str = "libx264"
    preset: str = "medium"
    quality: int = 18

    def validate(self) -> None:
        if self.output_fps < 1 or self.output_fps > 120:
            raise ValueError("output_fps must be between 1 and 120")
        if self.width < 16 or self.height < 16:
            raise ValueError("Output dimensions must be at least 16 pixels")
        if self.width % 2 or self.height % 2:
            raise ValueError("H.264 output dimensions must be even numbers")
        if self.quality < 0 or self.quality > 51:
            raise ValueError("H.264 quality must be between 0 and 51")
        if self.codec not in {"libx264"}:
            raise ValueError("Only the libx264 encoder is currently supported")
        if not re.fullmatch(
            r"(?:black|white|gray|red|blue|green|transparent|#[0-9A-Fa-f]{6})",
            self.background,
        ):
            raise ValueError("background must be a supported color name or #RRGGBB")


def frame_durations(
    timestamps: list[float | None],
    fallback_fps: float = 5.0,
) -> list[float]:
    """Return per-frame durations from source timestamps or a fallback FPS."""
    if fallback_fps <= 0:
        raise ValueError("fallback_fps must be greater than zero")
    if not timestamps:
        return []
    fallback = 1.0 / fallback_fps
    values = [None if value is None else float(value) for value in timestamps]
    if any(value is None for value in values):
        return [fallback] * len(values)
    concrete = [float(value) for value in values]
    if any(right <= left for left, right in zip(concrete, concrete[1:])):
        return [fallback] * len(values)
    if len(concrete) == 1:
        return [fallback]
    differences = [right - left for left, right in zip(concrete, concrete[1:])]
    last_duration = sorted(differences)[len(differences) // 2]
    return [*differences, last_duration]
