"""A number box with its label (an axis, a name) beside it."""

from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget


def labelled(text, box):
    """``box`` with a label in front of it, as one widget to put in a layout.

    The widget is ``box.cell`` and the label ``box.label``, so either can be
    shown, hidden or relabelled later. The label is outside the box: clicking
    into the box and typing replaces only the number.
    """
    cell = QWidget()
    row = QHBoxLayout(cell)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(3)
    box.label = QLabel(text)
    box.label.setBuddy(box)
    row.addWidget(box.label)
    row.addWidget(box, 1)
    box.cell = cell
    return cell
