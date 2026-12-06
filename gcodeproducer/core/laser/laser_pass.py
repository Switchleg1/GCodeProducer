"""LaserPass — how one layer of a laser operation is burnt."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LaserPass:
    """The settings of one pass of a laser operation (carried by its layer as ``layer.plan.laser``)."""

    power: float  # percent of the machine's full power
    feed: float  # mm/min
    air: bool  # air assist on
    focus: float | None  # program Z the head goes to for this pass; None: Z is not moved
    number: int  # the pass, from 1
    depth: float  # mm below the top of the material this pass ends at
