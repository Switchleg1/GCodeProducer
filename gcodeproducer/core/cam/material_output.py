"""MaterialOutput — the material as it stands after an operation, for the Preview."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class MaterialOutput:
    """One entry of Preview's *Calculated operation output*.

    ``positions`` are the triangles to draw ((N, 3) points, three per
    triangle); ``last_layer`` is the last layer of the operation (-1 for the
    blank before any cut); ``heights`` is the planner's height field at that
    point. ``live`` marks the entry that follows the playback position
    instead: it has no surface of its own (see LiveMaterial).
    """

    label: str
    last_layer: int
    positions: np.ndarray | None
    resolution: float
    heights: np.ndarray | None = None
    live: bool = False
