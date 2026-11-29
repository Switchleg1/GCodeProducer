"""IntegerBox — the application's whole-number input."""

from __future__ import annotations
from PyQt6.QtWidgets import QSpinBox
from .select_on_entry import SelectOnEntry
from .unit_suffix import UnitSuffix
from .warning_tooltip import WarningTooltip
from .controls_constants import INTEGER_LIMIT


class IntegerBox(UnitSuffix, SelectOnEntry, WarningTooltip, QSpinBox):
    """A whole-number spin box with limits, a unit after the number and a warning state (see WarningTooltip)."""

    def __init__(
        self,
        minimum=-INTEGER_LIMIT,
        maximum=INTEGER_LIMIT,
        value=None,
        *,
        step=None,
        unit="",
        tooltip="",
        special="",
        tracking=True,
        parent=None,
    ):
        super().__init__(parent)
        self.set_limits(int(max(minimum, -INTEGER_LIMIT)), int(min(maximum, INTEGER_LIMIT)))
        if step is not None:
            self.setSingleStep(int(step))
        self.set_unit(unit)
        if special:
            self.setSpecialValueText(special)
        self.setKeyboardTracking(tracking)
        self.setToolTip(tooltip)
        self.select_on_entry()
        if value is not None:
            self.setValue(int(value))
