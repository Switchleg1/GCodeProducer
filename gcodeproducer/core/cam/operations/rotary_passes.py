"""RotaryPasses — the spiral passes of a 4-axis Contour, worked out on the points the cutter goes through.

Every pass follows the same spiral: at a given place along the axis the stock
is always turned to the same angle, so the heights of the model and of the
stock are found once, at those points, and every pass reads them. A pass is the
stretch of that spiral where it still finds material at its level, with a full
turn at each end.

What the cutter would rest on before a pass (``before``) starts as the uncut
stock and is lowered to each pass's heights where the pass went: a point the
pass goes through without coming below that, by more than the ridge a ball
leaves between turns, is in air.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import ROTARY_AIR_MARGIN, ROTARY_CUT_LEAST
from gcodeproducer.core.cam.surface_simplifier import simplify3d

from .operations_constants import ROTARY_AIR, ROTARY_CUT, ROTARY_FULL_WIDTH


def _round(turned):
    """How far an angle is from 0, the short way round (radians)."""
    return np.abs(np.mod(turned + math.pi, 2 * math.pi) - math.pi)


class RotaryPasses:
    """The spiral of a 4-axis Contour and its passes, each a line of (along the axis, angle, height above it)."""

    def __init__(self, model, stock, span, cutter, pitch, sense, tolerance):
        self.model, self.stock = model, stock  # RotarySurface of the model and of the uncut stock
        self.radius, self.ball, self.leave = cutter  # the cutter's radius, ball nose or not, stock to leave
        self.sense, self.tolerance = sense, tolerance
        low, high = span
        self.per_turn = model.columns
        count = max(1, math.ceil((high - low) / pitch * self.per_turn))
        step = np.arange(count + 1)
        self.along = low + (high - low) * step / count
        self.angle = sense * step * (2 * math.pi / self.per_turn)
        self._round = None
        self.height = self._model(self.along, self.angle)
        self.before = self._stock(self.along, self.angle)
        scallop = self.radius - math.sqrt(max(self.radius**2 - (pitch / 2) ** 2, 0.0)) if self.ball else 0.0
        self.air = scallop + 2 * tolerance + ROTARY_AIR_MARGIN  # how far above what it rests on a pass is in air
        self.done = []  # (first, last, level) of the passes made, for the turns at the ends
        self._ends = {}

    def _model(self, along, angle):
        return self.model.drop_at(along, angle, self.radius, self.ball) + self.leave

    def _stock(self, along, angle):
        """What the cutter rests on on the uncut stock. Away from its ends that depends on the angle alone, and
        every angle used is one of the grid's columns: those are looked up, found once.
        """
        stock = self.stock
        if self._round is None:
            axis, rows = stock.axis, stock.positions()
            margin = self.radius + 2 * stock.step
            inner = (max(axis.low, rows[0]) + margin, min(axis.high, rows[-1]) - margin)
            if inner[1] > inner[0]:
                middle = np.full(stock.columns, (inner[0] + inner[1]) / 2)
                table = stock.drop_at(middle, np.arange(stock.columns) * stock.turn, self.radius, self.ball)
            else:
                table = None
            self._round = inner, table
        (first, last), table = self._round
        out = np.empty(len(along))
        column = angle / stock.turn
        whole = np.rint(column)
        looked = (along >= first) & (along <= last) & (np.abs(column - whole) < 1e-6)
        if table is None:
            looked[:] = False
        out[looked] = table[whole[looked].astype(np.int64) % stock.columns]
        if not looked.all():
            out[~looked] = stock.drop_at(along[~looked], angle[~looked], self.radius, self.ball)
        return out

    @property
    def top(self):
        """The highest the cutter rests on the uncut stock along the spiral."""
        return float(self.before.max())

    @property
    def deepest(self):
        """The lowest the cutter comes on the model along the spiral."""
        return float(self.height.min())

    def cut(self, level):
        """The pass at ``level`` (height above the axis; -inf: down to the model): (line (N, 3), the kind of each
        of its N - 1 moves), or None where it would find no material.
        """
        target = np.maximum(self.height, level)
        cuts = np.flatnonzero(target < self.before - ROTARY_CUT_LEAST)
        if not len(cuts):
            return None
        # The spiral finds material at one angle for each place along the axis: within a turn of where it last
        # (or first) does there may be some at other angles, so the pass goes a turn further (in air if not).
        first = max(0, int(cuts[0]) - self.per_turn)
        last = min(len(target) - 1, int(cuts[-1]) + self.per_turn)
        pieces = [
            self._turn(first, level, -1),
            self._piece(
                self.along[first : last + 1],
                self.angle[first : last + 1],
                target[first : last + 1],
                self.before[first : last + 1],
                ROTARY_CUT,
            ),
            self._turn(last, level, 1),
        ]
        line = np.vstack([pieces[0][0]] + [piece[0][1:] for piece in pieces[1:]])
        entry = self.left_near(float(line[0, 0]), float(line[0, 1]), float(line[0, 2]))
        self.before[first : last + 1] = np.minimum(self.before[first : last + 1], target[first : last + 1])
        self.done.append((first, last, level))
        return line, np.concatenate([piece[1] for piece in pieces]), entry

    def left_near(self, along, angle, height):
        """The most any material can stand above the axis under a cutter at (along, angle), ``height`` being where
        it is to go down to.

        What a pass leaves where its cutter went over is at most its tip there (a ball nose: plus its radius,
        beside its middle); what no pass has been over yet is the stock. "Before" is not enough to go down to: it
        is what the cutter rests on at each point of the spiral, and beside a point another point's cutter may
        have been held up higher by something further on.
        """
        reach = 2 * self.radius + self.model.step
        lean = math.asin(min(1.0, self.radius / max(height, self.radius)))
        near = np.flatnonzero(np.abs(self.along - along) <= reach)
        near = near[_round(self.angle[near] - angle) <= lean + 2 * self.model.turn]
        above = self.radius if self.ball else 0.0
        most = height
        for n in near:
            for first, last, level in reversed(self.done):
                if first <= int(n) <= last:
                    most = max(most, max(float(self.height[n]), level) + above)
                    break
            else:
                most = max(most, float(self.before[n]) + above)
        for index, (along_end, angle_end, height_end, _) in self._ends.items():
            if abs(along_end[0] - along) > reach:
                continue
            close = _round(angle_end - angle) <= lean + 2 * self.model.turn
            for first, last, level in reversed(self.done):
                if index in (first, last):
                    if close.any():
                        most = max(most, float(np.maximum(height_end[close], level).max()) + above)
                    break
        return most

    def _turn(self, index, level, side):
        """The full turn at one end of a pass: before the spiral (side -1) or after it (+1), at the spiral's
        place along the axis at ``index``.
        """
        if index not in self._ends:
            share = np.arange(self.per_turn + 1) / self.per_turn
            angle = self.angle[index] + self.sense * 2 * math.pi * (share - 1 if side < 0 else share)
            along = np.full(len(angle), self.along[index])
            self._ends[index] = along, angle, self._model(along, angle), self._stock(along, angle)
        along, angle, height, stock = self._ends[index]
        before = stock
        for first, last, done in self.done:  # the passes before this one that went past this place
            if first <= index <= last:
                before = np.minimum(before, np.maximum(height, done))
        kind = ROTARY_FULL_WIDTH if side < 0 else ROTARY_CUT
        return self._piece(along, angle, np.maximum(height, level), before, kind)

    def _piece(self, along, angle, height, before, kind):
        """A stretch of a pass, thinned to the tolerance in runs of moves of the same kind: (points, kinds)."""
        air = (height >= before + self.air)[1:] & (height >= before + self.air)[:-1]
        kinds = np.where(air, ROTARY_AIR, kind)
        edges = np.flatnonzero(np.diff(kinds)) + 1
        starts, ends = np.r_[0, edges], np.r_[edges, len(kinds)]
        swing = max(float(self.stock.radius.max()), 1e-6)  # an angle is measured as the arc it is at the stock
        points, out = [], []
        for a, b in zip(starts, ends):
            run = np.column_stack([along[a : b + 1], angle[a : b + 1] * swing, height[a : b + 1]])
            kept = simplify3d(run, self.tolerance)
            kept[:, 1] /= swing
            points.append(kept if not points else kept[1:])
            out.extend([int(kinds[a])] * (len(kept) - 1))
        return np.vstack(points), np.asarray(out, int)
