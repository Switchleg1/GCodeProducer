"""FittedStack — pages in one place, the place as tall as the page shown."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget


class FittedStack(QWidget):
    """Pages in one place, one shown at a time, the place exactly as tall as the page shown.

    Not a QStackedWidget: its layout answers the dock's height-for-width
    question with the tallest page, shown or not, so the FDM Support pane got
    the CAM material's height and the dock spread the spare room between its
    panes. Here the other pages are hidden in a plain column, which leaves
    hidden widgets out of every size it gives.
    """

    currentChanged = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages: list[QWidget] = []
        self._current = -1
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(0)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

    def addWidget(self, page: QWidget) -> int:
        """Add a page (hidden unless it is the first); its index."""
        self._pages.append(page)
        self._column.addWidget(page)
        if self._current < 0:
            self._current = 0
        page.setVisible(len(self._pages) - 1 == self._current)
        return len(self._pages) - 1

    def count(self) -> int:
        return len(self._pages)

    def widget(self, index: int) -> QWidget | None:
        return self._pages[index] if 0 <= index < len(self._pages) else None

    def currentIndex(self) -> int:
        return self._current

    def currentWidget(self) -> QWidget | None:
        return self.widget(self._current)

    def setCurrentIndex(self, index: int) -> None:
        """Show page ``index`` and hide the others."""
        if not 0 <= index < len(self._pages) or index == self._current:
            return
        self._current = index
        for i, page in enumerate(self._pages):
            page.setVisible(i == index)
        self.updateGeometry()
        self.currentChanged.emit(index)
