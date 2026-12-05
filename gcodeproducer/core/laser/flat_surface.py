"""FlatSurface — a level surface, for laying a CAM surface strategy's pattern out flat."""

from __future__ import annotations

import numpy as np


class FlatSurface:
    """Stands in for a model's surface (DropSurface) where only the plan-view pattern of a Contour strategy is
    wanted: every height is 0, and the pattern is stepped every ``resolution`` mm."""

    def __init__(self, resolution):
        self.resolution = float(resolution)

    def heights(self, points, radius):
        return np.zeros(len(points))

    follow = heights
