"""LeadShape — the height of a lead along its length: the same in three-axis and 4-axis work.

Each lead is an arc or a straight ramp, as the operation's two **Arc** boxes
say (in: off unless checked; out: on unless unchecked).

**A ramp** is straight: in at the Lead-in angle, from clear of the material
down onto the start of the path; out at the Lead-out angle (0: level).

**An arc** is tangent to the path where the cutter meets or leaves it, with
the lead's length as its radius, to LEAD_ARC_SHARE of that radius (beyond, an
arc is nearly straight up). In, it is used where the drop fits in that arc;
out, where the way out is at least that long. Else the lead is a ramp.

Where a lead runs (along the path, round a turn, straight on) is the
planner's own: EntryExitPlanner for three axes, RotaryLeads for four.
"""

from __future__ import annotations

import math

import numpy as np

from .cam_constants import LEAD_ARC_POINTS, LEAD_ARC_SHARE


class LeadShape:
    """How high a lead is along its length: see the module."""

    def __init__(self, radius, lead_angle, lead_out_angle, arcs=(False, True)):
        self.radius = max(float(radius), 1e-6)  # of an arc: the lead's length
        self.arc_in, self.arc_out = bool(arcs[0]), bool(arcs[1])
        self.slope_in = math.tan(math.radians(min(max(float(lead_angle), 0.1), 89.0)))
        self.slope_out = math.tan(math.radians(min(max(float(lead_out_angle or 0.0), 0.0), 89.0)))

    def arcs_in(self, drop):
        """Whether the lead in is an arc for a ``drop`` (asked for, and the drop fits in the arc)."""
        return self.arc_in and 0 < float(drop) <= self.arc_rise(LEAD_ARC_SHARE * self.radius)

    def arc_rise(self, distance):
        """How far an arc tangent to the path stands above it at ``distance`` (array) from where they meet."""
        reach = np.minimum(np.asarray(distance, float), self.radius)
        return self.radius - np.sqrt(self.radius**2 - reach**2)

    def in_length(self, drop):
        """How far the lead in runs to come down ``drop``: the arc's span for it, or the ramp's."""
        drop = max(float(drop), 0.0)
        if self.arcs_in(drop):
            return math.sqrt(self.radius**2 - (self.radius - drop) ** 2)
        return drop / self.slope_in

    def in_rise(self, distance, drop, length):
        """How far above the path's start the lead in is at ``distance`` (array) before it, coming down
        ``drop`` over ``length``."""
        distance = np.asarray(distance, float)
        if self.arcs_in(drop):
            return np.minimum(self.arc_rise(distance), drop)
        return drop * distance / max(float(length), 1e-12)

    def out_length(self, available):
        """How far the lead out runs where ``available`` mm of way out are there: the arc's span, or all of it."""
        return min(LEAD_ARC_SHARE * self.radius, max(float(available), 0.0))

    def arcs_out(self, available):
        """Whether the lead out is an arc there (else a ramp at the Lead-out angle)."""
        return self.arc_out and float(available) >= LEAD_ARC_SHARE * self.radius - 1e-9

    def out_rise(self, distance, available):
        """How far above where it leaves the path the lead out is at ``distance`` (array) along it."""
        distance = np.asarray(distance, float)
        if self.arcs_out(available):
            return self.arc_rise(distance)
        return distance * self.slope_out

    def out_distances(self, available):
        """The distances along the lead out its points are at (from 0): close enough to follow an arc."""
        length = self.out_length(available)
        count = LEAD_ARC_POINTS if self.arcs_out(available) else 1
        return np.linspace(0.0, length, count + 1)
