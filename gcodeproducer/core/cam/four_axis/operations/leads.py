"""RotaryLeads — leading a 4-axis pass in and out along its own path.

How high a lead is along its length is LeadShape's, the same as in three-axis
work (EntryExitPlanner): in by a straight ramp at the Lead-in angle, out by an
arc off the path where there is room, else a ramp at the Lead-out angle. Where
the lead runs is decided here.

**In.** Along the path the pass is about to cut. A spiral pass starts with a
full turn at one place along the axis, so its lead-in is on that turn, before
it (the same place on the part: the turn then cuts it at depth). A line along
the axis has nothing of the pass before it, so its lead-in comes along the
start of the line from the other direction, and the line then cuts forward
from its start.

**Out.** Along what it has just cut: on round the closing turn of a spiral,
back along a line.

Heights never go below the pass's own (which are never below the model).
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.lead_shape import LeadShape


class RotaryLeads:
    """Adds leads in and out to 4-axis pass lines of (along, angle, height, side): see the module."""

    def __init__(self, length, angles, spacing, arcs=(False, True)):
        self.shape = LeadShape(length, *angles, arcs)  # ``length``: the radius of its arcs
        self.spacing = max(float(spacing), 1e-3)  # mm between the points of a lead (the model's grid)

    def lead_in(self, line, entry):
        """The lead-in of ``line`` from ``entry`` (the height above the axis clear of the material): its points
        (N, as the line's) from where it starts to just before the line's first; none where it starts in air."""
        drop = float(entry) - float(line[0, 2])
        behind = self._behind(line)
        if drop <= 1e-6 or behind is None:
            return np.empty((0, line.shape[1]))
        reach = self._length(behind)
        span = self.shape.in_length(drop)
        if span > reach:  # no room for it (an arc, or the whole ramp): a ramp over what there is
            return self._ramp_in(behind, min(drop / self.shape.slope_in, reach), drop, float(line[0, 2]))
        if span <= 1e-6:
            return np.empty((0, line.shape[1]))
        at = np.linspace(0.0, span, max(2, math.ceil(span / self.spacing) + 1))
        return self._lead(behind, at, self.shape.in_rise(at, drop, span), float(line[0, 2]), True)

    def _ramp_in(self, behind, span, drop, height):
        """A straight ramp in over ``span`` of the path behind the line's start."""
        if span <= 1e-6:
            return np.empty((0, behind.shape[1]))
        at = np.linspace(0.0, span, max(2, math.ceil(span / self.spacing) + 1))
        return self._lead(behind, at, at * drop / span, height, True)

    def lead_out(self, line):
        """The lead-out of ``line``: its points (N, as the line's) after the line's last."""
        ahead = self._ahead(line)
        if ahead is None:
            return np.empty((0, line.shape[1]))
        available = self._length(ahead)
        span = self.shape.out_length(available)
        if span <= 1e-6:
            return np.empty((0, line.shape[1]))
        at = np.unique(np.r_[np.linspace(0.0, span, max(2, math.ceil(span / self.spacing) + 1)), span])
        return self._lead(ahead, at, self.shape.out_rise(at, available), float(line[-1, 2]), False)

    @staticmethod
    def _behind(line):
        """The path before the line's start, from its start outward (the same place on the part): the full turn
        it starts with, the last of it first and one turn back; or the start of the line itself."""
        along = line[:, 0]
        if len(line) < 2:
            return None
        if abs(along[1] - along[0]) <= 1e-9 and abs(line[1, 1] - line[0, 1]) > 1e-9:  # a turn
            end = int(np.flatnonzero(np.abs(along - along[0]) > 1e-9)[0]) - 1 if np.ptp(along) > 1e-9 else len(line) - 1
            shift = line[end, 1] - line[0, 1]
            if abs(abs(shift) - 2 * math.pi) > 1e-3:
                return None
            behind = line[end::-1].copy()
            behind[:, 1] -= shift
            return behind
        return line.copy()

    @staticmethod
    def _ahead(line):
        """The path after the line's end, from its end outward, over what it cut: on round the full turn it ends
        with, or back along the line."""
        along = line[:, 0]
        if len(line) < 2:
            return None
        if abs(along[-1] - along[-2]) <= 1e-9 and abs(line[-1, 1] - line[-2, 1]) > 1e-9:  # a turn
            moved = np.flatnonzero(np.abs(along - along[-1]) > 1e-9)
            start = int(moved[-1]) + 1 if len(moved) else 0
            shift = line[-1, 1] - line[start, 1]
            if abs(abs(shift) - 2 * math.pi) > 1e-3:
                return line[::-1].copy()
            ahead = line[start:].copy()
            ahead[:, 1] += shift
            return ahead
        return line[::-1].copy()

    @staticmethod
    def _distances(path):
        """Distance over the part from the path's first point to each (along, round it at its height, in
        height, to the side)."""
        step = np.diff(path, axis=0)
        round_ = step[:, 1] * np.maximum((path[1:, 2] + path[:-1, 2]) / 2, 0.0)
        return np.r_[0.0, np.cumsum(np.sqrt(step[:, 0] ** 2 + round_**2 + step[:, 2] ** 2 + step[:, 3] ** 2))]

    def _length(self, path):
        return float(self._distances(path)[-1])

    def _lead(self, path, at, rise, height, coming):
        """The points of ``path`` at the distances ``at`` from its start, ``rise`` above ``height`` (never below
        the path), in the order the cutter goes (coming in: from the far end to the start)."""
        distance = self._distances(path)
        points = np.column_stack([np.interp(at, distance, path[:, k]) for k in range(path.shape[1])])
        points[:, 2] = np.maximum(points[:, 2], height + rise)
        points = points[1:]  # (the first is the line's own end)
        return points[::-1] if coming else points
