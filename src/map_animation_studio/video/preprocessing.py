"""Classical computer-vision preprocessing for road-animation matching."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from map_animation_studio.core.cache import cache_key, read_cache_metadata, write_cache_metadata


@dataclass(frozen=True)
class PreprocessingConfig:
    threshold_mode: str = "otsu"
    fixed_threshold: int = 127
    adaptive_block_size: int = 31
    adaptive_constant: int = 7
    invert: bool = False
    blur_kernel: int = 3
    morph_kernel: int = 3


@dataclass
class ProcessedFrame:
    grayscale: np.ndarray
    mask: np.ndarray
    contours: np.ndarray
    distance: np.ndarray


def _odd_kernel(value: int, minimum: int = 1) -> int:
    value = max(minimum, int(value))
    return value if value % 2 else value + 1


def preprocess_frame(image: np.ndarray, config: PreprocessingConfig | None = None) -> ProcessedFrame:
    """Create grayscale, foreground mask, contour map and normalized distance map.

    Foreground is white. For dark-on-light source footage set invert=True.
    """
    config = config or PreprocessingConfig()
    if image is None or image.size == 0:
        raise ValueError("Input frame is empty")
    if image.ndim == 2:
        gray = image.copy()
    elif image.ndim == 3 and image.shape[2] in (3, 4):
        conversion = cv2.COLOR_BGRA2GRAY if image.shape[2] == 4 else cv2.COLOR_BGR2GRAY
        gray = cv2.cvtColor(image, conversion)
    else:
        raise ValueError("Input must be a grayscale, BGR, or BGRA image")

    blur_size = _odd_kernel(config.blur_kernel)
    if blur_size > 1:
        gray = cv2.GaussianBlur(gray, (blur_size, blur_size), 0)

    mode = config.threshold_mode.lower()
    if mode == "otsu":
        threshold_type = cv2.THRESH_BINARY_INV if config.invert else cv2.THRESH_BINARY
        _, mask = cv2.threshold(gray, 0, 255, threshold_type | cv2.THRESH_OTSU)
    elif mode == "fixed":
        threshold_type = cv2.THRESH_BINARY_INV if config.invert else cv2.THRESH_BINARY
        _, mask = cv2.threshold(gray, config.fixed_threshold, 255, threshold_type)
    elif mode == "adaptive":
        block_size = _odd_kernel(config.adaptive_block_size, 3)
        threshold_type = cv2.THRESH_BINARY_INV if config.invert else cv2.THRESH_BINARY
        mask = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, threshold_type,
            block_size, config.adaptive_constant,
        )
    else:
        raise ValueError("threshold_mode must be 'otsu', 'fixed', or 'adaptive'")

    morph_size = _odd_kernel(config.morph_kernel)
    if morph_size > 1:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (morph_size, morph_size))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours = np.zeros_like(mask)
    found, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if found:
        cv2.drawContours(contours, found, -1, 255, 1)

    # Distance to the nearest foreground pixel is useful for contour proximity.
    inverse = cv2.bitwise_not(mask)
    distance = cv2.distanceTransform(inverse, cv2.DIST_L2, 3)
    maximum = float(distance.max())
    if maximum > 0:
        distance = distance / maximum
    return ProcessedFrame(gray, mask, contours, distance.astype(np.float32))


def process_frame_file(
    source: Path,
    output_dir: Path,
    config: PreprocessingConfig | None = None,
) -> dict[str, str]:
    """Process one extracted frame and persist reproducible PNG intermediates."""
    source = source.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = source.stem
    paths = {
        "grayscale": output_dir / f"{stem}_gray.png",
        "mask": output_dir / f"{stem}_mask.png",
        "contours": output_dir / f"{stem}_contours.png",
        "distance": output_dir / f"{stem}_distance.png",
    }
    active_config = config or PreprocessingConfig()
    cache_path = output_dir / f"{stem}.cache.json"
    key = cache_key(source=source, settings=asdict(active_config))
    cached = read_cache_metadata(cache_path)
    if cached and cached.get("cache_key") == key and all(path.is_file() for path in paths.values()):
        return {name: str(path) for name, path in paths.items()}
    image = cv2.imread(str(source), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError(f"Could not read image: {source}")
    result = preprocess_frame(image, active_config)
    distance_image = np.clip(result.distance * 255.0, 0, 255).astype(np.uint8)
    arrays = {
        "grayscale": result.grayscale,
        "mask": result.mask,
        "contours": result.contours,
        "distance": distance_image,
    }
    for name, path in paths.items():
        if not cv2.imwrite(str(path), arrays[name]):
            raise OSError(f"Could not write processed image: {path}")
    write_cache_metadata(cache_path, {
        "cache_key": key,
        "source": source.name,
        "settings": asdict(active_config),
        "outputs": {name: path.name for name, path in paths.items()},
    })
    return {name: str(path) for name, path in paths.items()}
