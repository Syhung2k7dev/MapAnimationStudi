"""Geographic/control-point registration between map raster and target frames."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


class RegistrationError(Exception):
    """Raised when registration data is invalid or cannot be solved."""


@dataclass(frozen=True)
class ControlPoint:
    map_x: float
    map_y: float
    frame_x: float
    frame_y: float
    lat: float | None = None
    lon: float | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "ControlPoint":
        return cls(
            map_x=float(value["map_x"]),
            map_y=float(value["map_y"]),
            frame_x=float(value["frame_x"]),
            frame_y=float(value["frame_y"]),
            lat=float(value["lat"]) if value.get("lat") not in (None, "") else None,
            lon=float(value["lon"]) if value.get("lon") not in (None, "") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "map_x": self.map_x,
            "map_y": self.map_y,
            "frame_x": self.frame_x,
            "frame_y": self.frame_y,
            "lat": self.lat,
            "lon": self.lon,
        }


def _points(points: list[ControlPoint]) -> tuple[np.ndarray, np.ndarray]:
    src = np.array([[p.map_x, p.map_y] for p in points], dtype=np.float32)
    dst = np.array([[p.frame_x, p.frame_y] for p in points], dtype=np.float32)
    return src, dst


def compute_transform(points: list[ControlPoint], kind: str = "affine") -> dict[str, Any]:
    """Compute an image transform from map coordinates to frame coordinates."""
    if kind not in {"affine", "projective"}:
        raise RegistrationError("Transform kind must be 'affine' or 'projective'")
    minimum = 3 if kind == "affine" else 4
    if len(points) < minimum:
        raise RegistrationError(f"{kind.title()} transform requires at least {minimum} control points")
    src, dst = _points(points)
    if kind == "affine":
        matrix = cv2.getAffineTransform(src[:3], dst[:3])
        if matrix is None:
            raise RegistrationError("Could not compute affine transform")
        full = np.vstack([matrix, [0.0, 0.0, 1.0]]).astype(np.float64)
    else:
        matrix, _ = cv2.findHomography(src, dst, method=0)
        if matrix is None:
            raise RegistrationError("Could not compute projective transform")
        full = matrix.astype(np.float64)

    projected = cv2.perspectiveTransform(src.reshape(-1, 1, 2).astype(np.float64), full).reshape(-1, 2)
    errors = np.linalg.norm(projected - dst.astype(np.float64), axis=1)
    return {
        "kind": kind,
        "matrix": full.tolist(),
        "point_count": len(points),
        "mean_error_px": float(errors.mean()),
        "max_error_px": float(errors.max()),
        "errors_px": [float(v) for v in errors],
    }


def apply_registration_warp(
    image: np.ndarray,
    registration: dict[str, Any] | None,
    output_size: tuple[int, int] | None = None,
    interpolation: int = cv2.INTER_NEAREST,
) -> np.ndarray:
    """Warp an image using a stored registration matrix.

    The matrix maps map-image coordinates to frame coordinates. For rasterization
    we invert it so frame pixels sample the map raster.
    """
    if not registration or not isinstance(registration, dict):
        return image
    matrix_data = registration.get("matrix")
    kind = str(registration.get("kind", "affine"))
    if not matrix_data:
        return image
    matrix = np.array(matrix_data, dtype=np.float64)
    if matrix.shape != (3, 3):
        return image
    height, width = image.shape[:2]
    out_w, out_h = output_size or (width, height)
    try:
        inverse = np.linalg.inv(matrix)
    except np.linalg.LinAlgError as exc:
        raise RegistrationError(f"Registration matrix is not invertible: {exc}") from exc
    if kind == "affine":
        return cv2.warpAffine(
            image, inverse[:2, :], (out_w, out_h),
            flags=interpolation, borderMode=cv2.BORDER_CONSTANT, borderValue=0,
        )
    return cv2.warpPerspective(
        image, inverse, (out_w, out_h),
        flags=interpolation, borderMode=cv2.BORDER_CONSTANT, borderValue=0,
    )
