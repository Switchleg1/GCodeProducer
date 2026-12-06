"""FourAxisSettings — what an operation of 4-axis work has besides its own settings (``Operation.four_axis``)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FourAxisSettings:
    """The 4-axis settings of one operation: the angle a Pocket holds the stock at, and how a Contour goes round."""

    index_to_face: bool = True  # Pocket: hold the stock turned so the picked face faces up
    index_angle: float = 0.0  # degrees: Pocket, the angle to hold the stock at otherwise
    edges_first: bool = True  # Contour: outer passes in lines along the axis where turning is mostly air
    reach_sides: bool = False  # Contour: passes with the cutter to the side where those square on left stock
    reach_max: float = 10.0  # mm: how far to the side of the turning axis they may go
