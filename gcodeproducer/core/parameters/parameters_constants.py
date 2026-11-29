"""Shared parameters constants and declarative tables."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

AUTO = "auto"

ALL_ITEMS = "*"  # value of a 'multi' parameter selecting every item

TRUE_STRINGS = frozenset(("1", "true", "yes", "on", "y"))

NUMBER_CASTS: dict[str, Callable[[Any], float]] = {"float": float, "int": lambda value: int(float(value))}
