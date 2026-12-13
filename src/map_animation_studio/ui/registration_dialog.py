"""Simple control-point registration dialog."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from map_animation_studio.map.registration import ControlPoint, RegistrationError, compute_transform


class RegistrationDialog(QDialog):
    def __init__(self, registration: dict | None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Geographic / control-point registration")
        self.resize(760, 420)
        self._result = dict(registration or {})
        root = QVBoxLayout(self)
        root.addWidget(QLabel(
            "Add control-point pairs mapping map pixels to target frame pixels. "
            "Affine needs >= 3 points, projective needs >= 4. "
            "Use preview pixel coordinates (x,y) from the same raster/frame size."
        ))

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Transform:"))
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["affine", "projective"])
        self.kind_combo.setCurrentText(str(self._result.get("kind", "affine")))
        controls.addWidget(self.kind_combo)
        add_btn = QPushButton("Add point")
        add_btn.clicked.connect(self._add_row)
        remove_btn = QPushButton("Remove selected")
        remove_btn.clicked.connect(self._remove_row)
        compute_btn = QPushButton("Compute transform")
        compute_btn.clicked.connect(self._compute)
        controls.addWidget(add_btn)
        controls.addWidget(remove_btn)
        controls.addWidget(compute_btn)
        controls.addStretch(1)
        root.addLayout(controls)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["map_x", "map_y", "frame_x", "frame_y", "lat (optional)", "lon (optional)"])
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        self.status = QLabel("No transform computed yet.")
        self.status.setWordWrap(True)
        root.addWidget(self.status)

        for point in self._result.get("points", []):
            self._append_point(point)

        if self._result.get("matrix"):
            self.status.setText(
                f"Saved transform: {self._result.get('kind')} � mean error {self._result.get('mean_error_px')} px, "
                f"max error {self._result.get('max_error_px')} px"
            )

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _append_point(self, point: dict | None = None) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        values = [
            point.get("map_x", "") if point else "",
            point.get("map_y", "") if point else "",
            point.get("frame_x", "") if point else "",
            point.get("frame_y", "") if point else "",
            point.get("lat", "") if point else "",
            point.get("lon", "") if point else "",
        ]
        for col, value in enumerate(values):
            item = QTableWidgetItem("" if value is None else str(value))
            self.table.setItem(row, col, item)

    def _add_row(self) -> None:
        self._append_point(None)

    def _remove_row(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def _collect_points(self) -> list[ControlPoint]:
        points: list[ControlPoint] = []
        for row in range(self.table.rowCount()):
            def cell(col: int) -> str:
                item = self.table.item(row, col)
                return "" if item is None else item.text().strip()
            if not any(cell(c) for c in range(6)):
                continue
            try:
                points.append(ControlPoint(
                    map_x=float(cell(0)), map_y=float(cell(1)),
                    frame_x=float(cell(2)), frame_y=float(cell(3)),
                    lat=float(cell(4)) if cell(4) else None,
                    lon=float(cell(5)) if cell(5) else None,
                ))
            except ValueError as exc:
                raise RegistrationError(f"Row {row + 1} has invalid numeric value: {exc}") from exc
        return points

    def _compute(self) -> None:
        try:
            points = self._collect_points()
            result = compute_transform(points, self.kind_combo.currentText())
            result["points"] = [p.to_dict() for p in points]
            self._result = result
            self.status.setText(
                f"Computed {result['kind']} transform with {result['point_count']} points. "
                f"Mean error: {result['mean_error_px']:.3f}px, max error: {result['max_error_px']:.3f}px."
            )
        except RegistrationError as exc:
            QMessageBox.warning(self, "Registration error", str(exc))

    def _save(self) -> None:
        try:
            points = self._collect_points()
            kind = self.kind_combo.currentText()
            if points:
                result = compute_transform(points, kind)
                result["points"] = [p.to_dict() for p in points]
                self._result = result
            else:
                self._result = {"kind": kind, "points": [], "matrix": None, "mean_error_px": None, "max_error_px": None}
            self.accept()
        except RegistrationError as exc:
            QMessageBox.warning(self, "Registration error", str(exc))

    def value(self) -> dict:
        return self._result
