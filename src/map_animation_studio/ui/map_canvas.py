"""Interactive zoomable canvas for map and animation frame previews."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene, QGraphicsTextItem, QGraphicsView


class MapCanvas(QGraphicsView):
    """Graphics view with wheel zoom and mouse-drag panning."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._selection_mode = False
        self._selection_origin: QPointF | None = None
        self._selection_rect_item: QGraphicsRectItem | None = None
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
        self._selection_rect_item = None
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
        self._selection_rect_item = None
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

    def set_selection_mode(self, enabled: bool) -> None:
        self._selection_mode = bool(enabled)
        self.setDragMode(
            QGraphicsView.DragMode.NoDrag if enabled else QGraphicsView.DragMode.ScrollHandDrag
        )
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)

    def clear_selection_rect(self) -> None:
        if self._selection_rect_item is not None:
            self._scene.removeItem(self._selection_rect_item)
            self._selection_rect_item = None

    def _pixmap_bounds(self) -> QRectF | None:
        if self._pixmap_item is None:
            return None
        return self._pixmap_item.boundingRect()

    def _clamp_to_pixmap(self, point: QPointF) -> QPointF:
        bounds = self._pixmap_bounds()
        if bounds is None:
            return point
        x = min(max(point.x(), bounds.left()), bounds.right())
        y = min(max(point.y(), bounds.top()), bounds.bottom())
        return QPointF(x, y)

    def _update_selection_rect(self, a: QPointF, b: QPointF) -> None:
        rect = QRectF(a, b).normalized()
        if self._selection_rect_item is None:
            pen = QPen(QColor("#4da3ff"))
            pen.setWidth(2)
            pen.setCosmetic(True)
            self._selection_rect_item = self._scene.addRect(
                rect, pen, QBrush(QColor(77, 163, 255, 50))
            )
        else:
            self._selection_rect_item.setRect(rect)

    def mousePressEvent(self, event) -> None:
        if self._selection_mode and event.button() == Qt.MouseButton.LeftButton and self._pixmap_item is not None:
            self._selection_origin = self._clamp_to_pixmap(self.mapToScene(event.position().toPoint()))
            self._update_selection_rect(self._selection_origin, self._selection_origin)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._selection_mode and self._selection_origin is not None:
            current = self._clamp_to_pixmap(self.mapToScene(event.position().toPoint()))
            self._update_selection_rect(self._selection_origin, current)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._selection_mode and event.button() == Qt.MouseButton.LeftButton and self._selection_origin is not None:
            end = self._clamp_to_pixmap(self.mapToScene(event.position().toPoint()))
            self._update_selection_rect(self._selection_origin, end)
            rect = QRectF(self._selection_origin, end).normalized()
            self._selection_origin = None
            bounds = self._pixmap_bounds()
            parent = self.window()
            if bounds is not None and rect.width() >= 2 and rect.height() >= 2 and hasattr(parent, "apply_viewport_crop"):
                left = (rect.left() - bounds.left()) / bounds.width()
                top = (rect.top() - bounds.top()) / bounds.height()
                right = (rect.right() - bounds.left()) / bounds.width()
                bottom = (rect.bottom() - bounds.top()) / bounds.height()
                parent.apply_viewport_crop((left, top, right, bottom))
            event.accept()
            return
        super().mouseReleaseEvent(event)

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
