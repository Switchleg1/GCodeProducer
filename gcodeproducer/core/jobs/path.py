"""Path — jobs subsystem."""

from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
from gcodeproducer.core.jobs.cut_condition import CutCondition


@dataclass
class Path:
    """A generated toolpath: a polyline tagged with a feature type."""

    feature: str
    points: np.ndarray  # (n, 2) XY, or (n, 3) with Z for CAM
    closed: bool = False
    width: float = 0.0  # extrusion width (FDM) or 0
    speed: float | None = None  # mm/s (FDM) or mm/min (CAM); None = stage default
    stay_down: bool = False  # CAM: validated cutting-depth link from preceding path in same pass
    stay_down_from: tuple | None = None  # expected preceding XY endpoint; stale metadata forces retract
    cut_conditions: list = field(default_factory=list)  # one per emitted XY segment
    link_condition: CutCondition | None = None
    power: np.ndarray | None = None  # laser: the share (0 to 1) of the power asked for on each move; None: all
    phases: list | None = None  # 4-axis: the planner's phase of each move (lead_in, cut, ...); None: worked out
    widths: np.ndarray | None = None  # FDM: per-vertex bead widths (variable-width walls / gap fill)
