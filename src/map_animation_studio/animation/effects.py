"""Non-destructive timeline effects shared by image exporters."""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageEnhance, ImageOps


@dataclass(frozen=True)
class EffectSettings:
    brightness: float = 1.0
    contrast: float = 1.0
    gamma: float = 1.0
    invert: bool = False
    fade_in_seconds: float = 0.0
    fade_out_seconds: float = 0.0

    def validate(self) -> None:
        if not 0 <= self.brightness <= 2:
            raise ValueError("brightness must be between 0 and 2")
        if not 0 <= self.contrast <= 2:
            raise ValueError("contrast must be between 0 and 2")
        if not 0.1 <= self.gamma <= 3:
            raise ValueError("gamma must be between 0.1 and 3")
        if self.fade_in_seconds < 0 or self.fade_out_seconds < 0:
            raise ValueError("fade durations cannot be negative")


def apply_image_effects(
    image: Image.Image,
    elapsed_seconds: float,
    total_duration: float,
    settings: EffectSettings | None = None,
) -> Image.Image:
    """Return an effected RGBA frame; the input image is never mutated."""
    settings = settings or EffectSettings()
    settings.validate()
    result = image.convert("RGBA")
    result = ImageEnhance.Brightness(result).enhance(settings.brightness)
    result = ImageEnhance.Contrast(result).enhance(settings.contrast)
    if settings.gamma != 1.0:
        rgb = result.convert("RGB")
        lookup = [min(255, round(((value / 255.0) ** (1.0 / settings.gamma)) * 255)) for value in range(256)]
        rgb = rgb.point(lookup * 3)
        alpha = result.getchannel("A")
        result = rgb.convert("RGBA")
        result.putalpha(alpha)
    if settings.invert:
        rgb = ImageOps.invert(result.convert("RGB"))
        alpha = result.getchannel("A")
        result = rgb.convert("RGBA")
        result.putalpha(alpha)

    fade = 1.0
    if settings.fade_in_seconds > 0:
        fade = min(fade, max(0.0, elapsed_seconds / settings.fade_in_seconds))
    if settings.fade_out_seconds > 0:
        remaining = max(0.0, total_duration - elapsed_seconds)
        fade = min(fade, max(0.0, remaining / settings.fade_out_seconds))
    if fade < 1.0:
        black = Image.new("RGBA", result.size, (0, 0, 0, 255))
        result = Image.blend(black, result, fade)
    return result
