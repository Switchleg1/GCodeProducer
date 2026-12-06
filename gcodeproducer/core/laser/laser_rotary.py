"""LaserRotary — Laser 4D: a Contour burnt round turning material, the power of every move from the model.

The material turns about the axis (A or B, through the middle of the stock, as
in CAM 4-axis work) under a beam that points at the axis. The model is read as
how far it reaches from the axis in each direction; the material, as how far
the stock does. A pass takes a depth of cut off the stock's surface, and under
each move the model says how much of that is to go, exactly as a three-axis
laser Contour does (LaserContour): full power where the model is a whole depth
of cut below the pass, none where the pass above already reached it.

**Lines along the axis** are burnt back and forth, the material turned by a
line distance (measured round the outside of the stock) between them.
**Lines around the axis** are full turns, a line distance apart along it; the
material keeps turning the same way.

With a Z axis the head follows the stock's surface (a block's corners pass
higher than its flats) down by the depth of each pass; without one Z is never
written.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.rotary_axis import RotaryAxis
from gcodeproducer.core.cam.rotary_surface import RotarySurface
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.settings.preferences import pref

from gcodeproducer.core.cam.cam_constants import MAX_MOVES

from .laser_constants import LASER_LEAST_POWER, LASER_POWER_STEPS, LASER_SKIP


class LaserRotary:
    """Plans the passes of a laser Contour round turning material: see the module."""

    def __init__(self, op, planning, beam):
        job = planning.job
        self.op, self.beam = op, beam
        self.axis = axis = RotaryAxis.of(planning.setup, job.machine)
        if axis is None:
            raise ValueError("Laser 4D needs allocated material: it turns about the middle of the stock")
        self.pitch = float(op.laser_line_distance)
        if not self.pitch > 0 or not math.isfinite(self.pitch):
            raise ValueError(f"{op.name}: the distance between lines must be above zero")
        along, _, _ = axis.polar(job.mesh.vertices)
        self.low, self.high = max(float(along.min()), axis.low), min(float(along.max()), axis.high)
        if self.high - self.low < 1e-6:
            raise ValueError(f"{op.name}: the model does not lie along the stock's turning axis")
        cells = int(pref(job, "stock_max_cells"))
        self.model = RotarySurface.of_mesh(job.mesh, axis, self.low, self.high, self.pitch, cells)
        self.around = op.strategy == "around"
        count = max(1, int(math.ceil((self.high - self.low) / self.pitch)))
        # Along the axis, at the middles of the model's rows (at its very ends there is no surface to read).
        self.places = self.low + (np.arange(count) + 0.5) * (self.high - self.low) / count
        turns = max(8, int(math.ceil(2 * math.pi * axis.swing / self.pitch)))
        self.angles = np.arange(turns) * (2 * math.pi / turns)  # round it

    def lines(self):
        """The lines in order: (along places, angles in radians) of the points of each. Along the axis: back and
        forth, the material turning on between lines. Around it: full turns, always the same way."""
        if self.around:
            full = np.r_[self.angles, 2 * math.pi]
            for k, place in enumerate(self.places):
                yield np.full(len(full), place), full + 2 * math.pi * k
        else:
            for k, angle in enumerate(self.angles):
                places = self.places if k % 2 == 0 else self.places[::-1]
                yield places, np.full(len(places), angle)

    def depth(self):
        """The most the model is below the stock's surface, anywhere."""
        deepest = 0.0
        for places, angles in self.lines():
            below = self.axis.stock_radius(angles) - self._model(places, angles)
            deepest = max(deepest, float(below.max()))
        return max(0.0, deepest)

    def _model(self, places, angles):
        """How far the model reaches from the axis under the beam at each point."""
        return self.model.drop_at(places, angles, self.beam.spot / 2, False)

    def paths(self, number, step):
        """The paths of pass ``number`` (from 1), a depth of cut ``step``: each a Path of (X, Y, Z, degrees)
        points with the share of the power of each of its moves."""
        axis, paths, moves = self.axis, [], 0
        for places, angles in self.lines():
            stock = axis.stock_radius(angles)
            before, level = stock - (number - 1) * step, stock - number * step
            model = self._model(places, angles)
            at_ends = np.clip((before - np.maximum(model, level)) / step, 0.0, 1.0)
            share = np.round((at_ends[1:] + at_ends[:-1]) / 2 * LASER_POWER_STEPS) / LASER_POWER_STEPS
            on = share >= LASER_LEAST_POWER
            if not on.any():
                continue
            points = np.column_stack([axis.tip(places, before), np.degrees(angles)])
            for first, last in self._stretches(on, places, angles, stock):
                keep = np.r_[True, share[first + 1 : last + 1] != share[first:last]]
                starts = first + np.flatnonzero(keep)
                kept = np.vstack([points[starts], points[last + 1 : last + 2]])
                paths.append(Path("cut", kept, power=share[starts].astype(float)))
                moves += len(kept) - 1
                if moves > MAX_MOVES["laser"]:
                    raise ValueError(f"{self.op.name}: too many moves; increase the distance between lines")
        return paths

    @staticmethod
    def _stretches(on, places, angles, stock):
        """The stretches of moves of a line that are burnt, (first, last): off stretches at its ends are left
        out, and one longer than LASER_SKIP (over the stock's surface) inside it ends a stretch."""
        index = np.flatnonzero(on)
        length = np.hypot(np.diff(places), np.diff(angles) * (stock[1:] + stock[:-1]) / 2)
        stretches, first = [], int(index[0])
        for a, b in zip(index, index[1:]):
            if b > a + 1 and float(length[a + 1 : b].sum()) > LASER_SKIP:
                stretches.append((first, int(a)))
                first = int(b)
        stretches.append((first, int(index[-1])))
        return stretches
