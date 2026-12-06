"""RotaryMotion — the moves of 4-axis passes: the stock turning under the cutter.

A pass arrives as one line of (X, Y, Z, degrees). The cutter goes to Safe Z
(above everything the turning stock sweeps), over the start while the stock
turns to the start angle, rapidly down to the pass's first point (which the
generator puts clear of the material), down onto the surface at the plunge
feed, along the pass, and straight up again.

**Feed.** The feed asked for is the speed of the cutter over the part's
surface. The F written for a move that turns is worked out from it for how the
controller reads F (:meth:`RotaryAxis.programmed`), no faster than the
machine's Max feed along XYZ nor than its rotary axis may turn. Moves the
generator found to be in air are fed at the machine's rapid feed, within the
same limits.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.gcode.number_text import format_number

from gcodeproducer.core.cam.planner.material_model import MaterialModel


class RotaryMotion:
    """Plans the moves of 4-axis passes for the motion planner that owns it, keeping the angle the stock is at."""

    def __init__(self, planner):
        self.planner = planner
        self.angle = 0.0  # degrees the stock is turned to
        self.passes = 0
        self.turned = 0.0  # degrees turned while cutting
        self.slowed = 0  # moves slowed for the rotary axis's top speed
        self.axis = None
        self.lifted = None  # where the last path lifted to, when not to Safe Z

    def layer(self, axis, paths, lift=None):
        """Plan every path of one layer; between them the cutter goes back at ``lift`` (program Z) when given,
        else at Safe Z.
        """
        self.axis = axis
        for n, path in enumerate(paths):
            points = np.asarray(path.points, float)
            if len(points) >= 2 and points.shape[1] == 4:
                last = n == len(paths) - 1
                self.path(axis, points, (path.moves.conditions, path.moves.phases), None if last else lift)

    def hold(self, index):
        """Before a layer of three-axis work at a held angle (RotaryIndex): at Safe Z, turn the stock to it (the
        nearest way round to that angle), and plan on the material as it lies there."""
        planner = self.planner
        self.axis = index.axis
        degrees = index.degrees + 360.0 * round((self.angle - index.degrees) / 360.0)
        if abs(degrees - self.angle) > 1e-9:
            if planner.position[2] < planner.safe_z - 1e-9:
                planner.rapid_z(planner.safe_z)
            self.move("rapid", index.axis, planner.position.copy(), degrees, rate=float(planner.rapid_feed))
        self.lifted = None
        planner.material = index.material(MaterialModel, planner.ctx.log)

    def path(self, axis, points, moves, lift=None):
        """One pass: to its start, down, along it, up (to ``lift`` when given, else to Safe Z). ``moves``: the
        cutting condition and the phase of each move (phases None: the first a plunge, the rest cuts)."""
        planner = self.planner
        conditions, phases = moves
        # The same place on the part is every 360 degrees: start at the turn nearest to where the stock is.
        degrees = points[:, 3] + 360.0 * round((self.angle - points[0, 3]) / 360.0)
        xyz = np.array([[float(format_number(v, 3)) for v in p] for p in points[:, :3]])
        degrees = np.array([float(format_number(v, 3)) for v in degrees])
        if planner.position[2] < planner.safe_z - 1e-9 and self.lifted is None:
            planner.rapid_z(planner.safe_z)
        over = np.r_[xyz[0, :2], planner.position[2]]
        self.move("rapid", axis, over, degrees[0], rate=float(planner.rapid_feed))
        planner.rapid_z(xyz[0, 2], comment="clear of the material before this pass")
        for i in range(1, len(xyz)):
            condition = conditions[i - 1] if i - 1 < len(conditions) else None
            phase = phases[i - 1] if phases else ("plunge" if i == 1 else "cut")
            if condition is not None and condition.regime == "air":  # through air: as fast as the axes go
                surface = float(planner.rapid_feed)
            else:
                surface = planner.policy.rate(phase, planner.feed, planner.lead, condition, plunge_base=planner.plunge)
            self.move(phase, axis, xyz[i], degrees[i], condition, surface, force=i <= 2)
            if phase != "plunge":
                self.turned += abs(degrees[i] - degrees[i - 1])
        self.lifted = None if lift is None else min(float(lift), planner.safe_z)
        planner.rapid_z(planner.safe_z if self.lifted is None else self.lifted)
        self.passes += 1

    def move(self, phase, axis, end, degrees, condition=None, surface=None, rate=None, force=False):
        """One move to ``end`` turning the stock to ``degrees``; ``surface`` is the feed wanted over the part."""
        planner = self.planner
        start = planner.position.copy()
        turn = float(degrees) - self.angle
        linear = float(np.linalg.norm(np.asarray(end, float) - start))
        if linear < 1e-9 and abs(turn) < 1e-9:
            return
        feature = "rapid"
        if phase != "rapid":
            rate = self.programmed(axis, start, end, turn, linear, surface)
            feature = planner.policy.feature(phase, condition)
        planner.add(
            phase,
            end,
            condition,
            rate,
            feature,
            force_feed=force,
            turn=(axis.letter, self.angle, float(degrees)),
        )
        self.angle = float(degrees)
        planner.samples += 1

    def programmed(self, axis, start, end, turn, linear, surface):
        """The F for a feed move: ``surface`` mm/min over the part, within the machine's limits."""
        above = max(0.0, (float(start[2]) + float(end[2])) / 2 - axis.centre[1])
        over_part = math.hypot(linear, math.radians(abs(turn)) * above)
        minutes = over_part / surface if over_part > 1e-9 else 0.0
        least = 0.0
        if axis.most > 0:
            least = abs(turn) / axis.most
        top = self.planner.policy.max_feed
        if top > 0:
            least = max(least, linear / top)
        if least > minutes + 1e-12:
            minutes = least
            self.slowed += 1
        if minutes <= 0:
            return surface
        return axis.programmed(linear, abs(turn), minutes)

    def finish(self):
        """Say what was planned."""
        if not self.passes:
            return
        log = self.planner.ctx.log
        axis = self.axis
        log(
            f"  4-axis: {self.passes} passes, {self.turned / 360:,.1f} turns of {axis.letter} while cutting; the stock "
            f"is left at {axis.letter}{self.angle:.3f}"
        )
        if self.slowed:
            log(
                f"  4-axis: {self.slowed} moves slowed below the feed asked for, to stay within the rotary axis's "
                "top speed or the machine's Max feed"
            )
