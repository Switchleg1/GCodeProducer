"""LaserSettings — what a laser operation has besides an operation's own settings (``Operation.laser``)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LaserSettings:
    """The beam's settings of one operation of laser work (core.laser). Its depth of cut is the operation's
    ``stepdown``."""

    power: float = 50.0  # percent of the machine's full power
    feed: float = 1000.0  # mm/min
    passes: int = 1  # how many passes, each a depth of cut deeper (Contour: the most; 0 = as the model needs)
    line_distance: float = 0.1  # mm between neighbouring lines (Pocket, Contour)
    air: bool = True  # air assist on for this operation
    model_only: bool = False  # the beam is off where no model is under it (else: full power there)
