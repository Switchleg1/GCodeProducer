"""RotaryStock — the turning stock of 4-axis work as it is cut.

The stock is kept as how far it reaches from the turning axis on a grid of
(position along the axis, angle about it), like the model
(:class:`RotarySurface`): everything between that and the axis counts as
stock. A cutter only ever comes at it from outside, pointing at the axis, so
what it leaves is seen from outside too.

**Not less stock than there is, to half a cell.** A cut lowers a spoke only
where the cutter takes the whole of it from some height outwards, measured at
the middle of each cell. Where it takes only a middle piece of a spoke the
spoke is left as it was. Checks against this stock therefore err towards
finding material, and the picture towards showing too much. (Measured from
the far side of each cell, a cut beside a cutter's edge would leave whole
spokes the cutter had all but taken, and every check after it would find
them.)

A move is cut where the cutter passes straight over each column of the grid
(it turns the stock under the cutter), or over each row (it runs along the
axis), and with its whole footprint where it stops.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_OFFSET_STEP, ROTARY_REFRESH_CUTS
from gcodeproducer.core.cam.four_axis.surface import RotarySurface


class RotaryStock:
    """The turning stock as it stands: its distance from the axis on an (along, angle) grid, cut move by move."""

    def __init__(self, axis, resolution, max_cells):
        shape = RotarySurface(axis, axis.low, axis.high, resolution, max_cells, reach=axis.swing)
        self.axis = axis
        self.grid = RotarySurface.of_stock(axis, shape)
        self.grid.as_placed = False  # cut from here on
        self._row_max = self.grid.radius.max(axis=1)
        self._stale = np.zeros(len(self._row_max), bool)  # rows cut since their furthest was last worked out
        self._row_cuts = 0
        self._windows = {}  # reaches_at: the furthest within a window of rows, by window width (till row_max changes)
        self._cuts = 0

    @property
    def resolution(self):
        return self.grid.resolution

    def reaches(self, low, high):
        """The furthest the stock reaches from the axis between ``low`` and ``high`` along it."""
        g = self.grid
        first = max(0, int(math.floor((low - g.low) / g.step)))
        last = min(g.rows, int(math.ceil((high - g.low) / g.step)))
        return float(self.row_max[first : last + 1].max()) if last >= first else 0.0

    @property
    def row_max(self):
        """The furthest the stock reaches from the axis in each row of the grid: never less than it is, worked
        out again for the rows cut every ROTARY_REFRESH_CUTS cuts (in between, rows cut reach no further than
        before, which only makes the checks look closer)."""
        stale = np.flatnonzero(self._stale) if self._row_cuts >= ROTARY_REFRESH_CUTS else ()
        if len(stale):
            self._row_cuts = 0
            self._row_max[stale] = self.grid.radius[stale].max(axis=1)
            self._stale[:] = False
            self._windows.clear()
        return self._row_max

    def reaches_at(self, along, half):
        """For each of the places ``along``, the furthest the stock reaches from the axis within ``half`` of it."""
        g = self.grid
        width = 2 * int(math.ceil(half / g.step)) + 1
        row_max = self.row_max
        windows = self._windows.get(width)
        if windows is None:
            padded = np.pad(row_max, width // 2, constant_values=0.0)
            windows = self._windows[width] = np.lib.stride_tricks.sliding_window_view(padded, width).max(axis=1)
        rows = np.clip(np.rint((np.asarray(along, float) - g.low) / g.step).astype(np.int64), 0, g.rows)
        return windows[rows]

    def beside(self, start, end, radius):
        """Whether a cutter moving from ``start`` to ``end`` stays clear of the stock sideways (never within the
        swing of the axis across it).
        """
        axis = self.axis
        side = sorted((start[axis.side] - axis.centre[0], end[axis.side] - axis.centre[0]))
        reach = axis.swing + radius
        return side[0] >= reach or side[1] <= -reach

    def drop(self, along, angle, radius, ball=False, offset=0.0):
        """How low a cutter's tip can come over the stock as it stands (see RotarySurface.drop_at)."""
        if self._cuts >= ROTARY_REFRESH_CUTS:  # (stale block maxima are still upper bounds: only slower)
            self.grid.changed()
            self._cuts = 0
        return self.grid.drop_at(along, angle, radius, ball, offset)

    # ------------------------------------------------------------------- cutting
    def cut(self, start, end, degrees, cutter, whole=True):
        """Cut the move of a cutter's tip from ``start`` to ``end`` (program XYZ) while the stock turns from
        ``degrees[0]`` to ``degrees[1]``; ``cutter`` is (radius, ball nose or not). ``whole``: also cut with the
        cutter's whole footprint where it stops (needless when a feed move carries on from there, which cuts
        there as it passes). A cutter to the side of the axis by the same amount all along the move is cut
        with its whole footprint at steps along it; False for one that moves sideways (not modelled).
        """
        axis, (radius, ball) = self.axis, cutter
        start, end = np.asarray(start, float), np.asarray(end, float)
        a0, a1 = float(start[axis.along]), float(end[axis.along])
        h0, h1 = float(start[2]) - axis.centre[1], float(end[2]) - axis.centre[1]
        g = self.grid
        first = max(0, int(math.floor((min(a0, a1) - radius - g.low) / g.step)))
        last = min(g.rows, int(math.ceil((max(a0, a1) + radius - g.low) / g.step)))
        # (Rows not worked out again since they were cut reach no further than before: never too low.)
        if last < first or min(h0, h1) >= float(self._row_max[first : last + 1].max()):
            return True  # above all the stock near it
        sides = start[axis.side] - axis.centre[0], end[axis.side] - axis.centre[0]
        off = max(abs(sides[0]), abs(sides[1]))
        if off >= axis.swing + radius and self.beside(start, end, radius):
            return True  # clear of it to the side
        t0, t1 = math.radians(degrees[0]), math.radians(degrees[1])
        if off > 1e-3:
            # (The program's sideways sense is the lean's for B, the other way for A: see RotaryAxis.polar.)
            offsets = axis.sign * float(sides[0]), axis.sign * float(sides[1])
            touched = self._offset_cut((a0, a1), (t0, t1), (h0, h1), (radius, ball), offsets)
            if len(touched):
                self._stale[int(touched.min()) : int(touched.max()) + 1] = True
                self._cuts += 1
                self._row_cuts += 1
            return True
        turning = abs(t1 - t0) > g.turn / 2
        sliding = abs(a1 - a0) > g.step / 2
        touched = [self._footprint(a1, t1, h1, radius, ball)] if whole or not (turning or sliding) else []
        if turning:
            touched.append(self._crossings((a0, a1), (t0, t1), (h0, h1), radius, ball))
        elif sliding:
            touched.append(self._along((a0, a1), (t0, t1), (h0, h1), radius, ball))
        touched = [rows for rows in touched if len(rows)]
        if touched:
            low = min(int(rows.min()) for rows in touched)
            high = max(int(rows.max()) for rows in touched)
            self._stale[low : high + 1] = True
            self._cuts += 1
            self._row_cuts += 1
        return True

    def _lowest(self, height, wide2, lean, radius, ball):
        """How far from the axis each spoke is cut down to ((inf where the cutter does not take it from some
        height outwards), with the cutter's tip ``height`` above the axis, ``wide2`` the square of its half
        width at the spoke's place along it and ``lean`` the spoke's angle from the cutter's axis.
        """
        wide = np.sqrt(np.maximum(wide2, 0.0))
        cos, sin = np.cos(lean), np.sin(lean)
        if ball:
            centre = height + radius
            inside = (wide2 > 0) & (centre * sin <= wide)
            low = centre * cos - np.sqrt(np.maximum(wide2 - (centre * sin) ** 2, 0.0))
        else:
            inside = (wide2 > 0) & (height * sin <= wide * cos)
            low = height / np.maximum(cos, 1e-12)
        high = np.where(sin > 1e-12, wide / np.maximum(sin, 1e-12), np.inf)  # where the spoke leaves the cutter's side
        return np.where(inside & (lean < math.pi / 2), np.maximum(low, 0.0), np.inf), high

    def _offset_cut(self, along, angle, height, cutter, offsets):
        """A move of a cutter to the side (from ``offsets[0]`` to ``offsets[1]``): its whole footprint at steps of
        ROTARY_OFFSET_STEP columns round and two cells along, sideways or up (what it takes between them is left:
        never too low)."""
        g = self.grid
        (a0, a1), (t0, t1), (h0, h1), (o0, o1) = along, angle, height, offsets
        count = max(
            1,
            math.ceil(abs(t1 - t0) / (ROTARY_OFFSET_STEP * g.turn)),
            math.ceil(abs(a1 - a0) / (2 * g.step)),
            math.ceil(abs(h1 - h0) / g.step),
            math.ceil(abs(o1 - o0) / (2 * g.step)),
        )
        rows = []
        for share in np.arange(1, count + 1) / count:
            at = (a0 + share * (a1 - a0), t0 + share * (t1 - t0), h0 + share * (h1 - h0))
            rows.append(self._footprint(*at, *cutter, offset=o0 + share * (o1 - o0)))
        return np.concatenate(rows) if rows else np.zeros(0, np.int64)

    @staticmethod
    def _offset_lowest(height, wide2, lean, radius, ball, offset):
        """As _lowest, for a cutter ``offset`` to the side and signed ``lean``: (how far each spoke is cut down
        to, inf where it is not taken from some height outwards; how far out the cutter reaches up it)."""
        wide = np.sqrt(np.maximum(wide2, 0.0))
        cos, sin = np.cos(lean), np.sin(lean)
        flat = np.abs(sin) < 1e-12
        safe = np.where(flat, 1.0, sin)
        lo, hi = (offset - wide) / safe, (offset + wide) / safe
        across = (offset - wide <= 0) & (offset + wide >= 0)  # a spoke straight under: the cutter's width spans it
        first = np.where(flat, np.where(across, 0.0, np.inf), np.maximum(np.minimum(lo, hi), 0.0))
        last = np.where(flat, np.where(across, np.inf, -np.inf), np.maximum(lo, hi))
        positive = (cos > 1e-12) & (wide2 > 0)
        if ball:
            # Inside the ball, or in its cylinder above its middle: their union along the spoke.
            centre = height + radius
            along_c = sin * offset + cos * centre  # the spoke's direction . the ball's middle
            reach2 = along_c**2 - (offset**2 + centre**2) + wide2
            root = np.sqrt(np.maximum(reach2, 0.0))
            ball_lo, ball_hi = along_c - root, along_c + root
            cyl_lo = np.maximum(first, centre / np.maximum(cos, 1e-12))
            in_ball, in_cyl = reach2 >= 0, positive & (last >= cyl_lo)
            joined = in_ball & in_cyl & (ball_hi >= cyl_lo - 1e-9)
            low = np.where(joined, np.minimum(ball_lo, cyl_lo), np.where(in_cyl, cyl_lo, ball_lo))
            high = np.where(in_cyl, last, ball_hi)
            ok = positive & (in_ball | in_cyl)
        else:
            low = np.maximum(first, height / np.maximum(cos, 1e-12))
            high = last
            ok = positive & (last >= low)
        return np.where(ok, np.maximum(low, 0.0), np.inf), np.where(ok, high, -np.inf)

    def _footprint(self, along, angle, height, radius, ball, offset=0.0):
        """Cut with the whole footprint of the cutter standing at (along, angle, height), ``offset`` to the side;
        the rows touched."""
        g = self.grid
        reach = int(math.ceil(radius / g.step)) + 1
        middle = int(round((along - g.low) / g.step))
        rows = np.arange(max(0, middle - reach), min(g.rows, middle + reach) + 1)
        if not len(rows):
            return rows
        if offset:  # the spokes whose points across the cutter's width stand above its tip
            low_lean = math.atan2(offset - radius, max(height, 1e-9))
            high_lean = math.atan2(offset + radius, max(height, 1e-9))
        elif ball:
            high_lean = math.asin(min(1.0, radius / max(height + radius, 1e-9)))
            low_lean = -high_lean
        else:
            high_lean = math.atan2(radius, max(height, 1e-9))
            low_lean = -high_lean
        quarter = g.columns // 4
        first = max(int(math.floor(low_lean / g.turn)) - 1, -quarter)
        last = min(int(math.ceil(high_lean / g.turn)) + 1, quarter)
        centre = int(round(angle / g.turn))
        columns = np.arange(centre + first, centre + last + 1)
        da = np.abs(g.low + rows * g.step - along)[:, None]
        if offset:
            lean = (columns * g.turn - angle)[None, :]
            low, high = self._offset_lowest(height, radius * radius - da * da, lean, radius, ball, offset)
        else:
            dl = np.abs(columns * g.turn - angle)[None, :]
            low, high = self._lowest(height, radius * radius - da * da, dl, radius, ball)
        index = (rows[:, None], (columns % g.columns)[None, :])
        outer = g.radius[index]
        cut = (outer <= high) & (low < outer)
        if cut.any():
            outer[cut] = low[cut]
            g.radius[index] = outer
        return rows

    def _along(self, along, angle, height, radius, ball):
        """Cut where a move along the axis passes straight over each row of the grid (the cutter's middle over
        it, each column round taken at its lean); the rows touched.
        """
        g = self.grid
        (a0, a1), (t0, t1), (h0, h1) = along, angle, height
        first = max(0, math.ceil((min(a0, a1) - g.low) / g.step))
        last = min(g.rows, math.floor((max(a0, a1) - g.low) / g.step))
        if last < first:
            return np.zeros(0, np.int64)
        rows = np.arange(first, last + 1)
        share = (g.low + rows * g.step - a0) / (a1 - a0)
        tip, turned = h0 + share * (h1 - h0), t0 + share * (t1 - t0)
        lowest = max(min(h0, h1), 1e-9)
        lean = math.asin(min(1.0, radius / (lowest + radius))) if ball else math.atan2(radius, lowest)
        span = min(int(math.ceil(lean / g.turn)) + 1, g.columns // 4)
        middle = np.rint(turned / g.turn).astype(np.int64)
        offsets = np.arange(-span, span + 1)
        columns = middle[:, None] + offsets[None, :]
        dl = np.abs(columns * g.turn - turned[:, None])
        low, high = self._lowest(tip[:, None], np.full(1, radius * radius), dl, radius, ball)
        index = (np.broadcast_to(rows[:, None], columns.shape), columns % g.columns)
        outer = g.radius[index]
        cut = (outer <= high) & (low < outer)
        if cut.any():
            outer[cut] = low[cut]
            g.radius[index] = outer
        return rows

    def _crossings(self, along, angle, height, radius, ball):
        """Cut where a turning move passes straight over each column of the grid; the rows touched."""
        g = self.grid
        (a0, a1), (t0, t1), (h0, h1) = along, angle, height
        first, last = math.ceil(min(t0, t1) / g.turn), math.floor(max(t0, t1) / g.turn)
        if last < first:
            return np.zeros(0, np.int64)
        column = np.arange(first, last + 1)
        share = (column * g.turn - t0) / (t1 - t0)
        place, tip = a0 + share * (a1 - a0), h0 + share * (h1 - h0)
        reach = int(math.ceil(radius / g.step)) + 1
        rows = np.rint((place - g.low) / g.step).astype(np.int64)[:, None] + np.arange(-reach, reach + 1)[None, :]
        valid = (rows >= 0) & (rows <= g.rows)
        rows = np.clip(rows, 0, g.rows)
        da = np.abs(g.low + rows * g.step - place[:, None])
        low, _ = self._lowest(tip[:, None], radius * radius - da * da, np.zeros(1), radius, ball)
        low = np.where(valid, low, np.inf)
        columns = np.broadcast_to((column % g.columns)[:, None], rows.shape)
        np.minimum.at(g.radius, (rows.ravel(), columns.ravel()), low.ravel().astype(np.float32))
        return rows[valid]

    # ------------------------------------------------------------------- drawing
    def surface(self, cells):
        """The stock as triangles ((3N, 3) points in the program's frame, the stock as placed), from a grid of at
        most ``cells`` nodes: each the furthest the stock reaches over the nodes it stands for.
        """
        g, axis = self.grid, self.axis
        radius = g.radius
        factor = max(1, int(math.ceil(math.sqrt(radius.size / max(cells, 1)))))
        while g.columns % factor:
            factor += 1
        rows = -(-radius.shape[0] // factor) * factor
        padded = np.zeros((rows, radius.shape[1]), np.float32)
        padded[: radius.shape[0]] = radius
        padded[radius.shape[0] :] = radius[-1]
        pooled = padded.reshape(rows // factor, factor, -1, factor).max(axis=(1, 3))
        count_rows, count_cols = pooled.shape
        along = np.linspace(g.low, g.low + g.rows * g.step, count_rows)
        angle = np.arange(count_cols) * (2 * math.pi / count_cols)
        tips = axis.tip(np.repeat(along, count_cols), pooled.ravel())
        points = axis.on_part(tips, np.tile(np.degrees(angle), count_rows)).reshape(count_rows, count_cols, 3)
        nxt = np.roll(np.arange(count_cols), -1)
        a, b = points[:-1], points[1:]
        c, d = points[1:, nxt], points[:-1, nxt]
        side = np.stack([a, b, c, a, c, d], axis=2).reshape(-1, 3)
        caps = []
        for ring, flip in ((points[0], True), (points[-1], False)):
            centre = np.broadcast_to(axis.tip(ring[0, axis.along], 0.0), ring.shape)
            pair = (ring[nxt], ring) if flip else (ring, ring[nxt])
            caps.append(np.stack([centre, *pair], axis=1).reshape(-1, 3))
        return np.vstack([side, *caps]).astype(np.float32)
