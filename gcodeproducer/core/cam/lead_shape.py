"""LeadShape — the height of a lead along its length: the same in three-axis and 4-axis work.

**In:** a straight ramp at the Lead-in angle, from clear of the material down
onto the start of the path.

**Out:** an arc off the path, tangent to it where the cutter leaves and of the
lead's length as its radius, where the way out is at least that long (to
LEAD_ARC_SHARE of its radius: beyond that an arc is nearly straight up).
Where it is shorter, a straight ramp at the Lead-out angle (0: level).

Where a lead runs (along the path, round a turn, straight on) is the
planner's own: EntryExitPlanner for three axes, RotaryLeads for four.
"""

from __future__ import annotations

import math

import numpy as np

from .cam_constants import LEAD_ARC_POINTS, LEAD_ARC_SHARE


class LeadShape:
    """How high a lead is along its length: see the module."""

    def __init__(self, radius, lead_angle, lead_out_angle):
        self.radius = max(float(radius), 1e-6)  # of the arc out: the lead's length
        self.slope_in = math.tan(math.radians(min(max(float(lead_angle), 0.1), 89.0)))
        self.slope_out = math.tan(math.radians(min(max(float(lead_out_angle or 0.0), 0.0), 89.0)))

    def in_length(self, drop):
        """How far a ramp in runs to come down ``drop``."""
        return max(float(drop), 0.0) / self.slope_in

    def out_length(self, available):
        """How far the lead out runs where ``available`` mm of way out are there: the arc's span, or all of it."""
        return min(LEAD_ARC_SHARE * self.radius, max(float(available), 0.0))

    def arcs_out(self, available):
        """Whether the lead out is an arc there (else a ramp at the Lead-out angle)."""
        return float(available) >= LEAD_ARC_SHARE * self.radius - 1e-9

    def out_rise(self, distance, available):
        """How far above where it leaves the path the lead out is at ``distance`` (array) along it."""
        distance = np.asarray(distance, float)
        if self.arcs_out(available):
            reach = np.minimum(distance, self.radius)
            return self.radius - np.sqrt(self.radius**2 - reach**2)
        return distance * self.slope_out

    def out_distances(self, available):
        """The distances along the lead out its points are at (from 0): close enough to follow an arc."""
        length = self.out_length(available)
        count = LEAD_ARC_POINTS if self.arcs_out(available) else 1
        return np.linspace(0.0, length, count + 1)
