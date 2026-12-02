"""RotaryStock — the turning stock of 4-axis work as it is cut.

The stock is kept as how far it reaches from the turning axis on a grid of
(position along the axis, angle about it), like the model
(:class:`RotarySurface`): everything between that and the axis counts as
stock. A cutter only ever comes at it from outside, pointing at the axis, so
what it leaves is seen from outside too.

**Never less stock than there is.** A cut lowers a spoke only where the
cutter takes the whole of it from some height outwards, and is measured
from the far side of each cell (half a cell further along and round). Where
it takes only a middle piece of a spoke, or reaches part of a cell, the spoke
is left as it was. Checks against this stock therefore err towards finding
material, and the picture towards showing too much.

A move is cut where the cutter passes straight over each column of the grid
(it turns the stock under the cutter) and with its whole footprint at its
end; a move that does not turn is cut with its whole footprint at steps
along it.
"""

from __future__ import annotations

import math

import numpy as np

from .cam_constants import ROTARY_REFRESH_CUTS
from .rotary_surface import RotarySurface


class RotaryStock:
    """The turning stock as it stands: its distance from the axis on an (along, angle) grid, cut move by move."""

    def __init__(self, axis, resolution, max_cells):
        shape = RotarySurface(axis, axis.low, axis.high, resolution, max_cells, reach=axis.swing)
        self.axis = axis
        self.grid = RotarySurface.of_stock(axis, shape)
        self.row_max = self.grid.radius.max(axis=1)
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

    def beside(self, start, end, radius):
        """Whether a cutter moving from ``start`` to ``end`` stays clear of the stock sideways (never within the
        swing of the axis across it).
        """
        axis = self.axis
        side = sorted((start[axis.side] - axis.centre[0], end[axis.side] - axis.centre[0]))
        reach = axis.swing + radius
        return side[0] >= reach or side[1] <= -reach

    def drop(self, along, angle, radius, ball=False):
        """How low a cutter's tip can come over the stock as it stands (see RotarySurface.drop_at)."""
        if self._cuts >= ROTARY_REFRESH_CUTS:  # (stale block maxima are still upper bounds: only slower)
            self.grid.changed()
            self._cuts = 0
        return self.grid.drop_at(along, angle, radius, ball)

    # ------------------------------------------------------------------- cutting
    def cut(self, start, end, degrees, cutter, whole=True):
        """Cut the move of a cutter's tip from ``start`` to ``end`` (program XYZ) while the stock turns from
        ``degrees[0]`` to ``degrees[1]``; ``cutter`` is (radius, ball nose or not). ``whole``: also cut with the
        cutter's whole footprint where it stops (needless when the next move carries on turning, which cuts
        there as it passes). False when the cutter is not over the axis (not modelled).
        """
        axis, (radius, ball) = self.axis, cutter
        start, end = np.asarray(start, float), np.asarray(end, float)
        a0, a1 = float(start[axis.along]), float(end[axis.along])
        h0, h1 = float(start[2]) - axis.centre[1], float(end[2]) - axis.centre[1]
        if min(h0, h1) >= self.reaches(min(a0, a1) - radius, max(a0, a1) + radius):
            return True  # above all the stock near it
        off = max(abs(start[axis.side] - axis.centre[0]), abs(end[axis.side] - axis.centre[0]))
        if off > 1e-3:
            return off >= axis.swing + radius and self.beside(start, end, radius)  # clear of it, or not modelled
        t0, t1 = math.radians(degrees[0]), math.radians(degrees[1])
        g = self.grid
        turning = abs(t1 - t0) > g.turn / 2
        touched = [self._footprint(a1, t1, h1, radius, ball)] if whole or not turning else []
        if turning:
            touched.append(self._crossings((a0, a1), (t0, t1), (h0, h1), radius, ball))
        elif abs(a1 - a0) > g.step / 2:
            count = int(math.ceil(abs(a1 - a0) / (g.step / 2)))
            for share in np.arange(1, count) / count:
                touched.append(self._footprint(a0 + share * (a1 - a0), t0, h0 + share * (h1 - h0), radius, ball))
        touched = [rows for rows in touched if len(rows)]
        if touched:
            low = min(int(rows.min()) for rows in touched)
            high = max(int(rows.max()) for rows in touched)
            self.row_max[low : high + 1] = g.radius[low : high + 1].max(axis=1)
            self._cuts += 1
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
        high = np.where(sin > 1e-12, wide * cos / np.maximum(sin, 1e-12), np.inf)  # the cutter's edge up the spoke
        return np.where(inside & (lean < math.pi / 2), np.maximum(low, 0.0), np.inf), high

    def _footprint(self, along, angle, height, radius, ball):
        """Cut with the whole footprint of the cutter standing at (along, angle, height); the rows touched."""
        g = self.grid
        reach = int(math.ceil(radius / g.step)) + 1
        middle = int(round((along - g.low) / g.step))
        rows = np.arange(max(0, middle - reach), min(g.rows, middle + reach) + 1)
        if not len(rows):
            return rows
        if ball:
            lean = math.asin(min(1.0, radius / max(height + radius, 1e-9)))
        else:
            lean = math.atan2(radius, max(height, 1e-9))
        span = min(int(math.ceil(lean / g.turn)) + 1, g.columns // 4)
        centre = int(round(angle / g.turn))
        columns = np.arange(centre - span, centre + span + 1)
        da = np.abs(g.low + rows * g.step - along)[:, None] + g.step / 2
        dl = np.abs(columns * g.turn - angle)[None, :] + g.turn / 2
        low, high = self._lowest(height, radius * radius - da * da, dl, radius, ball)
        index = (rows[:, None], (columns % g.columns)[None, :])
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
        da = np.abs(g.low + rows * g.step - place[:, None]) + g.step / 2
        low, _ = self._lowest(tip[:, None], radius * radius - da * da, np.full(1, g.turn / 2), radius, ball)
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
