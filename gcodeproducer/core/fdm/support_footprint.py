"""SupportFootprint — where support is printed on a layer, made a shape only when it is asked for."""

from __future__ import annotations

import numpy as np
from shapely import box, union_all


class SupportFootprint:
    """The grid cells a layer's support is laid in (``Layer.support_region``), kept as runs of cells along each
    row. ``shape()`` makes them one XY shape, once: bridges are kept off it, skirt and brim go round it. Making
    the shape of every layer costs up to 80 ms a layer (a 200 mm square of many islands), so it is left to
    whoever needs a layer's."""

    def __init__(self, base, mask):
        """``base``: the support grid (its ``lo`` corner and ``res`` cell size); ``mask``: its cells with
        support."""
        edges = np.diff(mask.astype(np.int8), axis=1, prepend=0, append=0)
        self.rows, self.start = np.where(edges == 1)
        self.end = np.where(edges == -1)[1]
        self.origin = (float(base.lo[0]), float(base.lo[1]))
        self.res = float(base.res)
        self._shape = None

    def shape(self):
        """The footprint as one shapely geometry (empty when no cell has support)."""
        if self._shape is None:
            x, y = self.origin
            res = self.res
            self._shape = union_all(
                box(x + self.start * res, y + self.rows * res, x + self.end * res, y + (self.rows + 1) * res)
            )
        return self._shape
