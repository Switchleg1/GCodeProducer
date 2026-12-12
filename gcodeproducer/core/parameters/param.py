"""Param — parameters subsystem."""

from __future__ import annotations
from dataclasses import dataclass
from typing import Any
from collections.abc import Sequence
from gcodeproducer.core.parameters.parameters_constants import AUTO, ALL_ITEMS, NUMBER_CASTS
from .type_conversion import coerce_bool


@dataclass
class Param:
    """Describes one module parameter.

    type: 'float' | 'int' | 'bool' | 'choice' | 'str' | 'multi' | 'gcode' | 'color'
        ('color' = '#rrggbb')
        ('gcode' = a multi-line G-code template, see core.gcode_template)
    choices: for 'choice' a list of values or (value, label) tuples
    choices_from: for 'multi' the name of a list supplied by the application at
        edit time (e.g. "operations" = operation names of the loaded file).
        The value is ``"*"`` (all items) or a list of selected names; the CLI
        accepts a comma separated string (wildcards allowed)
    links: for 'choice' {choice_value: {other_param: value}} - values the GUI
        puts into other parameters when that choice is selected
    hidden: not shown in GUI forms (the value is still stored / resolved, and the
        CLI accepts it) - for settings edited somewhere else in the UI
    allow_auto: the value may be the string "auto" (module decides itself)
    group: GUI group box title
    row / row_label: params sharing a ``row`` key are laid out on one line
    share_of: the name of another parameter of the same form that this one is a
        percentage of (a feature's speed, of the Print speed): ``shared(values)``
        gives the value that comes to, and the form shows it beside the box
    """

    name: str
    type: str = "float"
    default: Any = None
    label: str = ""
    help: str = ""
    min: float | None = None
    max: float | None = None
    step: float | None = None
    decimals: int = 3
    choices: Sequence | None = None
    unit: str = ""
    allow_auto: bool = False
    group: str = "General"
    row: str | None = None
    row_label: str | None = None
    hint: float | None = None  # GUI: value offered when 'auto' is switched off
    choices_from: str | None = None
    links: dict | None = None
    hidden: bool = False  # GUI: not shown in the generated form (set elsewhere in the UI)
    share_of: str | None = None  # this value is a percentage of that parameter's

    def __post_init__(self):
        if not self.label:
            self.label = self.name.replace("_", " ").capitalize()

    def shared(self, values) -> float:
        """What this percentage comes to: its share of the parameter it is a percentage of (``share_of``)."""
        return float(values[self.share_of]) * float(values[self.name]) / 100.0

    def choice_values(self) -> list:
        out = []
        for c in self.choices or []:
            out.append(c[0] if isinstance(c, (tuple, list)) else c)
        return out

    def choice_labels(self) -> list:
        out = []
        for c in self.choices or []:
            out.append(str(c[1]) if isinstance(c, (tuple, list)) else str(c))
        return out

    def coerce(self, value: Any) -> Any:
        """Convert ``value`` (possibly a string from the CLI / JSON) to the param type."""
        if value is None:
            return self.default
        if isinstance(value, str) and value.strip().lower() == AUTO:
            if not self.allow_auto:
                raise ValueError(f"parameter '{self.name}' does not accept 'auto'")
            return AUTO
        t = self.type
        if t == "multi":
            if isinstance(value, str):
                text = value.strip()
                if text.lower() in ("", ALL_ITEMS, "all", AUTO):
                    return ALL_ITEMS
                return [s.strip() for s in text.split(",") if s.strip()]
            if isinstance(value, (list, tuple, set)):
                return [str(s) for s in value]
            raise ValueError(f"parameter '{self.name}': expected a list or '*'")
        if t in NUMBER_CASTS:
            v = NUMBER_CASTS[t](value)
        elif t == "bool":
            return coerce_bool(value)
        elif t == "choice":
            vals = self.choice_values()
            if value in vals:
                return value
            sv = str(value).strip().lower()
            for cv in vals:
                if str(cv).lower() == sv:
                    return cv
            raise ValueError(f"parameter '{self.name}': '{value}' not in {vals}")
        else:
            return str(value)
        if self.min is not None and v < self.min:
            raise ValueError(f"parameter '{self.name}': {v} < minimum {self.min}")
        if self.max is not None and v > self.max:
            raise ValueError(f"parameter '{self.name}': {v} > maximum {self.max}")
        return v

    def describe(self) -> str:
        s = f"{self.name} ({self.type}"
        if self.unit:
            s += f", {self.unit}"
        s += f", default={self.default!r}"
        if self.allow_auto:
            s += ", accepts 'auto'"
        if self.choices:
            s += f", choices={self.choice_values()}"
        s += ")"
        if self.help:
            s += f": {self.help}"
        return s
