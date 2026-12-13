"""Project settings dialog for video, matching, timeline, and export controls."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
)


class ProjectSettingsDialog(QDialog):
    def __init__(self, settings: dict, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Project settings")
        self.setMinimumWidth(440)
        self.settings = settings
        root = QVBoxLayout(self)
        form = QFormLayout()

        video = settings.get("video_processing", {})
        self.sample_fps = self._double(video.get("sample_fps", 5.0), 0.1, 60.0, 1)
        self.max_width = self._spin(video.get("max_width", 1280), 320, 7680)
        self.max_height = self._spin(video.get("max_height", 720), 240, 4320)
        form.addRow("Frame sampling FPS", self.sample_fps)
        form.addRow("Maximum frame width", self.max_width)
        form.addRow("Maximum frame height", self.max_height)

        prep = settings.get("preprocessing", {})
        self.threshold_mode = QComboBox()
        self.threshold_mode.addItems(["otsu", "fixed", "adaptive"])
        self.threshold_mode.setCurrentText(str(prep.get("threshold_mode", "otsu")))
        self.fixed_threshold = self._spin(prep.get("fixed_threshold", 127), 0, 255)
        self.invert = QCheckBox("Invert foreground polarity")
        self.invert.setChecked(bool(prep.get("invert", False)))
        self.blur_kernel = self._spin(prep.get("blur_kernel", 3), 1, 31)
        self.morph_kernel = self._spin(prep.get("morph_kernel", 3), 1, 31)
        form.addRow("Threshold mode", self.threshold_mode)
        form.addRow("Fixed threshold", self.fixed_threshold)
        form.addRow("", self.invert)
        form.addRow("Blur kernel", self.blur_kernel)
        form.addRow("Morphology kernel", self.morph_kernel)

        matching = settings.get("matching", {})
        self.drawing_weight = self._double(matching.get("road_drawing_weight", 0.5), 0.01, 1, 2)
        self.density_weight = self._double(matching.get("road_density_weight", 0.25), 0.01, 1, 2)
        self.multiscale_weight = self._double(matching.get("multi_scale_weight", 0.15), 0, 1, 2)
        self.skeleton_weight = self._double(matching.get("skeleton_weight", 0.10), 0, 1, 2)
        self.optical_flow_weight = self._double(matching.get("optical_flow_weight", 0.10), 0, 1, 2)
        self.contour_tolerance = self._double(matching.get("contour_tolerance_px", 5.0), 1, 50, 1)
        self.max_edges = self._spin(matching.get("max_edges", 5000), 1, 200000)
        self.min_score = self._double(matching.get("min_score", 0.05), 0, 1, 2)
        self.temporal = self._double(matching.get("temporal_coherence", 0.7), 0, 1, 2)
        self.scene_cut = self._double(matching.get("scene_cut_threshold", 0.32), 0, 1, 2)
        self.reset_scene = QCheckBox("Reset temporal continuity at scene cuts")
        self.reset_scene.setChecked(bool(matching.get("reset_on_scene_cut", True)))
        viewport = matching.get("viewport_crop", (0.0, 0.0, 1.0, 1.0))
        self.crop_left = self._double(viewport[0], 0, 0.99, 3)
        self.crop_top = self._double(viewport[1], 0, 0.99, 3)
        self.crop_right = self._double(viewport[2], 0.01, 1, 3)
        self.crop_bottom = self._double(viewport[3], 0.01, 1, 3)
        self.rotation = self._double(matching.get("rotation_degrees", 0.0), -180, 180, 1)
        form.addRow("Road drawing weight", self.drawing_weight)
        form.addRow("Foreground density weight", self.density_weight)
        form.addRow("Multi-scale shape weight", self.multiscale_weight)
        form.addRow("Skeleton alignment weight", self.skeleton_weight)
        form.addRow("Optical-flow continuity weight", self.optical_flow_weight)
        form.addRow("Contour tolerance (px)", self.contour_tolerance)
        form.addRow("Maximum selected edges", self.max_edges)
        form.addRow("Minimum edge score", self.min_score)
        form.addRow("Temporal continuity", self.temporal)
        form.addRow("Scene-cut threshold", self.scene_cut)
        form.addRow("", self.reset_scene)
        form.addRow("Viewport crop left (0–1)", self.crop_left)
        form.addRow("Viewport crop top (0–1)", self.crop_top)
        form.addRow("Viewport crop right (0–1)", self.crop_right)
        form.addRow("Viewport crop bottom (0–1)", self.crop_bottom)
        form.addRow("Viewport rotation (degrees)", self.rotation)

        animation = settings.get("animation", {})
        self.output_fps = self._spin(animation.get("output_fps", 15), 1, 120)
        form.addRow("Output FPS", self.output_fps)

        effects = settings.get("effects", {})
        self.brightness = self._double(effects.get("brightness", 1.0), 0, 2, 2)
        self.contrast = self._double(effects.get("contrast", 1.0), 0, 2, 2)
        self.gamma = self._double(effects.get("gamma", 1.0), 0.1, 3, 2)
        self.invert_effect = QCheckBox("Invert final road image")
        self.invert_effect.setChecked(bool(effects.get("invert", False)))
        self.fade_in = self._double(effects.get("fade_in_seconds", 0.0), 0, 30, 1)
        self.fade_out = self._double(effects.get("fade_out_seconds", 0.0), 0, 30, 1)
        form.addRow("Brightness", self.brightness)
        form.addRow("Contrast", self.contrast)
        form.addRow("Gamma", self.gamma)
        form.addRow("", self.invert_effect)
        form.addRow("Fade in (seconds)", self.fade_in)
        form.addRow("Fade out (seconds)", self.fade_out)

        export = settings.get("export", {})
        self.output_width = self._spin(export.get("width", 1920), 320, 7680)
        self.output_height = self._spin(export.get("height", 1080), 240, 4320)
        self.quality = self._spin(export.get("quality", 18), 0, 51)
        self.gif_width = self._spin(export.get("gif_width", 960), 160, 3840)
        self.gif_height = self._spin(export.get("gif_height", 540), 120, 2160)
        self.background = QComboBox()
        self.background.addItems(["black", "white", "gray", "red", "blue", "green"])
        self.background.setCurrentText(str(export.get("background", "black")))
        form.addRow("MP4 background", self.background)
        form.addRow("MP4 / PNG width", self.output_width)
        form.addRow("MP4 / PNG height", self.output_height)
        form.addRow("H.264 quality (CRF)", self.quality)
        form.addRow("GIF width", self.gif_width)
        form.addRow("GIF height", self.gif_height)

        root.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    @staticmethod
    def _spin(value: int, minimum: int, maximum: int) -> QSpinBox:
        widget = QSpinBox()
        widget.setRange(minimum, maximum)
        widget.setValue(int(value))
        return widget

    @staticmethod
    def _double(value: float, minimum: float, maximum: float, decimals: int) -> QDoubleSpinBox:
        widget = QDoubleSpinBox()
        widget.setRange(minimum, maximum)
        widget.setDecimals(decimals)
        widget.setSingleStep(0.05 if decimals == 2 else 0.5)
        widget.setValue(float(value))
        return widget

    def values(self) -> dict:
        return {
            "video_processing": {
                "sample_fps": self.sample_fps.value(),
                "max_width": self.max_width.value(),
                "max_height": self.max_height.value(),
            },
            "preprocessing": {
                "threshold_mode": self.threshold_mode.currentText(),
                "fixed_threshold": self.fixed_threshold.value(),
                "invert": self.invert.isChecked(),
                "blur_kernel": self.blur_kernel.value(),
                "morph_kernel": self.morph_kernel.value(),
            },
            "matching": {
                "road_drawing_weight": self.drawing_weight.value(),
                "road_density_weight": self.density_weight.value(),
                "multi_scale_weight": self.multiscale_weight.value(),
                "skeleton_weight": self.skeleton_weight.value(),
                "optical_flow_weight": self.optical_flow_weight.value(),
                "contour_tolerance_px": self.contour_tolerance.value(),
                "max_edges": self.max_edges.value(),
                "min_score": self.min_score.value(),
                "temporal_coherence": self.temporal.value(),
                "scene_cut_threshold": self.scene_cut.value(),
                "reset_on_scene_cut": self.reset_scene.isChecked(),
                "viewport_crop": [self.crop_left.value(), self.crop_top.value(),
                                  self.crop_right.value(), self.crop_bottom.value()],
                "rotation_degrees": self.rotation.value(),
            },
            "animation": {"output_fps": self.output_fps.value()},
            "effects": {
                "brightness": self.brightness.value(),
                "contrast": self.contrast.value(),
                "gamma": self.gamma.value(),
                "invert": self.invert_effect.isChecked(),
                "fade_in_seconds": self.fade_in.value(),
                "fade_out_seconds": self.fade_out.value(),
            },
            "export": {
                "width": self.output_width.value(),
                "height": self.output_height.value(),
                "quality": self.quality.value(),
                "gif_width": self.gif_width.value(),
                "gif_height": self.gif_height.value(),
                "png_width": self.output_width.value(),
                "png_height": self.output_height.value(),
                "background": self.background.currentText(),
            },
        }
