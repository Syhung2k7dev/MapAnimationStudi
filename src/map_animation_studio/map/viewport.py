"""Shared normalized viewport crop and rotation for map/matcher alignment."""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from map_animation_studio.map.registration import apply_registration_warp


def validate_viewport(crop: tuple[float, float, float, float], rotation_degrees: float) -> None:
    if len(crop) != 4:
        raise ValueError("viewport_crop must contain left, top, right, bottom")
    left, top, right, bottom = (float(value) for value in crop)
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("Viewport crop must be normalized and have positive area")
    if not -180 <= float(rotation_degrees) <= 180:
        raise ValueError("rotation_degrees must be between -180 and 180")


def apply_viewport(
    image: np.ndarray,
    crop: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
    rotation_degrees: float = 0.0,
    interpolation: int = cv2.INTER_NEAREST,
    registration: dict[str, Any] | None = None,
) -> np.ndarray:
    """Crop a normalized rectangle, resize to canvas size, then rotate/warp in place."""
    validate_viewport(crop, rotation_degrees)
    if image is None or image.ndim != 2 or image.size == 0:
        raise ValueError("Viewport input must be a non-empty grayscale image")
    height, width = image.shape
    left, top, right, bottom = crop
    x0, x1 = round(left * width), round(right * width)
    y0, y1 = round(top * height), round(bottom * height)
    x0, y0 = max(0, min(width - 1, x0)), max(0, min(height - 1, y0))
    x1, y1 = max(x0 + 1, min(width, x1)), max(y0 + 1, min(height, y1))
    cropped = image[y0:y1, x0:x1]
    transformed = cv2.resize(cropped, (width, height), interpolation=interpolation)
    if abs(rotation_degrees) > 1e-6:
        matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), rotation_degrees, 1.0)
        transformed = cv2.warpAffine(
            transformed, matrix, (width, height),
            flags=interpolation, borderMode=cv2.BORDER_CONSTANT, borderValue=0,
        )
    if registration:
        transformed = apply_registration_warp(
            transformed, registration, output_size=(width, height), interpolation=interpolation
        )
    return transformed
