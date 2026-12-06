"""RotaryPartial — the outer passes of a 4-axis Contour in lines along the axis where the spiral would turn
mostly through air.

On a square block the first passes find material only at its corners: the
spiral would still turn the stock all the way round for every stepover along
the axis, its time set by how fast the rotary turns, most of it in air. While
lines along the axis, at only the angles where the pass finds material, take
less time than the spiral, the pass is cut in lines (one way, lifting
between them, in the order the stock turns); from the first pass that the
spiral does quicker, every pass is the spiral. A pass cut in lines takes
everything above its level, as the spiral would, so the spiral's passes
after it start from there.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_LINES_GAIN


class RotaryPartial:
    """A 4-axis Contour spiral (RotaryPasses) whose outer passes are cut in lines along the axis (RotaryLines,
    made when first wanted) where that is quicker: see the module."""

    def __init__(self, spiral, make_lines, rates):
        self.spiral = spiral
        self._make_lines = make_lines
        self._lines = None
        self.rates = rates  # RotaryRates
        self.in_lines = 0  # passes cut in lines
        self.spiral_from = False  # once a pass is a spiral, all the passes after it are

    follow = None  # (a first operation: passes go down from the top of the stock)

    @property
    def top(self):
        return self.spiral.top

    @property
    def deepest(self):
        return self.spiral.deepest

    def cut(self, level):
        """The pass at ``level``, as RotaryPasses.cut gives it: in lines where they are quicker."""
        spiral = self.spiral
        if self.spiral_from or not math.isfinite(level):
            self.spiral_from = True
            return spiral.cut(level)
        cuts = spiral.cutting(level)
        if not len(cuts):
            return None
        lines, wanted = self._wanted(cuts)
        first, last = (
            max(0, int(cuts[0]) - spiral.per_turn),
            min(len(spiral.along) - 1, int(cuts[-1]) + spiral.per_turn),
        )
        highest = float(spiral.before[first : last + 1].max())
        by_spiral = self._by_spiral(level, (last - first) / spiral.per_turn + 1, len(cuts) / (last - first + 1))
        # Each line: down onto it (from clear of the lines beside it: by a ramp at the lead-in feed, or straight
        # down at the plunge feed without leads), along at the feed, then up above everything, back and down at
        # the rapid feed.
        length = float(spiral.along[last] - spiral.along[first])
        rates = self.rates
        climb = max(highest - level, 0.0)
        down = up = 0.0
        if spiral.leads is not None and spiral.lead_modes[0] == "every":
            down = spiral.leads.shape.in_length(climb) / rates.lead
        else:
            down = climb / rates.plunge
        if spiral.leads is not None and spiral.lead_modes[1] == "every":
            up = spiral.leads.shape.out_length(length) / rates.feed
        by_lines = len(wanted) * (down + up + length / rates.feed + (length + 2 * climb) / rates.rapid)
        if by_lines >= ROTARY_LINES_GAIN * by_spiral:
            self.spiral_from = True
            return spiral.cut(level)
        lines.prepare(np.unique(np.r_[wanted, (wanted - 1) % len(lines.columns), (wanted + 1) % len(lines.columns)]))
        found = lines.cut(level, wanted)
        if found is None:
            self.spiral_from = True
            return spiral.cut(level)
        out, lift = found
        # Back above everything the pass may meet, round the whole stock (lines not cut were not looked at).
        lift = max(lift, highest + (spiral.radius if spiral.ball else 0.0))
        spiral.cut_elsewhere(level)
        self.in_lines += 1
        return out, lift

    def _by_spiral(self, level, turns, cutting):
        """Minutes the spiral pass takes: ``turns`` round at ``level``, cutting on the share ``cutting`` of them
        (at the feed), the rest through air (at the rapid feed), within the rotary's top speed and Max feed."""
        rates = self.rates
        round_ = 2 * math.pi * max(level, self.spiral.radius)
        slowest = max(
            360 / rates.turn if rates.turn > 0 else 0.0,
            self.spiral.pitch / rates.max_feed if rates.max_feed > 0 else 0.0,
        )
        cut = max(round_ / rates.feed, slowest)
        air = max(round_ / rates.rapid, slowest)
        return turns * (cutting * cut + (1 - cutting) * air)

    def _wanted(self, cuts):
        """The lines along the axis that cover where the spiral finds material (each with a line either side):
        (RotaryLines, their indices in the order the stock turns)."""
        if self._lines is None:
            self._lines = self._make_lines()
        lines = self._lines
        nearest = lines.near(self.spiral.angle[cuts])
        count = len(lines.columns)
        return lines, np.unique(np.r_[nearest, (nearest - 1) % count, (nearest + 1) % count])
