import json
import logging
import shutil
from pathlib import Path

import cv2

from PySide6.QtCore import Qt, QThread, QTimer, Slot
from PySide6.QtGui import QAction, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QInputDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressDialog,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from map_animation_studio.app.workers import JobWorker
from map_animation_studio.animation.effects import EffectSettings
from map_animation_studio.animation.timeline import TimelineSettings
from map_animation_studio.render.ffmpeg_encoder import encode_sequence
from map_animation_studio.render.image_exporter import (
    export_gif, export_png_sequence,
)
from map_animation_studio.core.cache import clear_directory_contents, directory_size_bytes, format_bytes, prune_directory
from map_animation_studio.core.config import CACHE_DIR, ensure_app_dirs
from map_animation_studio.core.recent_projects import add_recent_project, load_recent_projects
from map_animation_studio.map.osm_provider import (
    GeographicBounds,
    MapDataError,
    OSMDownloadConfig,
    download_road_graph,
    load_road_graph,
    save_road_graph,
)
from map_animation_studio.map.rasterizer import RasterConfig, rasterize_road_graph
from map_animation_studio.matching.edge_matcher import (
    MatchingConfig,
    MatchingError,
    match_road_graph_to_mask,
    save_match_result,
)
from map_animation_studio.matching.sequence import (
    SequenceMatchingConfig,
    match_frame_sequence,
)
from map_animation_studio.ui.map_canvas import MapCanvas
from map_animation_studio.ui.settings_dialog import ProjectSettingsDialog
from map_animation_studio.project.validation import inspect_project
from map_animation_studio.project.manager import (
    ProjectError,
    create_project,
    load_project,
    save_project,
)
from map_animation_studio.video.importer import VideoImportError, inspect_video
from map_animation_studio.video.frame_extractor import FrameExtractionConfig, extract_frames
from map_animation_studio.video.preprocessing import PreprocessingConfig, process_frame_file

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_app_dirs()
        self.project_folder: Path | None = None
        self.project_data: dict | None = None
        self.road_graph = None
        self._job_thread = None
        self._job_worker = None
        self._job_dialog = None
        self._job_callback = None
        self.preview_paths: list[Path] = []
        self.preview_timer = QTimer(self)
        self.preview_timer.timeout.connect(self._advance_preview)
        self.preview_fps = 5.0
        self.setWindowTitle("Map Animation Studio")
        screen = self.screen().availableGeometry() if self.screen() else None
        width = min(1366, screen.width() - 80) if screen else 1200
        height = min(860, screen.height() - 80) if screen else 760
        self.resize(max(960, width), max(640, height))
        self._build_ui()
        self._build_menu()

    def _build_ui(self) -> None:
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        heading = QLabel("Map Animation Studio")
        heading.setStyleSheet("font-size: 28px; font-weight: 700;")
        subtitle = QLabel("Turn video into animation drawn from real-world road networks.")
        subtitle.setStyleSheet("color: #8b95a5; font-size: 13px;")
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        action_items = (
            ("New project", self.new_project),
            ("Open project", self.open_project),
            ("Import video", self.import_video),
            ("Relink source video", self.relink_source_video),
            ("Project settings", self.edit_project_settings),
            ("Registration", self.edit_registration),
            ("Check integrity", self.check_project_integrity),
            ("Extract frames", self.extract_video_frames),
            ("Preprocess", self.preprocess_video_frames),
            ("Download OSM", self.download_graph),
            ("Load graph", self.load_graph),
            ("Build preview", self.build_map_preview),
            ("Match mask", self.match_target_mask),
            ("Match sequence", self.match_frame_sequence),
            ("Export MP4", self.export_mp4),
            ("Export GIF", self.export_gif),
            ("Export PNG", self.export_png_sequence),
            ("Clear cache", self.clear_cache),
            ("Prune cache", self.prune_cache),
        )
        actions_row1 = QHBoxLayout()
        actions_row2 = QHBoxLayout()
        for index, (title, callback) in enumerate(action_items):
            button = QPushButton(title)
            button.setMinimumHeight(30)
            button.setStyleSheet("padding: 3px 6px; font-size: 12px;")
            button.clicked.connect(callback)
            (actions_row1 if index < 10 else actions_row2).addWidget(button)
        layout.addLayout(actions_row1)
        layout.addLayout(actions_row2)

        self.project_label = QLabel("No project open")
        self.project_label.setStyleSheet(
            "padding: 14px; background: #202631; border-radius: 8px; font-size: 14px;"
        )
        self.video_label = QLabel("Import a video to inspect its properties.")
        self.video_label.setWordWrap(True)
        self.video_label.setStyleSheet(
            "padding: 14px; background: #202631; border-radius: 8px; color: #c3cad5;"
        )
        self.map_label = MapCanvas(self)
        self.map_label.setText("Load a saved OSM GraphML file to create a road raster preview.")
        self.map_label.setStyleSheet(
            "background: #151a22; border: 1px solid #303846; border-radius: 8px;"
        )

        layout.addWidget(self.project_label)
        layout.addWidget(self.video_label)
        preview_controls = QHBoxLayout()
        preview_controls2 = QHBoxLayout()
        self.preview_button = QPushButton("Play")
        self.preview_button.setEnabled(False)
        self.preview_button.clicked.connect(self.toggle_preview)
        self.timeline_slider = QSlider(Qt.Orientation.Horizontal)
        self.timeline_slider.setEnabled(False)
        self.timeline_slider.valueChanged.connect(self._show_preview_frame)
        self.timeline_label = QLabel("No matched sequence")
        self.clip_start_spin = QSpinBox()
        self.clip_start_spin.setPrefix("In: ")
        self.clip_start_spin.setRange(0, 0)
        self.clip_end_spin = QSpinBox()
        self.clip_end_spin.setPrefix("Out: ")
        self.clip_end_spin.setRange(0, 0)
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setPrefix("Speed: ")
        self.speed_spin.setSuffix("x")
        self.speed_spin.setRange(0.1, 8.0)
        self.speed_spin.setSingleStep(0.1)
        self.speed_spin.setValue(1.0)
        self.speed_spin.valueChanged.connect(self._sync_preview_timer)
        self.loop_checkbox = QCheckBox("Loop")
        self.loop_checkbox.setChecked(True)
        self.fit_view_button = QPushButton("Fit view")
        self.fit_view_button.clicked.connect(self.map_label.fit_to_view)
        self.select_crop_button = QPushButton("Select crop")
        self.select_crop_button.setCheckable(True)
        self.select_crop_button.clicked.connect(self._toggle_crop_selection)
        self.clear_crop_button = QPushButton("Clear crop")
        self.clear_crop_button.clicked.connect(self._clear_crop_selection)
        for w in (self.preview_button, self.clip_start_spin, self.clip_end_spin, self.speed_spin, self.loop_checkbox, self.select_crop_button, self.clear_crop_button, self.fit_view_button):
            w.setMinimumHeight(28)
        preview_controls.addWidget(self.preview_button)
        preview_controls.addWidget(self.timeline_slider, 1)
        preview_controls.addWidget(self.timeline_label)
        preview_controls2.addWidget(self.clip_start_spin)
        preview_controls2.addWidget(self.clip_end_spin)
        preview_controls2.addWidget(self.speed_spin)
        preview_controls2.addWidget(self.loop_checkbox)
        preview_controls2.addWidget(self.select_crop_button)
        preview_controls2.addWidget(self.clear_crop_button)
        preview_controls2.addWidget(self.fit_view_button)
        preview_controls2.addStretch(1)
        layout.addLayout(preview_controls)
        layout.addLayout(preview_controls2)
        layout.addWidget(self.map_label, 1)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(central)
        self.setCentralWidget(scroll)
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready")

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for title, callback in (
            ("New project", self.new_project),
            ("Open project", self.open_project),
            ("Import video", self.import_video),
            ("Project settings", self.edit_project_settings),
            ("Registration", self.edit_registration),
            ("Extract frames", self.extract_video_frames),
            ("Preprocess frames", self.preprocess_video_frames),
            ("Download road graph", self.download_graph),
            ("Load road graph", self.load_graph),
            ("Build map preview", self.build_map_preview),
            ("Match target mask", self.match_target_mask),
            ("Match frame sequence", self.match_frame_sequence),
            ("Export MP4", self.export_mp4),
            ("Export GIF", self.export_gif),
            ("Export PNG sequence", self.export_png_sequence),
            ("Clear cache", self.clear_cache),
            ("Prune cache", self.prune_cache),
        ):
            action = QAction(title, self)
            action.triggered.connect(callback)
            file_menu.addAction(action)
        self.recent_projects_menu = file_menu.addMenu("Recent projects")
        self._refresh_recent_projects_menu()

    def _refresh_recent_projects_menu(self) -> None:
        self.recent_projects_menu.clear()
        projects = load_recent_projects()
        if not projects:
            action = QAction("No recent projects", self)
            action.setEnabled(False)
            self.recent_projects_menu.addAction(action)
            return
        for folder in projects:
            action = QAction(f"{folder.name} — {folder}", self)
            action.triggered.connect(
                lambda checked=False, value=str(folder): self._open_recent_project(Path(value))
            )
            self.recent_projects_menu.addAction(action)

    def _open_recent_project(self, folder: Path) -> None:
        try:
            self.project_data = load_project(folder)
            recovered = bool(self.project_data.pop("_recovered_from_backup", False))
            self.project_folder = folder.resolve()
            self.road_graph = None
            self._clear_preview()
            graph_file = self.project_data.get("map", {}).get("graph_file")
            if graph_file:
                candidate = Path(graph_file)
                if not candidate.is_absolute():
                    candidate = self.project_folder / candidate
                if candidate.is_file():
                    self.road_graph = load_road_graph(candidate)
            add_recent_project(self.project_folder)
            self._refresh_project()
            self._refresh_recent_projects_menu()
            if recovered:
                QMessageBox.warning(
                    self, "Project recovered",
                    "The main project manifest was unreadable. The last valid backup was restored.",
                )
            self.statusBar().showMessage("Recent project opened")
        except (ProjectError, MapDataError) as exc:
            QMessageBox.critical(self, "Could not open recent project", str(exc))

    def new_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder")
        if not folder:
            return
        try:
            self.project_data = create_project(Path(folder), Path(folder).name)
            self.project_folder = Path(folder)
            add_recent_project(self.project_folder)
            self._refresh_recent_projects_menu()
            self.road_graph = None
            self._clear_preview()
            self._refresh_project()
            self.statusBar().showMessage("Project created")
        except ProjectError as exc:
            QMessageBox.critical(self, "Project error", str(exc))

    def open_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select folder containing project.json")
        if not folder:
            return
        try:
            self.project_data = load_project(Path(folder))
            recovered = bool(self.project_data.pop("_recovered_from_backup", False))
            self.project_folder = Path(folder)
            add_recent_project(self.project_folder)
            self._refresh_recent_projects_menu()
            self.road_graph = None
            self._clear_preview()
            self._refresh_project()
            if recovered:
                QMessageBox.warning(
                    self, "Project recovered",
                    "The main project manifest was unreadable. The last valid backup was restored.",
                )
            graph_file = self.project_data.get("map", {}).get("graph_file")
            if graph_file:
                candidate = Path(graph_file)
                if not candidate.is_absolute():
                    candidate = self.project_folder / candidate
                if candidate.is_file():
                    self.road_graph = load_road_graph(candidate)
            self.statusBar().showMessage("Project opened")
        except (ProjectError, MapDataError) as exc:
            QMessageBox.critical(self, "Project error", str(exc))



    def check_project_integrity(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        report = inspect_project(self.project_folder, self.project_data)
        lines = []
        for item in report["checks"]:
            status = item["status"].replace("_", " ").upper()
            count = f" · {item['count']:,} items" if "count" in item else ""
            lines.append(f"{item['name']}: {status}{count}")
        message = "\n".join(lines)
        if report["ready"]:
            QMessageBox.information(self, "Project integrity", "All project stages have their expected files.\n\n" + message)
        elif report["blocking_issues"]:
            QMessageBox.warning(self, "Project integrity", "Some referenced files are missing or invalid.\n\n" + message)
        else:
            QMessageBox.information(self, "Project integrity", "Project is valid but some workflow stages are not complete yet.\n\n" + message)

    def edit_project_settings(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        dialog = ProjectSettingsDialog(self.project_data, self)
        if dialog.exec() != 1:
            return
        values = dialog.values()
        for key, value in values.items():
            self.project_data[key] = value
        try:
            save_project(self.project_folder, self.project_data)
            self.statusBar().showMessage("Project settings saved")
        except ProjectError as exc:
            QMessageBox.critical(self, "Settings error", str(exc))

    def edit_registration(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        from map_animation_studio.ui.registration_dialog import RegistrationDialog

        dialog = RegistrationDialog(self.project_data.get("registration"), self)
        if dialog.exec() != 1:
            return
        self.project_data["registration"] = dialog.value()
        try:
            save_project(self.project_folder, self.project_data)
            reg = self.project_data["registration"]
            if reg.get("matrix"):
                self.statusBar().showMessage(
                    f"Registration saved ({reg.get('kind')}, mean error {reg.get('mean_error_px'):.3f}px). Rebuild preview/match to apply."
                )
            else:
                self.statusBar().showMessage("Registration cleared.")
        except ProjectError as exc:
            QMessageBox.critical(self, "Registration error", str(exc))


    def _project_asset_path(self, value: str | Path | None) -> Path | None:
        if not value:
            return None
        path = Path(value).expanduser()
        if not path.is_absolute() and self.project_folder is not None:
            path = self.project_folder / path
        return path.resolve()

    def relink_source_video(self) -> None:
        if self.project_folder is None or self.project_data is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Relink source video", "",
            "Video files (*.mp4 *.mov *.mkv *.avi *.webm);;All files (*.*)",
        )
        if not filename:
            return
        try:
            source_path = Path(filename).expanduser().resolve()
            info = inspect_video(source_path)
            destination = self.project_folder / "source" / source_path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source_path != destination.resolve():
                shutil.copy2(source_path, destination)
            self.project_data["source_video"] = str(destination.relative_to(self.project_folder))
            from map_animation_studio.core.cache import file_fingerprint
            self.project_data["source_video_sha256"] = file_fingerprint(destination)
            self.project_data["video"] = {
                key: info[key] for key in ("fps", "width", "height", "duration_seconds")
            }
            save_project(self.project_folder, self.project_data)
            self._refresh_project()
            self.statusBar().showMessage("Source video relinked and copied into project")
        except (VideoImportError, OSError, ProjectError) as exc:
            QMessageBox.critical(self, "Relink failed", str(exc))

    def import_video(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Import video", "",
            "Video files (*.mp4 *.mov *.mkv *.avi *.webm);;All files (*.*)",
        )
        if not filename:
            return
        try:
            source_path = Path(filename).expanduser().resolve()
            info = inspect_video(source_path)
            project_source = self.project_folder / "source" / source_path.name
            project_source.parent.mkdir(parents=True, exist_ok=True)
            if source_path != project_source.resolve():
                shutil.copy2(source_path, project_source)
            self.project_data["source_video"] = str(project_source.relative_to(self.project_folder))
            from map_animation_studio.core.cache import file_fingerprint
            self.project_data["source_video_sha256"] = file_fingerprint(project_source)
            self.project_data["video"] = {
                key: info[key] for key in ("fps", "width", "height", "duration_seconds")
            }
            save_project(self.project_folder, self.project_data)
            self.video_label.setText(
                f"{source_path.name}\n{info['width']} × {info['height']} · "
                f"{info['fps']:.3f} FPS · {info['duration_seconds']:.2f} seconds · "
                f"{info['frame_count']} frames · copied into project"
            )
            self.statusBar().showMessage("Video copied into project and metadata saved")
        except (VideoImportError, OSError, ProjectError) as exc:
            logger.exception("Video import failed")
            QMessageBox.critical(self, "Video import error", str(exc))


    def _start_background_job(self, title: str, operation, on_complete) -> None:
        if self._job_thread is not None:
            QMessageBox.information(self, "Job running", "Wait for the current operation to finish.")
            return
        thread = QThread(self)
        worker = JobWorker(operation)
        worker.moveToThread(thread)
        dialog = QProgressDialog(title, None, 0, 0, self)
        dialog.setWindowTitle("Processing")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setCancelButton("Cancel")
        dialog.canceled.connect(self._cancel_background_job)
        dialog.setMinimumDuration(0)
        self._job_callback = on_complete
        worker.progress.connect(self._on_job_progress)
        worker.completed.connect(self._on_job_completed)
        worker.failed.connect(self._on_job_failed)
        worker.cancelled.connect(self._on_job_cancelled)
        worker.finished.connect(dialog.close)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._clear_background_job)
        self._job_thread = thread
        self._job_worker = worker
        self._job_dialog = dialog
        thread.started.connect(worker.run)
        dialog.show()
        thread.start()

    @Slot(int, int)
    def _on_job_progress(self, current: int, total: int) -> None:
        if self._job_dialog is None:
            return
        maximum = max(1, total)
        self._job_dialog.setRange(0, maximum)
        self._job_dialog.setValue(min(current, maximum))

    @Slot(object)
    def _on_job_completed(self, result) -> None:
        callback = self._job_callback
        if callback is not None:
            callback(result)

    @Slot()
    def _cancel_background_job(self) -> None:
        if self._job_worker is not None:
            self._job_worker.cancel()
            if self._job_dialog is not None:
                self._job_dialog.setLabelText("Cancelling safely…")
                self._job_dialog.setCancelButton(None)

    @Slot()
    def _on_job_cancelled(self) -> None:
        self.statusBar().showMessage("Operation cancelled · completed cache/output files were retained where possible")

    @Slot(str)
    def _on_job_failed(self, message: str) -> None:
        QMessageBox.critical(self, "Background job failed", message)

    def _clear_background_job(self) -> None:
        self._job_thread = None
        self._job_worker = None
        self._job_dialog = None
        self._job_callback = None

    def extract_video_frames(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        source_value = self.project_data.get("source_video")
        source = self._project_asset_path(source_value) if source_value else None
        if source is None or not source.is_file():
            QMessageBox.information(self, "Import a video", "Import a valid source video first.")
            return
        destination = self.project_folder / "frames" / "source"
        video_settings = self.project_data.get("video_processing", {})
        config = FrameExtractionConfig(
            sample_fps=float(video_settings.get("sample_fps", 5.0)),
            max_width=int(video_settings.get("max_width", 1280)),
            max_height=int(video_settings.get("max_height", 720)),
        )

        def operation(progress):
            return extract_frames(
                source, destination, config, progress=progress,
                cancelled=progress.is_cancelled,
            )

        def completed(frames):
            QMessageBox.information(
                self, "Frame extraction complete",
                f"Extracted {len(frames):,} frames to {destination}",
            )
            self.statusBar().showMessage(f"Extracted {len(frames):,} video frames")

        self._start_background_job("Extracting video frames…", operation, completed)

    def preprocess_video_frames(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        source_dir = self.project_folder / "frames" / "source"
        if not source_dir.is_dir():
            QMessageBox.information(
                self, "Extract frames first", "Extract video frames before preprocessing."
            )
            return
        frame_paths = sorted(
            path for path in source_dir.iterdir()
            if path.suffix.lower() in {".png", ".jpg", ".jpeg"}
        )
        if not frame_paths:
            QMessageBox.information(self, "No frames", "No extracted frame images were found.")
            return
        destination = self.project_folder / "frames" / "processed"
        prep_settings = self.project_data.get("preprocessing", {})
        preprocessing_config = PreprocessingConfig(
            threshold_mode=str(prep_settings.get("threshold_mode", "otsu")),
            fixed_threshold=int(prep_settings.get("fixed_threshold", 127)),
            invert=bool(prep_settings.get("invert", False)),
            blur_kernel=int(prep_settings.get("blur_kernel", 3)),
            morph_kernel=int(prep_settings.get("morph_kernel", 3)),
        )

        def operation(progress):
            results = []
            total = len(frame_paths)
            for index, frame_path in enumerate(frame_paths, start=1):
                if progress.is_cancelled():
                    raise InterruptedError("Frame preprocessing cancelled; completed cache files are retained.")
                results.append(process_frame_file(frame_path, destination, preprocessing_config))
                progress(index, total)
            return results

        def completed(results):
            QMessageBox.information(
                self, "Preprocessing complete",
                f"Processed {len(results):,} frames to {destination}",
            )
            self.statusBar().showMessage(f"Preprocessed {len(results):,} frames")

        self._start_background_job("Preprocessing video frames…", operation, completed)


    def download_graph(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        coordinates, accepted = QInputDialog.getText(
            self,
            "OpenStreetMap area",
            "Enter bounding box as north,south,east,west (WGS84 degrees):",
            text="",
        )
        if not accepted:
            return
        try:
            values = [float(value.strip()) for value in coordinates.split(",")]
            if len(values) != 4:
                raise ValueError("Enter exactly four values: north,south,east,west")
            bounds = GeographicBounds(
                north=values[0], south=values[1], east=values[2], west=values[3]
            )
            bounds.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid map bounds", str(exc))
            return
        network_type, accepted = QInputDialog.getItem(
            self, "Road network type", "Select roads to download:",
            ["drive", "walk", "bike", "all", "drive_service"], 0, False,
        )
        if not accepted:
            return
        config = OSMDownloadConfig(network_type=network_type, timeout_seconds=60)
        output = self.project_folder / "map" / "roads.graphml"

        def operation(progress):
            import subprocess
            import sys
            import os

            progress(0, 1)
            script = r"""
import json, sys
from pathlib import Path
from map_animation_studio.map.osm_provider import GeographicBounds, OSMDownloadConfig, download_road_graph, save_road_graph
args = json.loads(sys.argv[1])
bounds = GeographicBounds(**args['bounds'])
config = OSMDownloadConfig(**args['config'])
graph = download_road_graph(bounds, config)
metadata = save_road_graph(graph, Path(args['output']), bounds, config)
print(json.dumps({'nodes': metadata.get('nodes'), 'edges': metadata.get('edges')}))
"""
            payload = {
                "bounds": {"north": bounds.north, "south": bounds.south, "east": bounds.east, "west": bounds.west},
                "config": {
                    "network_type": config.network_type,
                    "simplify": config.simplify,
                    "retain_all": config.retain_all,
                    "truncate_by_edge": config.truncate_by_edge,
                    "timeout_seconds": config.timeout_seconds,
                },
                "output": str(output),
            }
            env = dict(os.environ)
            src_path = str(Path(__file__).resolve().parents[2])
            env["PYTHONPATH"] = src_path + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
            proc = subprocess.Popen(
                [sys.executable, "-c", script, json.dumps(payload)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
            )
            try:
                while True:
                    try:
                        out, err = proc.communicate(timeout=1)
                        break
                    except subprocess.TimeoutExpired:
                        if progress.is_cancelled():
                            proc.kill()
                            proc.communicate()
                            raise InterruptedError("OSM download cancelled.")
                        continue
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.communicate()
            if proc.returncode != 0:
                raise MapDataError((err or out or "OSM download failed").strip()[-2000:])
            graph = load_road_graph(output)
            metadata = json.loads(output.with_suffix(".metadata.json").read_text(encoding="utf-8"))
            progress(1, 1)
            return graph, metadata

        def completed(result):
            graph, metadata = result
            self.road_graph = graph
            self.project_data.setdefault("map", {})["graph_file"] = str(
                output.relative_to(self.project_folder)
            )
            self.project_data["map"]["bounds"] = {
                "north": bounds.north, "south": bounds.south,
                "east": bounds.east, "west": bounds.west,
            }
            save_project(self.project_folder, self.project_data)
            self.map_label.setPixmap(QPixmap())
            self.map_label.setText(
                f"OSM road graph downloaded\n{metadata.get('nodes', graph.number_of_nodes()):,} nodes - "
                f"{metadata.get('edges', graph.number_of_edges()):,} directed edges\n{output}"
            )
            self.statusBar().showMessage("OpenStreetMap road graph downloaded and saved")

        self._start_background_job("Downloading OpenStreetMap road graph (timeout 60s/request).", operation, completed)

    def load_graph(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Load OpenStreetMap graph", str(self.project_folder / "map"),
            "Road graph files (*.graphml *.osm *.xml *.pbf *.geojson *.json);;GraphML files (*.graphml);;OSM XML files (*.osm *.xml);;GeoJSON files (*.geojson *.json);;OSM PBF files (*.pbf);;All files (*.*)",
        )
        if not filename:
            return
        graph_path = Path(filename).expanduser().resolve()
        project_folder = self.project_folder
        cached_graphml = project_folder / "map" / (graph_path.stem + ".graphml")

        def operation(progress):
            import subprocess
            import sys
            import os
            import pickle
            import tempfile

            progress(0, 1)
            script = r"""
import json, sys, pickle
from pathlib import Path
from map_animation_studio.map.osm_provider import load_road_graph
src = Path(sys.argv[1])
out = Path(sys.argv[2])
pickle_out = Path(sys.argv[3])
graph = load_road_graph(src)
# if source is not already graphml, save a graphml cache for faster reload
if src.suffix.lower() != '.graphml':
    import osmnx as ox
    out.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(graph, filepath=out)
    result_path = str(out)
else:
    result_path = str(src)
with pickle_out.open('wb') as f:
    pickle.dump(graph, f, protocol=pickle.HIGHEST_PROTOCOL)
print(json.dumps({'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(), 'graph_path': result_path, 'pickle_path': str(pickle_out)}))
"""
            env = dict(os.environ)
            src_path = str(Path(__file__).resolve().parents[2])
            env["PYTHONPATH"] = src_path + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
            fd, pickle_path = tempfile.mkstemp(suffix=".pkl")
            os.close(fd)
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-c", script, str(graph_path), str(cached_graphml), pickle_path],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                )
                try:
                    while True:
                        try:
                            out, err = proc.communicate(timeout=1)
                            break
                        except subprocess.TimeoutExpired:
                            if progress.is_cancelled():
                                proc.kill()
                                proc.communicate()
                                raise InterruptedError("Graph loading cancelled.")
                            continue
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                if proc.returncode != 0:
                    raise MapDataError((err or out or "Graph load failed").strip()[-2000:])
                result = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
                result_graph_path = Path(result.get("graph_path", str(graph_path)))
                pkl = Path(result.get("pickle_path", pickle_path))
                with pkl.open("rb") as f:
                    graph = pickle.load(f)
            finally:
                try:
                    os.remove(pickle_path)
                except OSError:
                    pass
            progress(1, 1)
            return graph, result_graph_path

        def completed(result):
            graph, actual_path = result
            self.road_graph = graph
            try:
                stored_path = actual_path.relative_to(project_folder.resolve())
                self.project_data.setdefault("map", {})["graph_file"] = str(stored_path)
            except ValueError:
                self.project_data.setdefault("map", {})["graph_file"] = str(actual_path)
            save_project(project_folder, self.project_data)
            self.map_label.setPixmap(QPixmap())
            self.map_label.setText(
                f"Road graph loaded\n{graph.number_of_nodes():,} nodes - "
                f"{graph.number_of_edges():,} directed edges\n{actual_path}"
            )
            self.statusBar().showMessage("Road graph loaded and linked to project")

        self._start_background_job("Loading road graph (can cancel).", operation, completed)

    def build_map_preview(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        if self.road_graph is None:
            QMessageBox.information(self, "Load a road graph", "Load a road graph first.")
            return
        graph = self.road_graph
        output = self.project_folder / "map" / "roads_preview.png"

        def operation(progress):
            progress(0, 1)
            metadata = rasterize_road_graph(
                graph, output, RasterConfig(
                    width=1280, height=720, line_thickness=1,
                    viewport_crop=tuple(self.project_data.get("matching", {}).get(
                        "viewport_crop", (0.0, 0.0, 1.0, 1.0)
                    )),
                    rotation_degrees=float(self.project_data.get("matching", {}).get(
                        "rotation_degrees", 0.0
                    )),
                    registration=self.project_data.get("registration"),
                )
            )
            progress(1, 1)
            return metadata

        def completed(metadata):
            pixmap = QPixmap(str(output))
            if pixmap.isNull():
                QMessageBox.critical(
                    self, "Map preview error",
                    "The raster was created but Qt could not display it.",
                )
                return
            self.map_label.setPixmap(pixmap)
            self.map_label.setToolTip(
                f"{metadata['edge_count']:,} edges · CRS {metadata['crs']}"
            )
            self.statusBar().showMessage(
                f"Map preview created · {metadata['edge_count']:,} edges"
            )

        self._start_background_job("Building road map preview…", operation, completed)

    def match_target_mask(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        if self.road_graph is None:
            QMessageBox.information(self, "Load a road graph", "Load a GraphML road graph first.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Choose preprocessed target mask", str(self.project_folder / "frames"),
            "Image files (*.png *.jpg *.jpeg *.bmp);;All files (*.*)",
        )
        if not filename:
            return
        graph = self.road_graph
        matching_settings = dict(self.project_data.get("matching", {}))
        output = self.project_folder / "matching" / f"{Path(filename).stem}_matched.png"
        config = MatchingConfig(
            road_drawing_weight=float(matching_settings.get("road_drawing_weight", 0.5)),
            road_density_weight=float(matching_settings.get("road_density_weight", 0.5)),
            contour_tolerance_px=float(matching_settings.get("contour_tolerance_px", 5.0)),
            max_edges=int(matching_settings.get("max_edges", 5000)),
            min_score=float(matching_settings.get("min_score", 0.05)),
            temporal_coherence=float(matching_settings.get("temporal_coherence", 0.7)),
            viewport_crop=tuple(matching_settings.get("viewport_crop", (0.0, 0.0, 1.0, 1.0))),
            rotation_degrees=float(matching_settings.get("rotation_degrees", 0.0)),
            multi_scale_weight=float(matching_settings.get("multi_scale_weight", 0.15)),
            skeleton_weight=float(matching_settings.get("skeleton_weight", 0.10)),
            optical_flow_weight=float(matching_settings.get("optical_flow_weight", 0.10)),
            registration=self.project_data.get("registration"),
            connectivity_weight=float(matching_settings.get("connectivity_weight", 0.08)),
            highway_priority_weight=float(matching_settings.get("highway_priority_weight", 0.05)),
            preferred_highways=tuple(matching_settings.get("preferred_highways", []) or []),
        )

        def operation(progress):
            progress(0, 1)
            target_mask = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
            if target_mask is None:
                raise MatchingError(f"Could not read target mask: {filename}")
            result = match_road_graph_to_mask(graph, target_mask, config=config)
            metadata = save_match_result(result, output)
            progress(1, 1)
            return metadata

        def completed(metadata):
            self.map_label.setPixmap(QPixmap(str(output)))
            self.map_label.setToolTip(
                f"{metadata['selected_edges']:,} selected / "
                f"{metadata['candidate_edges']:,} candidate edges"
            )
            self.statusBar().showMessage(
                f"Hybrid match saved · {metadata['selected_edges']:,} roads selected"
            )

        self._start_background_job("Matching road graph to target mask…", operation, completed)



    def match_frame_sequence(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        if self.road_graph is None:
            QMessageBox.information(self, "Load a road graph", "Load a road graph first.")
            return
        processed_dir = self.project_folder / "frames" / "processed"
        if not processed_dir.is_dir() or not list(processed_dir.glob("*_mask.png")):
            QMessageBox.information(
                self, "Preprocess frames first",
                "Extract and preprocess the video before sequence matching.",
            )
            return
        matching_settings = self.project_data.get("matching", {})
        matching_config = MatchingConfig(
            road_drawing_weight=float(matching_settings.get("road_drawing_weight", 0.5)),
            road_density_weight=float(matching_settings.get("road_density_weight", 0.5)),
            contour_tolerance_px=float(matching_settings.get("contour_tolerance_px", 5.0)),
            max_edges=int(matching_settings.get("max_edges", 5000)),
            min_score=float(matching_settings.get("min_score", 0.05)),
            temporal_coherence=float(matching_settings.get("temporal_coherence", 0.7)),
            viewport_crop=tuple(matching_settings.get("viewport_crop", (0.0, 0.0, 1.0, 1.0))),
            rotation_degrees=float(matching_settings.get("rotation_degrees", 0.0)),
            multi_scale_weight=float(matching_settings.get("multi_scale_weight", 0.15)),
            skeleton_weight=float(matching_settings.get("skeleton_weight", 0.10)),
            optical_flow_weight=float(matching_settings.get("optical_flow_weight", 0.10)),
            registration=self.project_data.get("registration"),
            connectivity_weight=float(matching_settings.get("connectivity_weight", 0.08)),
            highway_priority_weight=float(matching_settings.get("highway_priority_weight", 0.05)),
            preferred_highways=tuple(matching_settings.get("preferred_highways", []) or []),
        )
        sequence_config = SequenceMatchingConfig(
            matching=matching_config,
            scene_cut_threshold=float(matching_settings.get("scene_cut_threshold", 0.32)),
            reset_on_scene_cut=bool(matching_settings.get("reset_on_scene_cut", True)),
        )
        graph = self.road_graph
        output_dir = self.project_folder / "matching" / "sequence"

        def operation(progress):
            return match_frame_sequence(
                graph, processed_dir, output_dir, sequence_config, progress=progress,
                cancelled=progress.is_cancelled,
            )

        def completed(summary):
            self._load_sequence_preview(Path(summary.manifest_path))
            self.statusBar().showMessage(
                f"Sequence matching complete · {summary.frame_count:,} frames"
            )
            QMessageBox.information(
                self, "Sequence matching complete",
                f"Matched {summary.frame_count:,} frames.\n"
                f"Results: {summary.output_dir}\nManifest: {summary.manifest_path}",
            )

        self._start_background_job("Matching video frame sequence…", operation, completed)

    def _clear_preview(self) -> None:
        self.preview_timer.stop()
        self.preview_paths = []
        self.preview_button.setEnabled(False)
        self.preview_button.setText("Play preview")
        self.timeline_slider.setEnabled(False)
        self.timeline_slider.setRange(0, 0)
        self.timeline_label.setText("No matched sequence")

    def _load_sequence_preview(self, manifest_path: Path) -> None:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            records = manifest.get("frames", [])
            paths = [
                manifest_path.parent / record["output_image"]
                for record in records
                if record.get("output_image")
            ]
            if not paths or any(not path.is_file() for path in paths):
                raise ValueError("One or more matched preview images are missing; check project integrity before previewing.")
            self.preview_paths = paths
            self.preview_fps = max(0.1, float(manifest.get("input_fps", 5.0)))
            self.timeline_slider.blockSignals(True)
            self.timeline_slider.setRange(0, len(paths) - 1)
            self.clip_start_spin.setRange(0, len(paths) - 1)
            self.clip_end_spin.setRange(0, len(paths) - 1)
            self.clip_start_spin.setValue(0)
            self.clip_end_spin.setValue(len(paths) - 1)
            self.timeline_slider.setValue(0)
            self.timeline_slider.blockSignals(False)
            self.timeline_slider.setEnabled(True)
            self.preview_button.setEnabled(True)
            self.preview_button.setText("Play preview")
            self.preview_timer.stop()
            self._show_preview_frame(0)
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            logger.exception("Could not load sequence preview")
            QMessageBox.warning(self, "Preview unavailable", str(exc))

    def _show_preview_frame(self, index: int) -> None:
        if not self.preview_paths:
            return
        index = max(0, min(index, len(self.preview_paths) - 1))
        pixmap = QPixmap(str(self.preview_paths[index]))
        if not pixmap.isNull():
            self.map_label.setPixmap(pixmap)
            self.timeline_label.setText(f"{index + 1} / {len(self.preview_paths)}")

    def _clip_range(self) -> tuple[int, int]:
        start = self.clip_start_spin.value()
        end = self.clip_end_spin.value()
        if end < start:
            end = start
            self.clip_end_spin.setValue(end)
        return start, end

    def _sync_preview_timer(self) -> None:
        if self.preview_timer.isActive():
            self.preview_timer.setInterval(self._preview_interval_ms())

    def _preview_interval_ms(self) -> int:
        speed = max(0.1, float(self.speed_spin.value()))
        return max(1, round(1000 / (self.preview_fps * speed)))

    def _advance_preview(self) -> None:
        if not self.preview_paths:
            self.preview_timer.stop()
            return
        start, end = self._clip_range()
        next_index = self.timeline_slider.value() + 1
        if next_index < start or next_index > end:
            if self.loop_checkbox.isChecked():
                next_index = start
            else:
                self.preview_timer.stop()
                self.preview_button.setText("Play preview")
                return
        self.timeline_slider.setValue(next_index)

    def toggle_preview(self) -> None:
        if not self.preview_paths:
            return
        if self.preview_timer.isActive():
            self.preview_timer.stop()
            self.preview_button.setText("Play preview")
        else:
            self.preview_timer.start(self._preview_interval_ms())
            self.preview_button.setText("Pause preview")

    def _matched_sequence_manifest(self) -> Path | None:
        if self.project_folder is None or self.project_data is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return None
        manifest = self.project_folder / "matching" / "sequence" / "sequence.json"
        if not manifest.is_file():
            QMessageBox.information(
                self, "Match the frame sequence first",
                "Run Match frame sequence before exporting.",
            )
            return None
        return manifest

    def export_mp4(self) -> None:
        manifest = self._matched_sequence_manifest()
        if manifest is None:
            return
        export_settings = self.project_data.get("export", {})
        animation_settings = self.project_data.get("animation", {})
        default_output = self.project_folder / "export" / "animation.mp4"
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export road animation", str(default_output), "MP4 video (*.mp4)"
        )
        if not filename:
            return
        output_path = Path(filename)
        if output_path.suffix.lower() != ".mp4":
            output_path = output_path.with_suffix(".mp4")
        try:
            settings = TimelineSettings(
                output_fps=int(animation_settings.get("output_fps", 15)),
                width=int(export_settings.get("width", 1920)),
                height=int(export_settings.get("height", 1080)),
                background=str(export_settings.get("background", "black")),
                quality=int(export_settings.get("quality", 18)),
            )
            settings.validate()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Invalid export settings", str(exc))
            return

        clip_start, clip_end = self._clip_range()

        def operation(progress):
            progress(0, 1)
            effects = EffectSettings(**self.project_data.get("effects", {}))
            result = encode_sequence(
                manifest, output_path, settings, effects=effects, progress=progress,
                cancelled=progress.is_cancelled,
                start_frame=clip_start, end_frame=clip_end,
            )
            progress(1, 1)
            return result

        def completed(result):
            self.statusBar().showMessage(f"MP4 exported · {result['duration_seconds']:.2f}s")
            QMessageBox.information(
                self, "Export complete",
                f"Video saved to:\n{result['output_path']}\n"
                f"{result['width']} × {result['height']} · "
                f"{result['output_fps']} FPS · {result['frame_count']:,} frames",
            )

        self._start_background_job("Encoding MP4 animation…", operation, completed)

    def export_gif(self) -> None:
        manifest = self._matched_sequence_manifest()
        if manifest is None:
            return
        default_output = self.project_folder / "export" / "animation.gif"
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export animated GIF", str(default_output), "GIF image (*.gif)"
        )
        if not filename:
            return
        output_path = Path(filename)
        if output_path.suffix.lower() != ".gif":
            output_path = output_path.with_suffix(".gif")
        settings = self.project_data.get("export", {})
        width = int(settings.get("gif_width", 960))
        height = int(settings.get("gif_height", 540))

        clip_start, clip_end = self._clip_range()

        def operation(progress):
            progress(0, 1)
            effects = EffectSettings(**self.project_data.get("effects", {}))
            result = export_gif(
                manifest, output_path, width, height, effects=effects, progress=progress,
                cancelled=progress.is_cancelled,
                start_frame=clip_start, end_frame=clip_end,
            )
            progress(1, 1)
            return result

        def completed(result):
            self.statusBar().showMessage(f"GIF exported · {result['frame_count']:,} frames")
            QMessageBox.information(
                self, "GIF export complete",
                f"Saved: {result['output_path']}\n"
                f"{result['frame_count']:,} frames · "
                f"{result['duration_seconds']:.2f} seconds",
            )

        self._start_background_job("Encoding animated GIF…", operation, completed)

    def export_png_sequence(self) -> None:
        manifest = self._matched_sequence_manifest()
        if manifest is None:
            return
        default_output = self.project_folder / "export" / "png_sequence"
        folder = QFileDialog.getExistingDirectory(
            self, "Choose PNG sequence output folder", str(default_output)
        )
        if not folder:
            return
        settings = self.project_data.get("export", {})
        width = int(settings.get("png_width", settings.get("width", 1920)))
        height = int(settings.get("png_height", settings.get("height", 1080)))
        output_dir = Path(folder)

        clip_start, clip_end = self._clip_range()

        def operation(progress):
            effects = EffectSettings(**self.project_data.get("effects", {}))
            result = export_png_sequence(
                manifest, output_dir, width, height, effects=effects, progress=progress,
                cancelled=progress.is_cancelled,
                start_frame=clip_start, end_frame=clip_end,
            )
            progress(result["frame_count"], result["frame_count"])
            return result

        def completed(result):
            self.statusBar().showMessage(
                f"PNG sequence exported · {result['frame_count']:,} frames"
            )
            QMessageBox.information(
                self, "PNG export complete",
                f"Saved {result['frame_count']:,} PNG frames to:\n{result['output_dir']}",
            )

        self._start_background_job("Writing PNG sequence…", operation, completed)


    def _toggle_crop_selection(self, enabled: bool) -> None:
        if hasattr(self.map_label, "set_selection_mode"):
            self.map_label.set_selection_mode(enabled)
        self.statusBar().showMessage(
            "Drag on the map to select a crop region, then release to apply." if enabled
            else "Crop selection disabled."
        )

    def _clear_crop_selection(self) -> None:
        if self.project_data is None or self.project_folder is None:
            return
        matching = self.project_data.setdefault("matching", {})
        matching["viewport_crop"] = [0.0, 0.0, 1.0, 1.0]
        matching["rotation_degrees"] = 0.0
        if hasattr(self.map_label, "clear_selection_rect"):
            self.map_label.clear_selection_rect()
        try:
            save_project(self.project_folder, self.project_data)
            self.statusBar().showMessage("Viewport crop/rotation reset to full map.")
        except ProjectError as exc:
            QMessageBox.critical(self, "Settings error", str(exc))

    def apply_viewport_crop(self, crop: tuple[float, float, float, float]) -> None:
        if self.project_data is None or self.project_folder is None:
            return
        left, top, right, bottom = crop
        if right - left < 0.01 or bottom - top < 0.01:
            QMessageBox.warning(self, "Crop too small", "Select a larger region.")
            return
        matching = self.project_data.setdefault("matching", {})
        matching["viewport_crop"] = [round(left, 6), round(top, 6), round(right, 6), round(bottom, 6)]
        try:
            save_project(self.project_folder, self.project_data)
            self.statusBar().showMessage(
                f"Viewport crop saved: L={left:.3f} T={top:.3f} R={right:.3f} B={bottom:.3f}. Rebuild preview/match to apply."
            )
        except ProjectError as exc:
            QMessageBox.critical(self, "Settings error", str(exc))

    def clear_cache(self) -> None:
        global_size = directory_size_bytes(CACHE_DIR)
        project_size = 0
        project_cache_paths: list[Path] = []
        if self.project_folder is not None:
            for rel in ("frames/processed", "matching/sequence", "preview"):
                p = self.project_folder / rel
                if p.exists():
                    project_cache_paths.append(p)
                    project_size += directory_size_bytes(p)
        message = (
            f"Global cache: {format_bytes(global_size)}\n"
            f"Project derived cache (processed frames / matching sequence / preview): {format_bytes(project_size)}\n\n"
            "Delete global cache and selected project derived outputs? Source video, manifest, and saved graph are kept."
        )
        answer = QMessageBox.question(
            self, "Clear cache", message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        removed = 0
        freed = 0
        r, f = clear_directory_contents(CACHE_DIR, keep_root=True)
        removed += r
        freed += f
        for path in project_cache_paths:
            r, f = clear_directory_contents(path, keep_root=True)
            removed += r
            freed += f
        self._clear_preview()
        self.statusBar().showMessage(f"Cache cleared: {removed} items, {format_bytes(freed)} freed.")

    def prune_cache(self) -> None:
        # Simple policy: prune global cache files older than 30 days and cap at 2 GB.
        max_bytes = 2 * 1024 * 1024 * 1024
        max_age_days = 30
        before = directory_size_bytes(CACHE_DIR)
        removed, freed = prune_directory(CACHE_DIR, max_total_bytes=max_bytes, max_age_days=max_age_days)
        after = directory_size_bytes(CACHE_DIR)
        self.statusBar().showMessage(
            f"Cache pruned: {removed} files removed, {format_bytes(freed)} freed ({format_bytes(before)} -> {format_bytes(after)}). "
            f"Policy: >{max_age_days} days or total > {format_bytes(max_bytes)}."
        )

    def closeEvent(self, event) -> None:
        if self._job_thread is not None:
            self._cancel_background_job()
            QMessageBox.information(
                self, "Cancelling operation",
                "The application will remain open until the current operation reaches a safe cancellation point.",
            )
            event.ignore()
            return
        self.preview_timer.stop()
        event.accept()

    def _refresh_project(self) -> None:
        if self.project_folder and self.project_data:
            self.project_label.setText(
                f"Project: {self.project_data.get('name')}\n{self.project_folder}"
            )
            source = self._project_asset_path(self.project_data.get("source_video"))
            if source and source.is_file():
                self.video_label.setText(f"Source video: {source}")
            elif source:
                self.video_label.setText(
                    f"Source video is missing: {source} · use Relink source video"
                )
            else:
                self.video_label.setText("Project ready. Import a video to begin.")
            self.map_label.setPixmap(QPixmap())
            self.map_label.setText("Load a saved OSM GraphML file to create a road raster preview.")
