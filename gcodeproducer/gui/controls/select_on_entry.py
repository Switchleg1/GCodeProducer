"""SelectOnEntry — a number box whose whole number is selected when you go into it, so typing replaces it."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, Qt, QTimer


class SelectOnEntry:
    """Mixin for a Qt spin box: entering it selects the number, so what you type replaces it.

    Clicking into the box (or tabbing to it) selects the number, without its
    unit; a click in a box that already has the cursor places the cursor as
    usual. A double click selects the whole number, not just the digits on
    one side of the decimal point. Call ``select_on_entry`` once, after the
    spin box is built.
    """

    def select_on_entry(self):
        self._entering = False
        self.lineEdit().installEventFilter(self)

    def focusInEvent(self, event):  # noqa: N802 (Qt name)
        super().focusInEvent(event)
        self._entering = event.reason() == Qt.FocusReason.MouseFocusReason
        if not self._entering:
            QTimer.singleShot(0, self.selectAll)

    def eventFilter(self, watched, event):  # noqa: N802 (Qt name)
        kind = event.type()
        if watched is self.lineEdit():
            if kind == QEvent.Type.MouseButtonRelease and getattr(self, "_entering", False):
                # The click that brought the cursor in: select once the line edit has placed its cursor.
                self._entering = False
                QTimer.singleShot(0, self.selectAll)
            elif kind == QEvent.Type.MouseButtonDblClick:
                QTimer.singleShot(0, self.selectAll)
                return True
        return super().eventFilter(watched, event)
