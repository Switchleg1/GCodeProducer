"""LaserRow — the Operation pane's settings of a laser operation: depth of cut, passes, power, feed, lines, air."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QFormLayout, QWidget

from gcodeproducer.gui.controls import IntegerBox, NumberBox

from .editors_constants import LASER_TIPS


class LaserRow(QWidget):
    """What a laser operation is burnt with (shown instead of a cutter's depths, feeds and leads)."""

    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self.depth = NumberBox(0.001, 1000, 0.1, unit="mm", tracking=False)
        self.passes = IntegerBox(0, 10000, 1)
        self.power = NumberBox(0.1, 100, 50.0, unit="%", decimals=1, tracking=False)
        self.feed = NumberBox(1, 1000000, 1000.0, unit="mm/min", decimals=0, tracking=False)
        self.distance = NumberBox(0.001, 1000, 0.1, unit="mm", tracking=False)
        self.air = QCheckBox("Air assist")
        self.passes_label = "Passes"
        for key, label, box in (
            ("depth", "Depth of cut per pass", self.depth),
            ("passes", self.passes_label, self.passes),
            ("power", "Max power", self.power),
            ("feed", "Feed rate", self.feed),
            ("distance", "Distance between lines", self.distance),
        ):
            box.setToolTip(LASER_TIPS[key])
            box.valueChanged.connect(self._edited)
            form.addRow(label, box)
        self.model_only = QCheckBox("Only over the model")
        for key, box in (("air", self.air), ("model_only", self.model_only)):
            box.setToolTip(LASER_TIPS[key])
            box.toggled.connect(self._edited)
            form.addRow(box)
        self.form = form
        self._loading = False

    def load(self, op):
        """Show ``op``'s laser settings; the line distance only where it has lines (Pocket, Contour)."""
        self._loading = True
        self.depth.setValue(float(op.stepdown))
        self.passes.setValue(int(op.laser.passes))
        self.passes.setMinimum(0 if op.kind == "contour" else 1)
        self.passes.setSpecialValueText("As the model needs" if op.kind == "contour" else "")
        self.power.setValue(float(op.laser.power))
        self.feed.setValue(float(op.laser.feed))
        self.distance.setValue(float(op.laser.line_distance))
        self.form.setRowVisible(self.distance, op.kind in ("pocket", "contour"))
        self.air.setChecked(bool(op.laser.air))
        self.model_only.setChecked(bool(op.laser.model_only))
        self.form.setRowVisible(self.model_only, op.kind in ("pocket", "contour"))
        self._loading = False

    def store(self, op):
        op.stepdown, op.auto_stepdown = self.depth.value(), False
        op.laser.passes = int(self.passes.value())
        op.laser.power, op.laser.feed = self.power.value(), self.feed.value()
        op.laser.line_distance, op.laser.air = self.distance.value(), self.air.isChecked()
        op.laser.model_only = self.model_only.isChecked()

    def _edited(self, *_):
        if not self._loading:
            self.changed.emit()
