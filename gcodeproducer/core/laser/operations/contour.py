"""LaserContour — a relief or an image burnt in lines, the power of every move from the model under it.

The area is crossed in lines along X or Y, a line distance apart, back and
forth (meander), or in a spiral from its centre outwards whose turns are a
line distance apart (the CAM Contour's spiral, laid out flat, with its pass
round the edge of the area), and each line is burnt with the power the model's depth under
it gives (LaserDepth): full where the model is a whole depth of cut below the
pass, none where the pass above already reached it, the share between.

So where one depth of cut covers the model's whole relief, one pass burns an
image whose darkness follows the model's depth; with a smaller depth of cut
the relief is burnt in as many passes as it is deep, like a cutter going down
a Contour's depth bands.
"""

from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString

from gcodeproducer.core.cam.surface_band import SurfaceBand
from gcodeproducer.core.cam import surface_paths
from gcodeproducer.core.cam.surface_paths import selection_region

from gcodeproducer.core.laser.operations.flat_surface import FlatSurface
from gcodeproducer.core.cam.cam_constants import MAX_MOVES

from gcodeproducer.core.laser.laser_constants import LASER_PATTERNS, LASER_SPIRAL_STEP
from gcodeproducer.core.laser.operations.depth import LaserDepth


class LaserContour:
    """Plans the passes of a laser Contour over the selected area: see the module."""

    def __init__(self, op, selection, planning, beam):
        self.op = op
        self.region = selection_region(selection.loops, planning.ctx.log, op.name)
        self.pitch = float(op.laser.line_distance)
        if not self.pitch > 0 or not math.isfinite(self.pitch):
            raise ValueError(f"{op.name}: the distance between lines must be above zero")
        self.model = LaserDepth(planning.job, self.region.bounds, self.pitch, beam, op.laser.model_only)
        # A CAM Contour's pattern laid out flat (LASER_PATTERNS names its function), or lines of its own.
        pattern = getattr(surface_paths, LASER_PATTERNS[op.strategy]) if op.strategy in LASER_PATTERNS else None
        self.lines = self._pattern(pattern, beam, planning) if pattern else self._rows()

    def _rows(self):
        """The lines across the area, in order, back along every other one: each the two ends of its part
        inside the area."""
        minx, miny, maxx, maxy = self.region.bounds
        along_x = self.op.strategy != "raster_y"
        low, high = (miny, maxy) if along_x else (minx, maxx)
        count = max(1, int(math.floor((high - low) / self.pitch + 1e-9)))
        first = (low + high) / 2 - count * self.pitch / 2
        rows = []
        for i in range(count + 1):
            offset = min(max(first + i * self.pitch, low + 1e-6), high - 1e-6)
            line = LineString(
                [(minx - 1, offset), (maxx + 1, offset)] if along_x else [(offset, miny - 1), (offset, maxy + 1)]
            )
            hit = self.region.intersection(line)
            for piece in getattr(hit, "geoms", [hit]):
                if piece.geom_type == "LineString" and piece.length > 1e-6:
                    a, b = (np.asarray(c, float) for c in piece.coords[:: len(piece.coords) - 1])
                    if a[0 if along_x else 1] > b[0 if along_x else 1]:
                        a, b = b, a
                    rows.append(np.array([b, a] if i % 2 else [a, b]))
        return rows

    def _pattern(self, pattern, beam, planning):
        """A CAM Contour strategy's pattern over the area laid out flat, as polylines in order: the spiral from
        its centre outwards with the pass round its edge, or contours in the shape of its walls."""
        band = SurfaceBand(
            self.region,
            # (The pattern's own points: further apart than its lines where those are fine. Its power is
            # worked out every line distance along it all the same: LaserDepth.)
            FlatSurface(max(self.pitch, LASER_SPIRAL_STEP)),
            beam.spot / 2,
            self.pitch,
            0.0,
            log=planning.ctx.log,
            # (Each stretch inside the area is a path of its own, reached with the beam off: joined along the
            # edge of the area, as a cutter staying down is, the beam would burn that edge again at every turn.)
            stay_down=False,
        )
        return [np.asarray(path, float)[:, :2] for path in pattern(band)]

    def depth(self, top):
        """How far below ``top`` the model goes under the lines (0 where it is nowhere below it)."""
        lowest = min((self.model.lowest(line) for line in self.lines), default=math.inf)
        return max(0.0, top - lowest) if math.isfinite(lowest) else 0.0

    def paths(self, before, level):
        """The paths of the pass from the level ``before`` down to ``level`` (program Z), in order: each a Path
        with the share of the power of each of its moves."""
        paths, moves = [], 0
        for line in self.lines:
            for path in self.model.burnt(line, before, level):
                paths.append(path)
                moves += len(path.points) - 1
                if moves > MAX_MOVES["laser"]:
                    raise ValueError(f"{self.op.name}: too many moves; increase the distance between lines")
        return paths
