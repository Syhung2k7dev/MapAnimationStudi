"""Interactive zoomable canvas for map and animation frame previews."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QGraphicsPixmapItem, QGraphicsScene, QGraphicsTextItem, QGraphicsView


class MapCanvas(QGraphicsView):
    """Graphics view with wheel zoom and mouse-drag panning."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self.setBackgroundBrush(QBrush(QColor("#151a22")))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.setMinimumSize(640, 360)

    def setPixmap(self, pixmap: QPixmap) -> None:
        self._scene.clear()
        self._pixmap_item = None
        if pixmap.isNull():
            self._scene.setSceneRect(0, 0, 640, 360)
            return
        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._scene.setSceneRect(self._pixmap_item.boundingRect())
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def setText(self, text: str) -> None:
        self._scene.clear()
        self._pixmap_item = None
        item = QGraphicsTextItem(text)
        item.setDefaultTextColor(QColor("#c3cad5"))
        font = QFont()
        font.setPointSize(12)
        item.setFont(font)
        item.setTextWidth(560)
        self._scene.addItem(item)
        self._scene.setSceneRect(0, 0, 640, 360)
        item.setPos(24, 24)
        self.resetTransform()

    def setScaledContents(self, _enabled: bool) -> None:
        """Compatibility no-op: QGraphicsView scales the scene to its viewport."""

    def wheelEvent(self, event) -> None:
        factor = 1.18 if event.angleDelta().y() > 0 else 1 / 1.18
        current_scale = self.transform().m11()
        if (factor > 1 and current_scale < 20) or (factor < 1 and current_scale > 0.05):
            self.scale(factor, factor)
        event.accept()

    def fit_to_view(self) -> None:
        if not self._scene.sceneRect().isEmpty():
            self.resetTransform()
            self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
