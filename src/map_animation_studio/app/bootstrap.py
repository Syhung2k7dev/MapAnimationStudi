import sys

from PySide6.QtWidgets import QApplication

from map_animation_studio.core.logging import configure_logging
from map_animation_studio.ui.main_window import MainWindow


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("Map Animation Studio")
    app.setOrganizationName("Syhung2k7dev")
    window = MainWindow()
    window.show()
    return app.exec()
