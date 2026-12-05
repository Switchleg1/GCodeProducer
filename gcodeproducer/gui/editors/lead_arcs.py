"""LeadArcs — the Arc boxes beside an operation's Lead-in and Lead-out choices."""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QFormLayout, QHBoxLayout, QWidget

from .editors_constants import LEAD_ARC_TIPS


class LeadArcs:
    """Puts an **Arc** box beside the Lead-in and Lead-out boxes of a form, and loads and stores them.

    Owned by CutterRows. Checked, that lead is an arc tangent to the path where one fits; unchecked, a
    straight ramp at its angle.
    """

    def __init__(self, combos, form, edited):
        """``combos``: the Lead-in and Lead-out boxes, already in ``form``; ``edited``: called on a change."""
        self.boxes, self.rows = [], []
        for combo, tip in zip(combos, LEAD_ARC_TIPS):
            row, _ = form.getWidgetPosition(combo)
            box = QCheckBox("Arc")
            box.setToolTip(tip)
            box.toggled.connect(edited)
            holder = QWidget()
            line = QHBoxLayout(holder)
            line.setContentsMargins(0, 0, 0, 0)
            form.removeWidget(combo)
            line.addWidget(combo, 1)
            line.addWidget(box)
            form.setWidget(row, QFormLayout.ItemRole.FieldRole, holder)
            self.boxes.append(box)
            self.rows.append(holder)

    def load(self, op):
        self.boxes[0].setChecked(bool(op.lead_in_arc))
        self.boxes[1].setChecked(bool(op.lead_out_arc))

    def store(self, op):
        op.lead_in_arc, op.lead_out_arc = self.boxes[0].isChecked(), self.boxes[1].isChecked()
