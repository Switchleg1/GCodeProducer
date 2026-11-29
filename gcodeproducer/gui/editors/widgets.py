"""Reusable widgets: parameter editor, G-code text view, workers."""

from __future__ import annotations

from PyQt6.QtWidgets import QPushButton


# background worker


# parameter editor


# G-code text view


def small_button(text: str, tip: str = "", width: int = 34) -> QPushButton:
    """A fixed-width push button with a tooltip."""
    b = QPushButton(text)
    b.setToolTip(tip)
    b.setFixedWidth(width)
    return b
