"""LaserDepth — the power of a laser move from the model under it: how much of a pass's depth of cut is to go.

A pass takes a depth of cut: from the level the pass before it left down to its
own. Under each move the model's surface says how much of that is to go, as a
cutter going down depth by depth would find:

- the model is at or below the pass's level: all of it, full power (the power
  the operation asks for);
- the model is at or above the level the pass before left (the material is
  already down to the model there): nothing, the beam is off;
- between: the share of the depth of cut that is still above the model.

Where no model is under the beam nothing is there to stop at: full power on
every pass, or the beam off when only the model is wanted.

A path is burnt in its stretches with power: those at its ends without are
left out, and one longer than LASER_SKIP inside it is crossed as a rapid.
Both a laser Contour and a laser Pocket are burnt this way.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.drop_surface import DropSurface
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.settings.preferences import pref

from .laser_constants import LASER_LEAST_POWER, LASER_POWER_STEPS, LASER_SKIP


class LaserDepth:
    """The model's surface under the beam over an area, and the paths of a pass with the power it gives them."""

    def __init__(self, job, bounds, pitch, beam, model_only=False):
        """``bounds``: (min x, min y, max x, max y) of the area; ``pitch``: mm between the points a path's power
        is worked out at."""
        self.pitch, self.beam, self.model_only = float(pitch), beam, bool(model_only)
        minx, miny, maxx, maxy = bounds
        pad = beam.spot + 3 * self.pitch
        cells = int(pref(job, "stock_max_cells"))
        self.surface = DropSurface(job.mesh, (minx - pad, miny - pad), (maxx + pad, maxy + pad), self.pitch, cells)

    def sampled(self, points):
        """A polyline in moves no longer than the pitch: (its points, the model's height under the middle of
        each move; not finite where there is no model)."""
        points = np.asarray(points, float)[:, :2]
        length = np.linalg.norm(np.diff(points, axis=0), axis=1)
        count = np.maximum(1, np.ceil(length / self.pitch - 1e-9).astype(np.int64))
        owner = np.repeat(np.arange(len(length)), count)
        share = (np.arange(len(owner)) - np.repeat(np.cumsum(count) - count, count)) / count[owner]
        dense = np.vstack([points[owner] + share[:, None] * (points[owner + 1] - points[owner]), points[-1:]])
        middles = (dense[1:] + dense[:-1]) / 2
        return dense, self.surface.heights(middles, self.beam.spot / 2)

    def lowest(self, points):
        """The lowest the model is under a polyline (inf where there is none under it at all)."""
        model = self.sampled(points)[1]
        model = model[np.isfinite(model)]
        return float(model.min()) if len(model) else math.inf

    def burnt(self, points, before, level):
        """The Paths of a polyline in the pass from ``before`` down to ``level`` (program Z): its stretches with
        power, each with the share of the operation's power of each of its moves."""
        dense, model = self.sampled(points)
        step = max(before - level, 1e-9)
        share = np.clip((before - np.maximum(model, level)) / step, 0.0, 1.0)
        share[~np.isfinite(model)] = 0.0 if self.model_only else 1.0
        share = np.round(share * LASER_POWER_STEPS) / LASER_POWER_STEPS
        on = np.flatnonzero(share >= LASER_LEAST_POWER)
        if not len(on):
            return []
        length = np.linalg.norm(np.diff(dense, axis=0), axis=1)
        stretches, first = [], int(on[0])
        for a, b in zip(on, on[1:]):
            if b > a + 1 and float(length[a + 1 : b].sum()) > LASER_SKIP:
                stretches.append((first, int(a)))
                first = int(b)
        stretches.append((first, int(on[-1])))
        # Neighbouring moves are made one only where they have the same power and go the same way: a path may
        # turn (a wall contour, the edge of the area), and its corners are kept.
        move = np.diff(dense, axis=0)
        turns = np.abs(move[1:, 0] * move[:-1, 1] - move[1:, 1] * move[:-1, 0]) > 1e-9 * np.maximum(
            length[1:] * length[:-1], 1e-12
        )
        back = (move[1:] * move[:-1]).sum(axis=1) < 0
        paths = []
        for first, last in stretches:
            powers = share[first : last + 1]
            corner = (turns | back)[first:last]
            starts = np.flatnonzero(np.r_[True, (powers[1:] != powers[:-1]) | corner])
            kept = np.vstack([dense[first + starts], dense[last + 1 : last + 2]])
            paths.append(Path("cut", kept, power=powers[starts].astype(float)))
        return paths
