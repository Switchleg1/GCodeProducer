"""HeightMapDialog — the size of the solid an image is made into when it is opened as a height map."""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel

from gcodeproducer.core.geometry.height_map_options import HeightMapOptions
from gcodeproducer.gui.controls import IntegerBox, NumberBox

from .dialogs_constants import HEIGHT_MAP_HINT


class HeightMapDialog(QDialog):
    """Asks how wide the image's solid is, how high its brightness stands, and on what base."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Image as a height map")
        defaults = HeightMapOptions()
        form = QFormLayout(self)
        hint = QLabel(HEIGHT_MAP_HINT.format(name=name))
        hint.setWordWrap(True)
        form.addRow(hint)
        self.width_box = NumberBox(0.1, 100000, defaults.width, unit="mm")
        self.relief = NumberBox(0.0, 10000, defaults.relief, unit="mm")
        self.base = NumberBox(0.0, 10000, defaults.base, unit="mm")
        self.lighter = QCheckBox("Lighter is higher")
        self.lighter.setChecked(defaults.lighter_higher)
        self.cells = IntegerBox(2, 4000, defaults.cells)
        form.addRow("Width", self.width_box)
        form.addRow("Relief height", self.relief)
        form.addRow("Base", self.base)
        form.addRow(self.lighter)
        form.addRow("Most points across", self.cells)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def options(self) -> HeightMapOptions:
        """What was entered."""
        return HeightMapOptions(
            self.width_box.value(), self.relief.value(), self.base.value(), self.lighter.isChecked(), self.cells.value()
        )
