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

from gcodeproducer.core.cam.pass_rules import cutting, stretches
from gcodeproducer.core.cam.cam_constants import ROTARY_CUT_LEAST, ROTARY_FOLLOW_GAP
from gcodeproducer.core.cam.four_axis.four_axis_constants import (
    ROTARY_AIR_MARGIN,
    ROTARY_CHECK_NARROWER,
    ROTARY_REACH_ACROSS,
    ROTARY_REACH_EASE,
    ROTARY_REACH_STEP,
    ROTARY_SQUARE_STEP,
)
from gcodeproducer.core.cam.surface_simplifier import simplify3d

from gcodeproducer.core.cam.four_axis.four_axis_constants import (
    ROTARY_AIR,
    ROTARY_CUT,
    ROTARY_FULL_WIDTH,
    ROTARY_LEAD_IN,
    ROTARY_LEAD_OUT,
)


def _round(turned):
    """How far an angle is from 0, the short way round (radians)."""
    return np.abs(np.mod(turned + math.pi, 2 * math.pi) - math.pi)


class RotaryPasses:
    """The spiral of a 4-axis Contour and its passes, each a line of (along the axis, angle, height above it, how
    far the cutter is to the side of the axis)."""

    def __init__(self, model, stock, span, cutter, pitch, sense, tolerance):
        self.model, self.stock = model, stock  # the model (RotaryDrop) and the stock as placed (RotarySurface)
        self.offset = 0.0  # (the cutter over the axis: see RotaryDrop.drop_at)
        self.radius, self.ball, self.leave = cutter  # the cutter's radius, ball nose or not, stock to leave
        self.sense, self.tolerance = sense, tolerance
        low, high = span
        self.per_turn = model.columns
        self.pitch = pitch  # along the axis a turn
        count = max(1, math.ceil((high - low) / pitch * self.per_turn))
        step = np.arange(count + 1)
        self.along = low + (high - low) * step / count
        self.angle = sense * step * (2 * math.pi / self.per_turn)
        self._round = None
        self.height = self._model(self.along, self.angle)
        self.before = self._stock(self.along, self.angle)
        # After an earlier operation: each pass takes this much off what is left, wherever it is (None: passes
        # at levels down from the top of the stock).
        self.follow = None
        self._end_left = {}  # (following) what the passes so far left at the turns at their ends
        self.side = np.zeros(count + 1)  # Reach into crevices: how far to the side the cutter goes at each point
        self.turned = self.angle.copy()  # and the angle the stock is turned to there
        scallop = self.radius - math.sqrt(max(self.radius**2 - (pitch / 2) ** 2, 0.0)) if self.ball else 0.0
        self.air = scallop + 2 * tolerance + ROTARY_AIR_MARGIN  # how far above what it rests on a pass is in air
        self.done = []  # (first, last, level) of the passes made, for the turns at the ends
        # Leads in and out (RotaryLeads), and for which lines of a pass ("every", "layer": the first in and the
        # last out; "none"). None: straight down and up.
        self.leads, self.lead_modes = None, ("none", "none")
        self.faces = []  # points of the spiral where a pass makes a full turn on its way (beside an end face)
        self._ends = {}

    def turn_beside(self, face, side):
        """Make every pass that goes past it turn once round where its cutter just clears an end face of the
        model at ``face`` along the axis, ``side`` -1 before it (the face looks towards lower positions) or +1
        after it.

        The spiral steps along a stepover a turn: beside a face across the axis its cutter rides up onto the
        face as soon as it reaches it, so the turn before can be up to a stepover away, and what is between
        is left standing. The turn is as close as the cutter can come without riding up onto the face: a face
        point lifts the grid's node nearest to it (up to half a cell nearer), and nodes are read half a cell
        wide, so a cell and a half clear.
        """
        place = face + side * (self.radius + 1.5 * self.model.step)
        if side < 0:
            index = int(np.searchsorted(self.along, place, side="right")) - 1
        else:
            index = int(np.searchsorted(self.along, place, side="left"))
        if 0 < index < len(self.along) - 1:
            self.faces.append(index)

    def reach_into(self, limit, least, span):
        """Reach into crevices: where the cutter over the axis stays more than ``least`` above the model straight
        under it (the place P it is to cut), slide it in from beside: the stock turned as for the nearby point of
        the spiral where the cutter over the axis gets lowest (it fits there), the cutter moved to the side
        towards P, upright, so that P comes under it (under its middle, or nearer either side). Where one of
        those leaves less over P by at least ``least``, it goes there. The side is then evened out along the
        spiral (stray points dropped, gaps between near ones bridged) and eased in and out over
        ROTARY_REACH_EASE of a turn, and every point that moves gets the height the model allows where the cutter
        then is. Only within ``span`` along the axis (the model's own length: never beside a holding rod, where
        it would cut down beside it towards the axis). Gives the number of points moved.
        """
        grid = self.model.grid
        row = np.clip(np.rint((self.along - grid.low) / grid.step).astype(np.int64), 0, grid.rows)
        column = np.rint(np.mod(self.angle, 2 * math.pi) / grid.turn).astype(np.int64) % grid.columns
        surface = grid.radius[row, column].astype(float) + self.leave  # P: the model along the cutter's middle
        within = (self.along >= span[0]) & (self.along <= span[1])
        short = np.flatnonzero((self.height - surface > least) & (surface > self.radius) & within)
        if not len(short) or limit <= 0:
            return 0
        # The lowest point of the spiral within reach of each short one: how far round the cutter can slide.
        span = max(
            1,
            int(
                math.ceil(
                    math.asin(min(1.0, (limit + self.radius) / max(float(surface[short].min()), 1e-6)))
                    / self.model.turn
                )
            ),
        )
        padded = np.pad(self.height - surface, span, constant_values=np.inf)
        windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * span + 1)[short]
        fit = short + windows.argmin(axis=1) - span  # the point whose frame the cutter slides in
        frame = self.angle[fit]
        reach = surface[short]
        lateral = reach * np.sin(self.angle[short] - frame)  # P's distance to the side, seen in that frame
        height = reach * np.cos(self.angle[short] - frame)
        square_on = self.height[short] - surface[short]
        best, chosen = square_on.copy(), np.zeros(len(short))
        for across in ROTARY_REACH_ACROSS:  # P under the cutter, this share of its radius from the middle
            side = np.clip(lateral - across * self.radius, -limit, limit)
            side = np.round(side / (ROTARY_REACH_STEP * self.radius)) * (ROTARY_REACH_STEP * self.radius)
            offset_p = lateral - side  # where P then is under the cutter
            usable = (np.abs(offset_p) < self.radius) & (side != 0)
            tip = np.full(len(short), np.inf)
            for value in np.unique(side[usable]):
                these = np.flatnonzero(usable & (side == value))
                tip[these] = self.model.drop_at(self.along[short[these]], frame[these], self.radius, self.ball, value)
            if self.ball:  # the ball's underside where P is
                tip = tip + self.radius - np.sqrt(np.maximum(self.radius**2 - offset_p**2, 0.0))
            left = tip + self.leave - height
            win = left < best
            best, chosen = np.where(win, left, best), np.where(win, side, chosen)
        keep = best < square_on - least
        wanted = np.zeros(len(self.along))
        wanted[short[keep]] = chosen[keep]
        turned = self.angle.copy()
        turned[short[keep]] = frame[keep]
        side = self._even(wanted)
        moved = np.flatnonzero(side != 0)
        if not len(moved):
            return 0
        # Where the side was eased or bridged, the stock turns towards the frame of the nearest point that chose
        # it as far as the side has come: back on the spiral's own angle when the cutter is back over the axis.
        chose = np.flatnonzero(wanted != 0)
        nearest = chose[np.clip(np.searchsorted(chose, moved), 0, len(chose) - 1)]
        share = np.clip(side[moved] / wanted[nearest], 0.0, 1.0)
        self.side[moved] = side[moved]
        self.turned[moved] = self.angle[moved] + share * (turned[nearest] - self.angle[nearest])
        # Every point that moves gets its own height: the cutter never comes lower than the model allows where it is.
        heights = np.empty(len(moved))
        for value in np.unique(side[moved]):
            these = side[moved] == value
            heights[these] = self.model.drop_at(
                self.along[moved][these], self.turned[moved][these], self.radius, self.ball, float(value)
            )
        self.height[moved] = heights + self.leave
        return len(moved)

    def _even(self, wanted):
        """The side along the spiral from what each point wants: a run shorter than ROTARY_REACH_EASE of a turn
        is dropped, gaps shorter than that between runs the same way are bridged, and each run eases in and out
        in steps of ROTARY_REACH_STEP of the cutter's radius over that much of a turn."""
        ease = max(1, int(ROTARY_REACH_EASE * self.per_turn))
        side = wanted.copy()
        for sign in (1.0, -1.0):
            on = (np.sign(side) == sign).astype(np.int64)
            edges = np.flatnonzero(np.diff(np.r_[0, on, 0]))
            starts, ends = edges[::2], edges[1::2]
            for k in range(len(starts) - 1):  # bridge short gaps with the nearer value of the two runs
                if starts[k + 1] - ends[k] < ease:
                    fill = sign * min(abs(side[ends[k] - 1]), abs(side[starts[k + 1]]))
                    gap = slice(ends[k], starts[k + 1])
                    side[gap] = np.where(side[gap] == 0, fill, side[gap])
        out = np.zeros(len(side))
        step = ROTARY_REACH_STEP * self.radius
        for sign in (1.0, -1.0):
            on = (np.sign(side) == sign).astype(np.int64)
            edges = np.flatnonzero(np.diff(np.r_[0, on, 0]))
            for start, end in zip(edges[::2], edges[1::2]):
                if end - start < ease:
                    continue  # a stray point: not worth going to the side for
                run = side[start:end].copy()
                # Ease in and out: no more than a step of side for every ``ease / steps`` points.
                most = np.abs(run)
                levels = np.ceil(most.max() / step - 1e-9)
                per = max(1, ease // max(1, int(levels)))
                ramp = np.minimum(np.arange(1, len(run) + 1), np.arange(len(run), 0, -1))
                cap = np.minimum(most, np.ceil(ramp / per) * step)
                out[start:end] = sign * cap
        return out

    def _model(self, along, angle):
        return self.model.drop_at(along, angle, self.radius, self.ball, self.offset) + self.leave

    def _stock(self, along, angle):
        """What the cutter rests on on the stock. On the stock as placed, away from its ends, that depends on the
        angle alone, and every angle used is one of the grid's columns: those are looked up, found once.
        """
        stock = self.stock
        if not getattr(stock, "as_placed", False):
            # The stock as an earlier operation left it holds, to half a cell, more than there is: beside a wall
            # it would hold the cutter up on the wall. Looked at, as the checks do, with a cutter that much
            # narrower (ROTARY_CHECK_NARROWER cells).
            narrower = max(self.radius - ROTARY_CHECK_NARROWER * stock.step, 0.25 * self.radius)
            return stock.drop_at(along, angle, narrower, self.ball, self.offset)
        if self.offset:  # a cutter to the side
            return stock.drop_at(along, angle, self.radius, self.ball, self.offset)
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
        """The nearest the cutter's tip comes to the axis on the model along the spiral (to the side, its height
        is not that)."""
        return float(np.hypot(self.side, self.height).min())

    def cut(self, level):
        """The pass at ``level`` (height above the axis; -inf: down to the model): ([(line (N, 3), the kind of
        each of its N - 1 moves, the height to come down to before it)], None), or None where it would find no
        material. (The None is where RotaryLines gives the height it goes back at between lines.)
        """
        target = self._target(level)
        cuts = np.flatnonzero(cutting(target, self.before, ROTARY_CUT_LEAST))
        if not len(cuts):
            return None
        stretches = self._stretches(cuts)
        lines = [
            self._stretch(first, last, target, level, (n == 0, n == len(stretches) - 1))
            for n, (first, last) in enumerate(stretches)
        ]
        self.done.extend((first, last, None if self.follow else level) for first, last in stretches)
        return lines, None

    def _stretches(self, cuts):
        """The stretches of the spiral a pass runs, (first, last), from the points where it cuts. The spiral finds
        material at one angle for each place along the axis: within a turn of where it last (or first) does there
        may be some at other angles, so a stretch goes a turn further (in air if not). Taking a depth of cut off
        what an earlier operation left, it lifts between stretches with nothing to cut for more than
        ROTARY_FOLLOW_GAP turns, and goes on, in the spiral's order, where there is (where only crevices still
        hold material, the deeper passes would otherwise turn the whole part in air)."""
        last_point = len(self.along) - 1
        on, places = np.zeros(last_point + 1, bool), np.arange(last_point + 1)  # (along the spiral: in points)
        on[cuts] = True
        gap = ROTARY_FOLLOW_GAP * self.per_turn if self.follow else math.inf
        return [
            (max(0, a - self.per_turn), min(last_point, b + self.per_turn))
            for a, b in stretches(on, places, places, gap)
        ]

    def _stretch(self, first, last, target, level, ends=(True, True)):
        """One stretch of a pass along the spiral, (first, last): (line (N, 4), the kind of each of its N - 1
        moves, the height to come down to before it). ``ends``: whether it is the pass's first, and its last."""
        stops = [first, *sorted(n for n in set(self.faces) if first < n < last), last]
        # The turns made on the way (and, before this stretch, on the spiral: the angle is never wound back): the
        # spiral after them is that much further round. The turn the stretch starts with is too: it ends where
        # the spiral begins.
        turned = self.sense * 2 * math.pi * sum(1 for n in set(self.faces) if n <= first)
        points, kinds = self._turn(first, level, -1)
        pieces = [(points + [0.0, turned, 0.0, 0.0], kinds)]
        for a, b in zip(stops, stops[1:]):
            span = slice(a, b + 1)
            # (Where the cutter goes to the side it is never taken to be in air: what is left there is not known.)
            before = np.where(self.side[span] != 0, np.inf, self.before[span])
            points, kinds = self._piece(
                self.along[span], self.turned[span], target[span], before, ROTARY_CUT, self.side[span]
            )
            pieces.append((points + [0.0, turned, 0.0, 0.0], kinds))
            points, kinds = self._turn(b, level, 1, full=b != last)  # beside a face it may take a full width
            pieces.append((points + [0.0, turned, 0.0, 0.0], kinds))
            if b != last:
                turned += self.sense * 2 * math.pi
        line = np.vstack([pieces[0][0]] + [piece[0][1:] for piece in pieces[1:]])
        kinds = np.concatenate([piece[1] for piece in pieces])
        line, kinds, entry = self.with_leads(line, kinds, self.left_near, ends)
        self.before[first : last + 1] = np.minimum(self.before[first : last + 1], target[first : last + 1])
        return line, kinds, entry

    def with_leads(self, line, kinds, clear, ends=(True, True)):
        """``line`` and its ``kinds`` with the leads in and out its place in the pass (``ends``: first, last) is
        given (see lead_modes), and the height to come down to before it: ``clear(along, angle, height)`` gives
        how high material may stand there (before the pass is cut)."""
        start = line[0]
        entry = clear(float(start[0]), float(start[1]), float(start[2]))
        if self.leads is None:
            return line, kinds, entry
        coming, going = (mode == "every" or (mode == "layer" and end) for mode, end in zip(self.lead_modes, ends))
        if coming:
            lead = self._on_model(self.leads.lead_in(line, entry))
            if len(lead):
                entry = max(clear(float(lead[0, 0]), float(lead[0, 1]), float(lead[0, 2])), float(lead[0, 2]))
                line = np.vstack([lead, line])
                kinds = np.r_[np.full(len(lead), ROTARY_LEAD_IN), kinds]
        if going:
            lead = self._on_model(self.leads.lead_out(line))
            if len(lead):
                line = np.vstack([line, lead])
                kinds = np.r_[kinds, np.full(len(lead), ROTARY_LEAD_OUT)]
        return line, kinds, entry

    def _on_model(self, lead):
        """A lead's points never lower than the model allows where they are (between the points of the path it
        follows, the path's own straight moves would be)."""
        if len(lead):
            lead[:, 2] = np.maximum(lead[:, 2], self._model(lead[:, 0], lead[:, 1]))
            columns = self._square(lead[:, 0], lead[:, 1], lead[:, 2], lead[:, 2], lead[:, 3])
            lead = np.column_stack([columns[0], columns[1], columns[2], columns[4]])
        return lead

    def cutting(self, level):
        """Where the pass at ``level`` would find material: the indices of its points that cut, or an empty array."""
        return np.flatnonzero(cutting(self._target(level), self.before, ROTARY_CUT_LEAST))

    def cut_elsewhere(self, level):
        """Say that a pass at ``level`` was cut otherwise (in lines along the axis, RotaryPartial): everything
        above it is gone."""
        self.before = np.minimum(self.before, np.maximum(self.height, level))
        self.done.append((0, len(self.along) - 1, level))

    def _target(self, level):
        """Where a pass takes the cutter: down to ``level`` but not into the model, or (following what an earlier
        operation left) a depth of cut below what is there."""
        if self.follow:
            return np.maximum(self.height, self.before - self.follow)
        return np.maximum(self.height, level)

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
                if first <= int(n) <= last and level is not None:
                    most = max(most, max(float(self.height[n]), level) + above)
                    break
            else:
                most = max(most, float(self.before[n]) + above)
        for index, (along_end, angle_end, height_end, _) in self._ends.items():
            if abs(along_end[0] - along) > reach:
                continue
            close = _round(angle_end - angle) <= lean + 2 * self.model.turn
            if index in self._end_left and close.any():
                most = max(most, float(self._end_left[index][close].max()) + above)
                continue
            for first, last, level in reversed(self.done):
                if index in (first, last) and level is not None:
                    if close.any():
                        most = max(most, float(np.maximum(height_end[close], level).max()) + above)
                    break
        return most

    def _turn(self, index, level, side, full=None):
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
            if first <= index <= last and done is not None:
                before = np.minimum(before, np.maximum(height, done))
        kind = ROTARY_FULL_WIDTH if (side < 0 if full is None else full) else ROTARY_CUT
        if self.follow:
            before = np.minimum(before, self._end_left.get(index, before))
            target = np.maximum(height, before - self.follow)
            self._end_left[index] = target
        else:
            target = np.maximum(height, level)
        return self._piece(along, angle, target, before, kind)

    def _square(self, along, angle, height, before, side):
        """Where the cutter falls off an edge (or comes up to one) between two points, more than
        ROTARY_SQUARE_STEP of its radius: across first and then down (up first and then across). A straight move
        between them would cut the corner through the edge."""
        steps = np.diff(height)
        steep = np.flatnonzero(np.abs(steps) > ROTARY_SQUARE_STEP * self.radius)
        if not len(steep):
            return along, angle, height, before, side
        # The corner: at the next point at this height going down, at this point at the next height going up.
        corner = np.where(steps[steep] < 0, steep + 1, steep)
        level = np.maximum(height[steep], height[steep + 1])
        out = []
        for values, at_corner in ((along, None), (angle, None), (height, level), (before, None), (side, None)):
            inserted = values[corner] if at_corner is None else at_corner
            out.append(np.insert(values, steep + 1, inserted))
        return tuple(out)

    def _piece(self, along, angle, height, before, kind, side=None):
        """A stretch of a pass, thinned to the tolerance in runs of moves of the same kind: (points (N, 4) of along,
        angle, height and how far to the side, kinds)."""
        side = np.zeros(len(along)) if side is None else side
        along, angle, height, before, side = self._square(along, angle, height, before, side)
        air = (height >= before + self.air)[1:] & (height >= before + self.air)[:-1]
        kinds = np.where(air, ROTARY_AIR, kind)
        edges = np.flatnonzero(np.diff(kinds)) + 1
        starts, ends = np.r_[0, edges], np.r_[edges, len(kinds)]
        swing = max(float(self.stock.radius.max()), 1e-6)  # an angle is measured as the arc it is at the stock
        points, out = [], []
        for a, b in zip(starts, ends):
            run = np.column_stack([along[a : b + 1], angle[a : b + 1] * swing, height[a : b + 1], side[a : b + 1]])
            kept = simplify3d(run, self.tolerance)
            kept[:, 1] /= swing
            points.append(kept if not points else kept[1:])
            out.extend([int(kinds[a])] * (len(kept) - 1))
        return np.vstack(points), np.asarray(out, int)
