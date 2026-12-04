"""RotaryContourRow — the Operation pane's row of 4-axis Contour choices: machining the edges first, and
reaching into crevices with Y (X for B)."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QVBoxLayout, QWidget

from gcodeproducer.gui.controls import NumberBox, labelled

from .editors_constants import EDGES_FIRST_TIP, REACH_TIP


class RotaryContourRow(QWidget):
    """Machine edges first (a checkbox); reach into crevices (a checkbox) and how far to the side it may go (a
    number). For a 4-axis Contour."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        self.edges = QCheckBox("Machine edges first")
        self.edges.setToolTip(EDGES_FIRST_TIP)
        self.edges.toggled.connect(self._edited)
        rows.addWidget(self.edges)
        row = QHBoxLayout()
        self.reach = QCheckBox("Reach into crevices with Y")
        self.reach.setToolTip(REACH_TIP)
        self.most = NumberBox(0.1, 1000, 10.0, unit="mm", tracking=False)
        self.most.setToolTip(REACH_TIP)
        self.reach.toggled.connect(self._toggled)
        self.most.valueChanged.connect(self.changed)
        row.addWidget(self.reach)
        row.addWidget(labelled("up to", self.most))
        rows.addLayout(row)
        self._loading = False

    def show_for(self, op, rotary):
        """Shown for a Contour of 4-axis work, named after the axis the cutter moves along to reach."""
        self.setVisible(op is not None and op.kind == "contour" and bool(rotary))
        if rotary:
            self.reach.setText(f"Reach into crevices with {'Y' if rotary == 'a' else 'X'}")

    def load(self, op):
        self._loading = True
        self.edges.setChecked(bool(op.edges_first))
        self.reach.setChecked(bool(op.reach_sides))
        self.most.setValue(float(op.reach_max))
        self.most.setEnabled(bool(op.reach_sides))
        self._loading = False

    def store(self, op):
        op.edges_first = self.edges.isChecked()
        op.reach_sides, op.reach_max = self.reach.isChecked(), self.most.value()

    def _toggled(self, on):
        self.most.setEnabled(on)
        self._edited()

    def _edited(self, *_):
        if not self._loading:
            self.changed.emit()
