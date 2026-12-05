"""LaserContour — a relief or an image burnt in lines, the power of every move from the model under it.

The area is crossed in lines along X or Y, a line distance apart, back and
forth (meander). A pass takes a depth of cut: it goes from the level the pass
before it left down to its own. Under each move the model's surface says how
much of that is to go:

- the model is at or below the pass's level: all of it, full power (the power
  the operation asks for);
- the model is at or above the level the pass before left: nothing, the beam
  is off;
- between: the share of the depth of cut that is still above the model.

So where one depth of cut covers the model's whole relief, one pass burns an
image whose darkness follows the model's depth; with a smaller depth of cut
the relief is burnt in as many passes as it is deep, like a cutter going down
a Contour's depth bands.

Where there is no model under the beam (the selected area reaches beyond it)
every pass burns at full power: nothing is there to stop at, as a cutter
would go on down to its last depth. With **Only over the model** checked the
beam is off there instead.

Stretches with the beam off at the ends of a line are left out, and one
longer than LASER_SKIP inside a line is crossed as a rapid.
"""

from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString

from gcodeproducer.core.cam.drop_surface import DropSurface
from gcodeproducer.core.cam.surface_paths import selection_region
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.settings.preferences import pref

from .laser_constants import LASER_LEAST_POWER, LASER_MAX_MOVES, LASER_POWER_STEPS, LASER_SKIP


class LaserContour:
    """Plans the passes of a laser Contour over the selected area: see the module."""

    def __init__(self, op, selection, planning, beam):
        self.op, self.planning, self.beam = op, planning, beam
        job = planning.job
        self.region = selection_region(selection.loops, planning.ctx.log, op.name)
        self.pitch = float(op.laser_line_distance)
        if not self.pitch > 0 or not math.isfinite(self.pitch):
            raise ValueError(f"{op.name}: the distance between lines must be above zero")
        minx, miny, maxx, maxy = self.region.bounds
        pad = beam.spot + 3 * self.pitch
        self.surface = DropSurface(
            job.mesh, (minx - pad, miny - pad), (maxx + pad, maxy + pad), self.pitch, int(pref(job, "stock_max_cells"))
        )
        self.rows = self._rows()

    def _rows(self):
        """The lines across the area, in order, each (start, end) of its part inside the area."""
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
                    rows.append((i, a, b))
        return rows

    def depth(self, top):
        """How far below ``top`` the model goes under the lines (0 where it is nowhere below it)."""
        lowest = top
        for _, a, b in self.rows:
            model = self._heights(a, b)[1]
            model = model[np.isfinite(model)]
            if len(model):
                lowest = min(lowest, float(model.min()))
        return max(0.0, top - lowest)

    def _heights(self, a, b):
        """(the points of a line every line distance, the model's height under the middle of each move)."""
        count = max(1, int(math.ceil(float(np.linalg.norm(b - a)) / self.pitch)))
        points = a + (b - a) * np.linspace(0.0, 1.0, count + 1)[:, None]
        middles = (points[1:] + points[:-1]) / 2
        return points, self.surface.heights(middles, self.beam.spot / 2)

    def paths(self, before, level):
        """The paths of the pass from the level ``before`` down to ``level`` (program Z), in order, back and
        forth: each a Path with the share of the power of each of its moves."""
        step = max(before - level, 1e-9)
        paths, moves = [], 0
        for index, a, b in self.rows:
            points, model = self._heights(a, b)
            share = np.clip((before - np.maximum(model, level)) / step, 0.0, 1.0)
            # No model under the beam: nothing to stop at (full power), or off when only the model is wanted.
            share[~np.isfinite(model)] = 0.0 if self.op.laser_model_only else 1.0
            share = np.round(share * LASER_POWER_STEPS) / LASER_POWER_STEPS
            on = share >= LASER_LEAST_POWER
            if not on.any():
                continue
            if index % 2:  # back along every other line
                points, share, on = points[::-1], share[::-1], on[::-1]
            for first, last in self._stretches(on, points):
                kept = self._merged(points[first : last + 2], share[first : last + 1])
                paths.append(kept)
                moves += len(kept.points) - 1
                if moves > LASER_MAX_MOVES:
                    raise ValueError(f"{self.op.name}: too many moves; increase the distance between lines")
        return paths

    def _stretches(self, on, points):
        """The stretches of moves of a line that are burnt, (first, last): off stretches at its ends are left
        out, and one longer than LASER_SKIP inside it ends a stretch."""
        index = np.flatnonzero(on)
        length = np.linalg.norm(np.diff(points, axis=0), axis=1)
        stretches, first = [], int(index[0])
        for a, b in zip(index, index[1:]):
            if b > a + 1 and float(length[a + 1 : b].sum()) > LASER_SKIP:
                stretches.append((first, int(a)))
                first = int(b)
        stretches.append((first, int(index[-1])))
        return stretches

    @staticmethod
    def _merged(points, share):
        """A Path of the points with neighbouring moves of the same power made one."""
        keep = np.r_[True, share[1:] != share[:-1]]
        starts = np.flatnonzero(keep)
        return Path("cut", np.vstack([points[starts], points[-1:]]), power=share[starts].astype(float))
