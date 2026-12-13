from pathlib import Path
import cv2


class VideoImportError(Exception):
    pass


def inspect_video(path: Path) -> dict[str, float | int | str]:
    path = path.expanduser().resolve()
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise VideoImportError(f"OpenCV could not open: {path}")
    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return {"path": str(path), "fps": fps, "frame_count": frame_count, "width": width, "height": height, "duration_seconds": frame_count / fps if fps > 0 else 0.0}
    finally:
        capture.release()
