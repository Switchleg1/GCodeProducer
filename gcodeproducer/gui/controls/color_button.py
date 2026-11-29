"""ColorButton — a button showing a colour, which opens the colour picker when pressed."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QColorDialog, QPushButton

from .controls_constants import COLOR_BUTTON_STYLE, COLOR_FALLBACK


class ColorButton(QPushButton):
    """Holds a colour as ``#rrggbb``; ``colorChanged`` fires when the user picks another."""

    colorChanged = pyqtSignal(str)

    def __init__(self, color=COLOR_FALLBACK, *, tooltip="", parent=None):
        super().__init__(parent)
        self._color = COLOR_FALLBACK
        self.setToolTip(tooltip)
        self.setMinimumWidth(70)
        self.clicked.connect(self._pick)
        self.setColor(color)

    def color(self) -> str:
        return self._color

    def setColor(self, color) -> None:
        parsed = QColor(str(color))
        name = parsed.name() if parsed.isValid() else COLOR_FALLBACK
        changed = name != self._color
        self._color = name
        # Readable on any colour: dark text on a light colour, light on a dark one.
        text = "#000000" if QColor(name).lightness() > 140 else "#ffffff"
        self.setText(name)
        self.setStyleSheet(COLOR_BUTTON_STYLE.format(color=name, text=text))
        if changed:
            self.colorChanged.emit(name)

    def _pick(self):
        picked = QColorDialog.getColor(QColor(self._color), self, "Choose a colour")
        if picked.isValid():
            self.setColor(picked.name())
