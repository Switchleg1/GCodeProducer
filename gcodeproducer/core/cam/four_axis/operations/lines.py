"""RotaryLines — the passes of a 4-axis Contour cut in lines along the turning axis.

The stock is turned to an angle and held while the cutter runs along the axis
following the model in Z; then it is turned on by a stepover (measured round
the outside of the stock) for the next line. Every depth pass cuts every line,
over the stretch of the axis where that depth still finds material.

With Meander the lines are cut both ways, joined at their ends by turning the
stock while the cutter follows the model there. Cut one way (Climb or
Conventional) the cutter lifts at the end of each line to clear of all the
material of the pass, goes back, and comes down at the start of the next.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.pass_rules import cutting
from gcodeproducer.core.cam.cam_constants import ROTARY_CUT_LEAST
from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_AIR_MARGIN

from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_CUT, ROTARY_FULL_WIDTH
from gcodeproducer.core.cam.four_axis.operations.passes import RotaryPasses


class RotaryLines(RotaryPasses):
    """4-axis Contour passes in lines along the turning axis (see the module): each a list of lines at a level."""

    def __init__(self, model, stock, span, cutter, pitch, sense, tolerance, meander, lazy=False):
        self.model, self.stock = model, stock
        self.radius, self.ball, self.leave = cutter
        self.sense, self.tolerance, self.meander, self.offset = sense, tolerance, meander, 0.0
        self.follow = None
        self.faces, self.done, self._ends, self._round, self._links = [], [], {}, None, {}
        low, high = span
        reach = max(float(stock.radius.max()), 1e-6)
        count = max(4, math.ceil(2 * math.pi * reach / pitch))  # a stepover apart round the outside of the stock
        self.columns = np.unique(np.round(np.arange(count) * model.columns / count).astype(np.int64))
        self.line_angle = sense * self.columns * model.turn  # in the order the stock turns
        rows = max(1, math.ceil((high - low) / model.step))
        self.along = np.linspace(low, high, rows + 1)
        # (lazy: the heights of a line are worked out when it is first wanted, see prepare.)
        self.height = np.full((len(self.columns), rows + 1), np.nan)
        self.before = np.full((len(self.columns), rows + 1), np.nan)
        self.cut_down = math.inf  # the lowest level a pass of these lines has cut everything down to
        if not lazy:
            self.prepare(np.arange(len(self.columns)))
        scallop = self.radius - math.sqrt(max(self.radius**2 - (pitch / 2) ** 2, 0.0)) if self.ball else 0.0
        self.air = scallop + 2 * tolerance + ROTARY_AIR_MARGIN
        # Samples a pass goes on beyond where it finds material, and the cutter reaches beyond where it is.
        self.reach = max(1, math.ceil(max(pitch, self.radius) / model.step))

    def prepare(self, lines):
        """Work out the heights of the model and of the stock along the ``lines`` (indices) not yet worked out.
        Where a pass of these lines has cut everything down to a level, the stock is no higher than that."""
        lines = np.asarray([k for k in lines if np.isnan(self.height[k, 0])], np.int64)
        if not len(lines):
            return
        places = np.broadcast_to(self.along, (len(lines), len(self.along)))
        angles = np.broadcast_to(self.line_angle[lines, None], places.shape)
        height = self._model(places.ravel(), angles.ravel()).reshape(places.shape)
        before = self._stock(places.ravel(), angles.ravel()).reshape(places.shape)
        self.height[lines] = height
        self.before[lines] = np.minimum(before, np.maximum(height, self.cut_down))

    def near(self, angles):
        """The lines nearest the angles ``angles`` (of the spiral's frame), indices."""
        column = np.mod(np.rint(np.asarray(angles, float) / (self.sense * self.model.turn)), self.model.columns)
        index = np.searchsorted(self.columns, column)
        below = np.clip(index - 1, 0, len(self.columns) - 1)
        above = index % len(self.columns)
        gap_above = np.mod(self.columns[above] - column, self.model.columns)
        gap_below = np.mod(column - self.columns[below], self.model.columns)
        return np.unique(np.where(gap_above < gap_below, above, below))

    @property
    def top(self):
        return float(self.before.max())

    @property
    def deepest(self):
        return float(self.height.min())

    def cut(self, level, only=None):
        """The pass at ``level``: ([(line, kinds, entry), ...], lift) with lift the height above the axis the
        cutter goes back at between lines (None: they are joined), or None where it finds no material. ``only``:
        the lines to cut (indices, worked out with prepare), every line if None.
        """
        lines = np.arange(len(self.columns)) if only is None else np.asarray(only, np.int64)
        target = self._target(level)
        found = cutting(target[lines], self.before[lines], ROTARY_CUT_LEAST).any(axis=0)
        if not found.any():
            return None
        places = np.flatnonzero(found)
        first = max(0, int(places[0]) - self.reach)
        last = min(len(self.along) - 1, int(places[-1]) + self.reach)
        span = slice(first, last + 1)
        above = self.radius if self.ball else 0.0
        if self.meander:
            out = [self._meander(target, first, last, level, lines)]
            lift = None
        else:
            # Above all the material the cutter can reach on its way back: the span, and a cutter's reach beyond.
            near = slice(max(0, first - self.reach), last + self.reach + 1)
            lift = float(np.nanmax(np.maximum(self.before[:, near], target[:, near]))) + above
            out = []
            for n, k in enumerate(lines):
                points, kinds = self._piece(
                    self.along[span],
                    np.full(last - first + 1, self.line_angle[k]),
                    target[k, span],
                    self.before[k, span],
                    ROTARY_FULL_WIDTH if n == 0 else ROTARY_CUT,
                )
                out.append(self.with_leads(points, kinds, self._clear, (n == 0, n == len(lines) - 1)))
        self.before[:, span] = np.minimum(self.before[:, span], target[:, span])
        self.done.append((first, last, None if self.follow else level))
        if not self.follow:
            self.cut_down = min(self.cut_down, level)
        return out, lift

    def _meander(self, target, first, last, level, lines):
        """The ``lines`` of a pass, both ways, joined at their ends round the stock: (line, kinds, entry)."""
        points, kinds = [], []
        for n, k in enumerate(lines):
            index = np.arange(first, last + 1)
            if n % 2:
                index = index[::-1]
            line, line_kinds = self._piece(
                self.along[index],
                np.full(len(index), self.line_angle[k]),
                target[k, index],
                self.before[k, index],
                ROTARY_FULL_WIDTH if n == 0 else ROTARY_CUT,
            )
            points.append(line if not points else line[1:])
            kinds.append(line_kinds)
            if n + 1 < len(lines):
                end, following = int(index[-1]), int(lines[n + 1])
                # (Following what an earlier operation left, the pass has no level: the turn goes at what the
                # pass leaves at the ends of the two lines.)
                at = float(target[[k, following], end].max()) if self.follow else level
                link, link_kinds = self._link(end, k, following, at)
                points.append(link[1:])
                kinds.append(link_kinds)
        return self.with_leads(np.vstack(points), np.concatenate(kinds), self._clear)

    def _link(self, index, k, following, level):
        """From line k to line ``following`` at the end ``index``: the stock turns while the cutter follows the
        model."""
        key = index, k, following
        if key not in self._links:
            columns = np.arange(self.columns[k], self.columns[following] + 1)
            angle = self.sense * columns * self.model.turn
            along = np.full(len(angle), self.along[index])
            self._links[key] = along, angle, self._model(along, angle)
        along, angle, height = self._links[key]
        return self._piece(along, angle, np.maximum(height, level), np.full(len(angle), np.inf), ROTARY_CUT)

    def _clear(self, along, angle, height):
        """How high to come down to at (along, angle) (on or near a line): clear of what is near it."""
        offset = np.mod(angle - self.line_angle, 2 * math.pi)
        k = int(np.argmin(np.minimum(offset, 2 * math.pi - offset)))
        index = int(np.clip(np.searchsorted(self.along, along), 0, len(self.along) - 1))
        return self._entry(k, index, height)

    def _entry(self, k, index, height):
        """How high above the axis to come down to at the start of line k: clear of what is near it."""
        lines = [(k - 1) % len(self.columns), k, (k + 1) % len(self.columns)]
        near = slice(max(0, index - self.reach), index + self.reach + 1)
        stands = float(np.nanmax(self.before[lines, near])) + (self.radius if self.ball else 0.0)
        return max(height, stands)
