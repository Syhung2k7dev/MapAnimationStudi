"""Video frame sampling and extraction utilities."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import cv2


class FrameExtractionError(Exception):
    """Raised when a video cannot be decoded or its frames cannot be saved."""


@dataclass(frozen=True)
class FrameExtractionConfig:
    sample_fps: float = 5.0
    max_width: int = 1280
    max_height: int = 720
    image_format: str = "png"
    jpeg_quality: int = 95

    def validate(self) -> None:
        if self.sample_fps <= 0:
            raise ValueError("sample_fps must be greater than zero")
        if self.max_width <= 0 or self.max_height <= 0:
            raise ValueError("Maximum frame dimensions must be positive")
        if self.image_format.lower() not in {"png", "jpg", "jpeg"}:
            raise ValueError("image_format must be png, jpg, or jpeg")
        if not 1 <= self.jpeg_quality <= 100:
            raise ValueError("jpeg_quality must be between 1 and 100")


@dataclass(frozen=True)
class ExtractedFrame:
    index: int
    source_frame: int
    timestamp_seconds: float
    path: str
    width: int
    height: int


def _fit_size(width: int, height: int, max_width: int, max_height: int) -> tuple[int, int]:
    scale = min(max_width / width, max_height / height, 1.0)
    return max(1, round(width * scale)), max(1, round(height * scale))


def extract_frames(
    video_path: Path,
    output_dir: Path,
    config: FrameExtractionConfig | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> list[ExtractedFrame]:
    """Sample a video at a target FPS and write resized frames to output_dir.

    The source is decoded sequentially to avoid unreliable random seeking. A
    frame is selected when its presentation time reaches the next sample time.
    """
    config = config or FrameExtractionConfig()
    config.validate()
    video_path = video_path.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if not video_path.is_file():
        raise FrameExtractionError(f"Video file does not exist: {video_path}")

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FrameExtractionError(f"OpenCV could not open: {video_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    source_fps = float(capture.get(cv2.CAP_PROP_FPS))
    total_frames = max(0, int(capture.get(cv2.CAP_PROP_FRAME_COUNT)))
    if source_fps <= 0:
        capture.release()
        raise FrameExtractionError("Video reports an invalid frame rate")

    interval = 1.0 / config.sample_fps
    next_sample_time = 0.0
    records: list[ExtractedFrame] = []
    source_index = 0
    suffix = "jpg" if config.image_format.lower() in {"jpg", "jpeg"} else "png"
    params = [cv2.IMWRITE_JPEG_QUALITY, config.jpeg_quality] if suffix == "jpg" else []

    try:
        while True:
            if cancelled and cancelled():
                raise InterruptedError("Frame extraction cancelled.")
            ok, frame = capture.read()
            if not ok:
                break
            timestamp = source_index / source_fps
            if timestamp + 1e-9 >= next_sample_time:
                height, width = frame.shape[:2]
                target_size = _fit_size(width, height, config.max_width, config.max_height)
                if target_size != (width, height):
                    frame = cv2.resize(frame, target_size, interpolation=cv2.INTER_AREA)
                filename = f"frame_{len(records):06d}.{suffix}"
                destination = output_dir / filename
                if not cv2.imwrite(str(destination), frame, params):
                    raise FrameExtractionError(f"Could not write frame: {destination}")
                records.append(ExtractedFrame(
                    index=len(records),
                    source_frame=source_index,
                    timestamp_seconds=timestamp,
                    path=str(destination),
                    width=frame.shape[1],
                    height=frame.shape[0],
                ))
                next_sample_time += interval
            source_index += 1
            if progress:
                progress(source_index, total_frames)
    except OSError as exc:
        raise FrameExtractionError(f"Frame extraction failed: {exc}") from exc
    finally:
        capture.release()

    metadata = {
        "source_video": str(video_path),
        "source_fps": source_fps,
        "source_frame_count": total_frames,
        "config": asdict(config),
        "frames": [asdict(record) for record in records],
    }
    try:
        (output_dir / "frames.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    except OSError as exc:
        raise FrameExtractionError(f"Could not save extraction metadata: {exc}") from exc
    return records
