"""UnitSuffix — the unit a number box shows after its number."""

from __future__ import annotations


class UnitSuffix:
    """Mixin for a Qt spin box: the unit (``mm``, ``%``, ``°``, ``mm/min``) shown after the number.

    The unit is part of the box, after the number with a space (none before
    a degree sign); what the value means (an axis, a name) is a label beside
    the box, never text in front of the number, so typing only ever meets the
    number. ``set_unit`` changes it; ``unit`` gives it.
    """

    def set_unit(self, unit: str = "") -> None:
        self._unit = unit or ""
        self.setSuffix("" if not unit else unit if unit.startswith("\u00b0") else f" {unit}")

    def unit(self) -> str:
        return getattr(self, "_unit", "")
