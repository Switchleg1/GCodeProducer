"""HoldingTab — cam subsystem."""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class HoldingTab:
    """A holding tab placed on the model: where it is attached (a triangle and barycentric point), its size and the
    stock edge it runs to.
    """

    triangle: int
    barycentric: list
    width: float = 4.0
    height: float = 4.0
    direction: str = "auto"  # auto, +x, -x, +y, -y (machine XY axes)
    enabled: bool = True
