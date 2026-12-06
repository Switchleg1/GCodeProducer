"""PathMoves — what is known of each move of a toolpath, a column per kind of work."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class PathMoves:
    """What is known of each move of a Path (``Path.moves``): each column is empty (None) or holds one entry per
    move. Columns, not a record per move: a laser pass may have millions of moves."""

    conditions: list = field(default_factory=list)  # CAM: the CutCondition of each move (engagement, regime, hand)
    phases: list | None = None  # 4-axis: the planner's phase of each move (lead_in, cut, ...); None: worked out
    power: np.ndarray | None = None  # laser: the share (0 to 1) of the power asked for on each move; None: all
