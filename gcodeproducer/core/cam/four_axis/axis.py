"""RotaryAxis — where the stock turns in 4-axis work, and the arithmetic of turning.

The stock turns about a line through the middle of its cross-section, along X
(the axis is then called A) or along Y (B). The cutter stays above that line,
pointing down at it; the program's Z is the height of its tip, the rotary word
the angle the stock has been turned to.

**Sense of the angle.** A positive angle is a right-handed turn of the cutter
about the positive axis as seen from the part (ISO 841): the cutter at angle
``t`` is over the part's surface that lay at angle ``t`` from straight up,
towards -Y for A and towards +X for B, before anything turned.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from gcodeproducer.core.cam.cam_constants import ROTARY_AXES
from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_MARK, ROTARY_MARK_LEAST, ROTARY_WIRE_SIDES


@dataclass(frozen=True)
class RotaryAxis:
    """The turning axis of a 4-axis setup: its letter, where it lies, and the stock that turns about it."""

    letter: str  # the word written in the program: A (about X) or B (about Y)
    along: int  # 0: the axis lies along X; 1: along Y
    centre: tuple  # (the other horizontal coordinate, Z) of the axis line
    low: float  # the ends of the stock along the axis
    high: float
    half: tuple  # half the stock's size across the axis: (sideways, in Z)
    round: bool  # a round bar (its diameter is twice half[0]); otherwise a rectangular block
    feed: str = "combined"  # how the controller reads F on a move that turns (ROTARY_FEEDS)
    most: float = 0.0  # degrees a minute the axis may turn at; 0: no limit

    @classmethod
    def of(cls, setup, machine=None):
        """The axis of ``setup``, or None when it is not 4-axis work or has no stock to turn."""
        return cls.of_stock(getattr(setup, "stock", None), getattr(setup, "rotary", ""), machine)

    @classmethod
    def of_stock(cls, stock, key, machine=None):
        """The axis ``key`` ('a' or 'b') of ``stock``, or None when there is none or no stock to turn."""
        if key not in ROTARY_AXES or stock is None or not stock.allocated:
            return None
        letter, along = ROTARY_AXES[key]
        lo, hi = stock.bounds
        side = 1 - along
        half = (float(hi[side] - lo[side]) / 2, float(hi[2] - lo[2]) / 2)
        round_bar = stock.shape == "cylinder"
        if round_bar:
            half = (min(half), min(half))
        return cls(
            letter,
            along,
            (float(lo[side] + hi[side]) / 2, float(lo[2] + hi[2]) / 2),
            float(lo[along]),
            float(hi[along]),
            half,
            round_bar,
            str(machine.get("rotary_feed", "combined")) if machine is not None else "combined",
            max(0.0, float(machine.get("rotary_max_rate", 0) or 0)) if machine is not None else 0.0,
        )

    @property
    def side(self):
        """The horizontal coordinate across the axis: 1 (Y) for A, 0 (X) for B."""
        return 1 - self.along

    @property
    def sign(self):
        """Which way sideways a positive angle leans: -1 for A, +1 for B."""
        return -1.0 if self.along == 0 else 1.0

    @property
    def swing(self):
        """The radius the turning stock sweeps: nothing of it is further from the axis."""
        return self.half[0] if self.round else math.hypot(*self.half)

    @property
    def top(self):
        """The highest Z the turning stock reaches."""
        return self.centre[1] + self.swing

    def stock_radius(self, angle):
        """How far the stock reaches from the axis towards ``angle`` (radians, of the part)."""
        angle = np.asarray(angle, float)
        if self.round:
            return np.full(angle.shape, self.half[0])
        with np.errstate(divide="ignore"):
            return np.minimum(self.half[0] / np.abs(np.sin(angle)), self.half[1] / np.abs(np.cos(angle)))

    def polar(self, points):
        """``points`` (N, 3) of the part as (along the axis, angle in radians from 0 to 2 pi, distance from it)."""
        points = np.asarray(points, float)
        side = points[:, self.side] - self.centre[0]
        up = points[:, 2] - self.centre[1]
        return points[:, self.along], np.mod(np.arctan2(self.sign * side, up), 2 * math.pi), np.hypot(side, up)

    def tip(self, along, radius, offset=0.0):
        """Program XYZ of a cutter tip ``radius`` above the axis at ``along`` (arrays give (N, 3)), ``offset`` to
        the side in the sense the angle grows (see :meth:`polar`)."""
        along, radius = np.broadcast_arrays(np.asarray(along, float), np.asarray(radius, float))
        out = np.empty(along.shape + (3,))
        out[..., self.along] = along
        out[..., self.side] = self.centre[0] + self.sign * offset
        out[..., 2] = self.centre[1] + radius
        return out

    def on_part(self, points, degrees):
        """Where program positions ``points`` (N, 3) are on the part, the stock being turned to ``degrees``."""
        points = np.asarray(points, float)
        turn = np.radians(np.asarray(degrees, float))
        side = points[..., self.side] - self.centre[0]
        up = points[..., 2] - self.centre[1]
        cos, sin = np.cos(turn), self.sign * np.sin(turn)
        out = points.copy()
        out[..., self.side] = self.centre[0] + side * cos + up * sin
        out[..., 2] = self.centre[1] - side * sin + up * cos
        return out

    def ring(self, along, radius, count=96):
        """A closed circle of ``radius`` about the axis at ``along``: (count + 1, 3) points."""
        angle = np.linspace(0.0, 2 * math.pi, count + 1)
        out = np.empty((count + 1, 3))
        out[:, self.along] = along
        out[:, self.side] = self.centre[0] + radius * np.sin(angle)
        out[:, 2] = self.centre[1] + radius * np.cos(angle)
        return out

    def mark(self):
        """The turning axis drawn on the stock, as line segments (2N, 3): at each end of the stock a circle about
        the axis with a cross through its middle, and the axis itself from end to end and a little beyond.
        """
        radius = max(ROTARY_MARK_LEAST, ROTARY_MARK * min(self.half))
        lines = []
        for along in (self.low, self.high):
            ring = self.ring(along, radius)
            lines.extend((ring[k], ring[k + 1]) for k in range(len(ring) - 1))
            for quarter in (0, len(ring) // 4):  # the cross: twice the circle's width, upright and level
                a, b = ring[quarter], ring[quarter + len(ring) // 2]
                lines.append((a + (a - b) / 2, b + (b - a) / 2))
        lines.append((self.tip(self.low - 2 * radius, 0.0), self.tip(self.high + 2 * radius, 0.0)))
        return np.asarray(lines, float).reshape(-1, 3)

    def wire(self):
        """A round bar as line segments (2N, 3): its two end circles and lines along it. Empty for a block."""
        if not self.round:
            return np.empty((0, 3))
        ends = [self.ring(along, self.half[0], ROTARY_WIRE_SIDES) for along in (self.low, self.high)]
        lines = [(ring[k], ring[k + 1]) for ring in ends for k in range(ROTARY_WIRE_SIDES)]
        lines.extend((ends[0][k], ends[1][k]) for k in range(0, ROTARY_WIRE_SIDES, ROTARY_WIRE_SIDES // 8))
        return np.asarray(lines, float).reshape(-1, 3)

    def skin(self):
        """A round bar as triangles (3N, 3): its side and both ends. Empty for a block."""
        if not self.round:
            return np.empty((0, 3))
        a, b = (self.ring(along, self.half[0], ROTARY_WIRE_SIDES) for along in (self.low, self.high))
        centres = self.tip(self.low, 0.0), self.tip(self.high, 0.0)
        faces = []
        for k in range(ROTARY_WIRE_SIDES):
            faces.extend((a[k], b[k], b[k + 1], a[k], b[k + 1], a[k + 1]))
            faces.extend((centres[0], a[k], a[k + 1], centres[1], b[k + 1], b[k]))
        return np.asarray(faces, float).reshape(-1, 3)

    def turns(self, program, sim):
        """Degrees this axis stands at before and after each line of ``program`` (absolute angles; ``sim`` its
        simulation).
        """
        after = np.zeros(len(program.lines))
        angle = 0.0
        for i, line in enumerate(program.lines):
            if sim.motion[i] and self.letter in line.params:
                angle = float(line.params[self.letter])
            after[i] = angle
        before = np.r_[0.0, after[:-1]] if len(after) else after
        return before, after

    def minutes(self, linear, degrees, programmed):
        """How long a move takes that goes ``linear`` mm in XYZ while turning ``degrees``, at F ``programmed``.

        'combined': the controller measures the move over all its axes together, a degree counting as a
        millimetre (GRBL, grblHAL, FluidNC). 'linear': over XYZ alone, the turn keeping pace; a move that
        only turns is in degrees a minute (LinuxCNC, Mach).
        """
        if self.feed == "combined":
            return math.hypot(linear, degrees) / programmed
        return (linear if linear > 1e-9 else abs(degrees)) / programmed

    def programmed(self, linear, degrees, minutes):
        """The F to write so that the move takes ``minutes`` (see :meth:`minutes`)."""
        if self.feed == "combined":
            return math.hypot(linear, degrees) / minutes
        return (linear if linear > 1e-9 else abs(degrees)) / minutes

    def describe(self):
        """The axis in words, for the program header and the log."""
        other = "XY"[self.side]
        return (
            f"{self.letter} axis along {'XY'[self.along]} at {other}{self.centre[0]:.3f} Z{self.centre[1]:.3f}, "
            f"stock from {'XY'[self.along]}{self.low:.3f} to {'XY'[self.along]}{self.high:.3f}, "
            f"swing radius {self.swing:.3f}"
        )
