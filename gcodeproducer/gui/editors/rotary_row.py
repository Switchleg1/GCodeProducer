"""RotaryRow — the Operation pane's row of 4-axis choices: for a Contour, machining the edges first and reaching
into crevices with Y (X for B); for a Pocket, the angle the stock is held at."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

from gcodeproducer.gui.controls import NumberBox, labelled

from .editors_constants import EDGES_FIRST_TIP, INDEX_TIP, REACH_TIP


class RotaryRow(QWidget):
    """The 4-axis choices of the operation shown: Contour (edges first; reach into crevices, up to a distance) or
    Pocket (turn to the picked face, or hold at an angle)."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        self.edges = QCheckBox("Machine edges first")
        self.edges.setToolTip(EDGES_FIRST_TIP)
        self.edges.toggled.connect(self._edited)
        rows.addWidget(self.edges)
        self.reach_row = QWidget()
        row = QHBoxLayout(self.reach_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.reach = QCheckBox("Reach into crevices with Y")
        self.reach.setToolTip(REACH_TIP)
        self.most = NumberBox(0.1, 1000, 10.0, unit="mm", tracking=False)
        self.most.setToolTip(REACH_TIP)
        self.reach.toggled.connect(self._toggled)
        self.most.valueChanged.connect(self.changed)
        row.addWidget(self.reach)
        row.addWidget(labelled("up to", self.most))
        rows.addWidget(self.reach_row)
        self.index_row = QWidget()
        row = QHBoxLayout(self.index_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.to_face = QCheckBox("Turn to the picked face")
        self.to_face.setToolTip(INDEX_TIP)
        self.angle = NumberBox(-360, 360, 0.0, unit="\u00b0", tracking=False)
        self.angle.setToolTip(INDEX_TIP)
        self.to_face.toggled.connect(self._toggled)
        self.angle.valueChanged.connect(self.changed)
        row.addWidget(self.to_face)
        row.addWidget(labelled("Hold A at", self.angle))
        rows.addWidget(self.index_row)
        self._loading = False

    def show_for(self, op, rotary):
        """The choices of ``op``'s kind (whether the row shows is the editor's: OPERATION_ROWS), named after
        the turning axis."""
        kind = op.kind if op is not None else ""
        self.edges.setVisible(kind == "contour")
        self.reach_row.setVisible(kind == "contour")
        self.index_row.setVisible(kind == "pocket")
        if rotary:
            self.reach.setText(f"Reach into crevices with {'Y' if rotary == 'a' else 'X'}")
            self.angle.label.setText(f"Hold {'A' if rotary == 'a' else 'B'} at")

    def load(self, op):
        self._loading = True
        self.edges.setChecked(bool(op.four_axis.edges_first))
        self.reach.setChecked(bool(op.four_axis.reach_sides))
        self.most.setValue(float(op.four_axis.reach_max))
        self.most.setEnabled(bool(op.four_axis.reach_sides))
        self.to_face.setChecked(bool(op.four_axis.index_to_face))
        self.angle.setValue(float(op.four_axis.index_angle))
        self.angle.setEnabled(not op.four_axis.index_to_face)
        self._loading = False

    def store(self, op):
        op.four_axis.edges_first = self.edges.isChecked()
        op.four_axis.reach_sides, op.four_axis.reach_max = self.reach.isChecked(), self.most.value()
        op.four_axis.index_to_face, op.four_axis.index_angle = self.to_face.isChecked(), self.angle.value()

    def _toggled(self, *_):
        self.most.setEnabled(self.reach.isChecked())
        self.angle.setEnabled(not self.to_face.isChecked())
        self._edited()

    def _edited(self, *_):
        if not self._loading:
            self.changed.emit()
