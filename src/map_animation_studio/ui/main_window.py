import logging
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog, QLabel, QMainWindow, QMessageBox, QStatusBar, QVBoxLayout, QWidget, QHBoxLayout, QPushButton

from map_animation_studio.core.config import ensure_app_dirs
from map_animation_studio.project.manager import create_project, load_project, save_project, ProjectError
from map_animation_studio.video.importer import inspect_video, VideoImportError

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ensure_app_dirs()
        self.project_folder: Path | None = None
        self.project_data: dict | None = None
        self.setWindowTitle("Map Animation Studio")
        self.resize(1180, 760)
        self._build_ui()
        self._build_menu()

    def _build_ui(self) -> None:
        central = QWidget(self)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)
        heading = QLabel("Map Animation Studio")
        heading.setStyleSheet("font-size: 28px; font-weight: 700;")
        subtitle = QLabel("Turn video into animation drawn from real-world road networks.")
        subtitle.setStyleSheet("color: #8b95a5; font-size: 13px;")
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        actions = QHBoxLayout()
        for title, callback in (("New project", self.new_project), ("Open project", self.open_project), ("Import video", self.import_video)):
            button = QPushButton(title)
            button.setMinimumHeight(40)
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        self.project_label = QLabel("No project open")
        self.project_label.setStyleSheet("padding: 14px; background: #202631; border-radius: 8px; font-size: 14px;")
        self.video_label = QLabel("Import a video to inspect its properties.")
        self.video_label.setWordWrap(True)
        self.video_label.setStyleSheet("padding: 14px; background: #202631; border-radius: 8px; color: #c3cad5;")
        layout.addWidget(self.project_label)
        layout.addWidget(self.video_label)
        layout.addStretch(1)
        self.setCentralWidget(central)
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("Ready")

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for title, callback in (("New project", self.new_project), ("Open project", self.open_project), ("Import video", self.import_video)):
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
            self._refresh_project()
            self.statusBar().showMessage("Project opened")
        except ProjectError as exc:
            QMessageBox.critical(self, "Project error", str(exc))

    def import_video(self) -> None:
        if self.project_data is None or self.project_folder is None:
            QMessageBox.information(self, "Open a project", "Create or open a project first.")
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Import video", "", "Video files (*.mp4 *.mov *.mkv *.avi *.webm);;All files (*.*)")
        if not filename:
            return
        try:
            info = inspect_video(Path(filename))
            self.project_data["source_video"] = info["path"]
            self.project_data["video"] = {key: info[key] for key in ("fps", "width", "height", "duration_seconds")}
            save_project(self.project_folder, self.project_data)
            self.video_label.setText(f"{Path(filename).name}\n{info['width']} × {info['height']} · {info['fps']:.3f} FPS · {info['duration_seconds']:.2f} seconds · {info['frame_count']} frames")
            self.statusBar().showMessage("Video imported and metadata saved")
        except (VideoImportError, ProjectError) as exc:
            logger.exception("Video import failed")
            QMessageBox.critical(self, "Video import error", str(exc))

    def _refresh_project(self) -> None:
        if self.project_folder and self.project_data:
            self.project_label.setText(f"Project: {self.project_data.get('name')}\n{self.project_folder}")
            source = self.project_data.get("source_video")
            self.video_label.setText(f"Source video: {source}" if source else "Project ready. Import a video to begin.")
