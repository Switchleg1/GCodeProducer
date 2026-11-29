"""Reference — cam subsystem."""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Reference:
    """A picked piece of geometry by kind and indices: model edges or faces, stock edges or faces, or drawn reference
    shapes.
    """

    kind: str
    indices: list
