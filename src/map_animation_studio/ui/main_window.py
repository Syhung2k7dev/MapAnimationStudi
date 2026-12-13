import logging
from pathlib import Path

import cv2

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from map_animation_studio.core.config import ensure_app_dirs
from map_animation_studio.map.osm_provider import MapDataError, load_road_graph
from map_animation_studio.map.rasterizer import RasterConfig, RasterizationError, rasterize_road_graph
from map_animation_studio.matching.edge_matcher import (
    MatchingConfig,
    MatchingError,
    match_road_graph_to_mask,
    save_match_result,
)
from map_animation_studio.project.manager import (
    ProjectError,
    create_project,
    load_project,
    save_project,
)
from map_animation_studio.video.importer import VideoImportError, inspect_video

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_app_dirs()
        self.project_folder: Path | None = None
        self.project_data: dict | None = None
        self.road_graph = None
        self.setWindowTitle("Map Animation Studio")
        self.resize(1280, 820)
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

        actions = QHBoxLayout()
        action_items = (
            ("New project", self.new_project),
            ("Open project", self.open_project),
            ("Import video", self.import_video),
            ("Load road graph", self.load_graph),
            ("Build map preview", self.build_map_preview),
            ("Match target mask", self.match_target_mask),
        )
        for title, callback in action_items:
            button = QPushButton(title)
            button.setMinimumHeight(40)
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)

        self.project_label = QLabel("No project open")
        self.project_label.setStyleSheet(
            "padding: 14px; background: #202631; border-radius: 8px; font-size: 14px;"
        )
        self.video_label = QLabel("Import a video to inspect its properties.")
        self.video_label.setWordWrap(True)
        self.video_label.setStyleSheet(
            "padding: 14px; background: #202631; border-radius: 8px; color: #c3cad5;"
        )
        self.map_label = QLabel("Load a saved OSM GraphML file to create a road raster preview.")
        self.map_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.map_label.setMinimumSize(640, 360)
        self.map_label.setStyleSheet(
            "padding: 10px; background: #151a22; border: 1px solid #303846; border-radius: 8px;"
        )
        self.map_label.setScaledContents(True)

        layout.addWidget(self.project_label)
        layout.addWidget(self.video_label)
        layout.addWidget(self.map_label, 1)
        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready")

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for title, callback in (
            ("New project", self.new_project),
            ("Open project", self.open_project),
            ("Import video", self.import_video),
            ("Load road graph", self.load_graph),
            ("Build map preview", self.build_map_preview),
            ("Match target mask", self.match_target_mask),
        ):
            action = QAction(title, self)
            action.triggered.connect(callback)
            file_menu.addAction(action)

    def new_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder")
        if not folder:
            return
        try:
            self.project_data = create_project(Path(folder), Path(folder).name)
            self.project_folder = Path(folder)
            self.road_graph = None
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
            self.project_folder = Path(folder)
            self.road_graph = None
            self._refresh_project()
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
            info = inspect_video(Path(filename))
            self.project_data["source_video"] = info["path"]
            self.project_data["video"] = {
                key: info[key] for key in ("fps", "width", "height", "duration_seconds")
            }
            save_project(self.project_folder, self.project_data)
            self.video_label.setText(
                f"{Path(filename).name}\n{info['width']} × {info['height']} · "
                f"{info['fps']:.3f} FPS · {info['duration_seconds']:.2f} seconds · "
                f"{info['frame_count']} frames"
            )
            self.statusBar().showMessage("Video imported and metadata saved")
        except (VideoImportError, ProjectError) as exc:
            logger.exception("Video import failed")
            QMessageBox.critical(self, "Video import error", str(exc))

    def load_graph(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        filename, _ = QFileDialog.getOpenFileName(
            self, "Load OpenStreetMap graph", str(self.project_folder / "map"),
            "GraphML files (*.graphml);;All files (*.*)",
        )
        if not filename:
            return
        try:
            graph_path = Path(filename).resolve()
            self.road_graph = load_road_graph(graph_path)
            try:
                stored_path = graph_path.relative_to(self.project_folder.resolve())
                self.project_data.setdefault("map", {})["graph_file"] = str(stored_path)
            except ValueError:
                self.project_data.setdefault("map", {})["graph_file"] = str(graph_path)
            save_project(self.project_folder, self.project_data)
            self.map_label.setText(
                f"Road graph loaded\n{self.road_graph.number_of_nodes():,} nodes · "
                f"{self.road_graph.number_of_edges():,} directed edges\n"
                f"{graph_path}"
            )
            self.map_label.setPixmap(QPixmap())
            self.statusBar().showMessage("Road graph loaded and linked to project")
        except (MapDataError, ProjectError) as exc:
            logger.exception("Road graph loading failed")
            QMessageBox.critical(self, "Map data error", str(exc))

    def build_map_preview(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        if self.road_graph is None:
            QMessageBox.information(self, "Load a road graph", "Load a GraphML road graph first.")
            return
        try:
            output = self.project_folder / "map" / "roads_preview.png"
            metadata = rasterize_road_graph(
                self.road_graph,
                output,
                RasterConfig(width=1280, height=720, line_thickness=1),
            )
            pixmap = QPixmap(str(output))
            if pixmap.isNull():
                raise RasterizationError("The raster was created but Qt could not display it")
            self.map_label.setPixmap(pixmap)
            self.map_label.setToolTip(
                f"{metadata['edge_count']:,} edges · CRS {metadata['crs']}"
            )
            self.statusBar().showMessage(
                f"Map preview created · {metadata['edge_count']:,} edges"
            )
        except RasterizationError as exc:
            logger.exception("Map rasterization failed")
            QMessageBox.critical(self, "Map preview error", str(exc))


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
        try:
            target_mask = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
            if target_mask is None:
                raise MatchingError(f"Could not read target mask: {filename}")
            matching_settings = self.project_data.get("matching", {})
            result = match_road_graph_to_mask(
                self.road_graph,
                target_mask,
                config=MatchingConfig(
                    road_drawing_weight=float(matching_settings.get("road_drawing_weight", 0.65)),
                    road_density_weight=float(matching_settings.get("road_density_weight", 0.35)),
                    temporal_coherence=float(matching_settings.get("temporal_coherence", 0.0)),
                ),
            )
            output = self.project_folder / "matching" / f"{Path(filename).stem}_matched.png"
            metadata = save_match_result(result, output)
            self.map_label.setPixmap(QPixmap(str(output)))
            self.map_label.setToolTip(
                f"{metadata['selected_edges']:,} selected / "
                f"{metadata['candidate_edges']:,} candidate edges"
            )
            self.statusBar().showMessage(
                f"Hybrid match saved · {metadata['selected_edges']:,} roads selected"
            )
        except (MatchingError, OSError, ValueError) as exc:
            logger.exception("Road-to-mask matching failed")
            QMessageBox.critical(self, "Matching error", str(exc))

    def _refresh_project(self) -> None:
        if self.project_folder and self.project_data:
            self.project_label.setText(
                f"Project: {self.project_data.get('name')}\n{self.project_folder}"
            )
            source = self.project_data.get("source_video")
            self.video_label.setText(
                f"Source video: {source}" if source else "Project ready. Import a video to begin."
            )
            self.map_label.setPixmap(QPixmap())
            self.map_label.setText("Load a saved OSM GraphML file to create a road raster preview.")
