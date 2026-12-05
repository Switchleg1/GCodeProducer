"""SurfaceBand — one depth band of Contour: where, with what cutter, and how it is to be cut."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from shapely.geometry.base import BaseGeometry


@dataclass(frozen=True)
class SurfaceBand:
    """What every Contour strategy is given (wall-parallel contours, spiral, raster lines).

    The strategies differ only in the plan-view pattern they lay over
    ``region``; all of them follow the model under the cutter and none goes
    below ``floor``.
    """

    region: BaseGeometry  # where the cutter's centre may go
    surface: Any  # DropSurface: the height the cutter may stand at over each point
    radius: float
    spacing: float  # mm between neighbouring contours, laps or lines
    floor: float  # Z of this band: nothing is cut below it
    allowance: float = 0.0  # stock to leave on the model
    log: Callable[[str], None] | None = None
    floors: tuple | list = ()  # (area, Z) the cutter stays above: the holding tabs
    ceiling: float = math.inf  # Z the cutter rides at outside the region; inf: paths end there instead
    simplifier: Any = None  # SurfaceSimplifier shared by the bands of an operation
    direction: str = "climb"
    stay_down: bool = False  # join neighbouring contours / laps / lines without lifting
    # xy (N, 2) -> Z the cutter stays above at each point (a Contour after other operations: a depth of cut below
    # what they left); None: only the floor.
    lift: Callable | None = None
