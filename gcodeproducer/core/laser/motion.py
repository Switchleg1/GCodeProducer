"""LaserMotion — where the head of a laser program goes: its moves' lengths, the feed of a turning move, the angle
the material is turned to, and whether it all stays inside the machine's work area.

A beam has no entries, links or collisions to plan: its motion is the paths as planned, joined by rapids. This
is what the program writer (LaserProgram) asks of each move before it writes it.
"""

from __future__ import annotations

import math

import numpy as np


class LaserMotion:
    """The head's way through a laser program (see the module): owned by LaserProgram."""

    def __init__(self, job, axis):
        """``axis``: the RotaryAxis of Laser 4D work, else None."""
        self.job, self.axis = job, axis
        self.low = np.full(2, np.inf)
        self.high = np.full(2, -np.inf)
        self.burnt = self.travelled = 0.0
        self.at = None  # where the head is (XY), once it has been anywhere
        self.turned = 0.0  # degrees the material is turned to

    def reach(self, point, length=0.0, burning=False):
        """The head goes to ``point`` (XY), ``length`` mm over the work with the beam on or off."""
        if burning:
            self.burnt += length
        else:
            self.travelled += length
        self.at = np.asarray(point, float)
        self.low, self.high = np.minimum(self.low, self.at), np.maximum(self.high, self.at)

    def towards(self, point):
        """How far ``point`` (XY) is from where the head is (0 before it has been anywhere)."""
        return float(np.linalg.norm(np.asarray(point, float) - self.at)) if self.at is not None else 0.0

    def unwound(self, points):
        """Laser 4D: a path of (X, Y, Z, degrees) points started at the turn nearest to where the material is (the
        same place on the part is every 360 degrees); the material is then turned to its end."""
        points = points + [0.0, 0.0, 0.0, 360.0 * round((self.turned - points[0, 3]) / 360.0)]
        self.turned = float(points[-1, 3])
        return points

    def turning_move(self, a, q, feed, z):
        """Laser 4D: a move from ``a`` to ``q`` (X, Y, Z, degrees; ``z``: the machine has a Z axis): (its length
        over the surface, the F that makes the beam go at ``feed`` over it within the rotary's top speed)."""
        axis = self.axis
        turn = float(q[3] - a[3])
        linear = float(np.linalg.norm(q[: 3 if z else 2] - a[: 3 if z else 2]))
        above = max(0.0, (a[2] + q[2]) / 2 - axis.centre[1])
        over = math.hypot(float(abs(q[axis.along] - a[axis.along])), math.radians(abs(turn)) * above)
        minutes = max(over / feed, abs(turn) / axis.most if axis.most > 0 else 0.0)
        return over, (round(axis.programmed(linear, abs(turn), minutes), 1) if minutes > 0 else feed)

    def check_area(self, log=None):
        """Warn where the program goes beyond the machine's work area (X and Y from 0)."""
        job = self.job
        if not np.all(np.isfinite(self.low)):
            return
        size = np.array([float(job.m("work_x", 0) or 0), float(job.m("work_y", 0) or 0)])
        for k, axis in enumerate("XY"):
            if size[k] <= 0:
                continue
            if self.low[k] < -1e-6 or self.high[k] > size[k] + 1e-6:
                warning = (
                    f"The program goes from {axis}{self.low[k]:.3f} to {axis}{self.high[k]:.3f}, beyond the "
                    f"machine's work area ({axis}0 to {axis}{size[k]:g}). Move the material or the model."
                )
                job.warnings.append(warning)
                if log:
                    log("WORK AREA WARNING: " + warning)
