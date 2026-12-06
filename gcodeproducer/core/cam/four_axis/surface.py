"""RotarySurface — how far the model reaches from the turning axis, and how low a cutter can come over it.

The model is kept as a grid over (position along the axis, angle about it) of
its furthest distance from the axis: everything between that surface and the
axis counts as model (a *spoke* of model at every node). A cutter above the axis, pointing at it, can only reach
what is seen from outside along such rays, so nothing it could cut is lost;
what lies behind an overhang is left standing (as on three axes).

:meth:`drop` gives, on the same grid, the lowest height above the axis the tip
of a flat or ball cutter can take without entering that solid. The cutter's
footprint is grown by half a cell each way (a point of the model lifts the node
nearest to it, at most that far off), so the result is not below the true
surface at the nodes; up to about a cell of material is left on steep faces.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.four_axis.four_axis_constants import (
    ROTARY_BATCH_SAMPLES,
    ROTARY_DROP_BATCH,
    ROTARY_DROP_BLOCK,
    ROTARY_DROP_ROUND,
    ROTARY_OFFSET_LEANS,
    ROTARY_SAMPLES_PER_CELL,
)


class RotarySurface:
    """The model's distance from the turning axis on a grid of (along the axis, angle), and cutter heights over it."""

    def __init__(self, axis, low, high, resolution, max_cells, reach=None):
        if not (math.isfinite(low) and math.isfinite(high) and high > low and resolution > 0):
            raise ValueError("The 4-axis surface grid needs a finite, non-empty length along the axis")
        reach = axis.swing if reach is None else float(reach)
        around = 2 * math.pi * max(reach, 1e-6)
        resolution = max(float(resolution), math.sqrt((high - low) * around / max(1, max_cells)))
        self.axis = axis
        self.resolution = resolution
        self.low = float(low)
        self.rows = max(1, math.ceil((high - low) / resolution))
        self.step = (high - low) / self.rows  # mm along the axis per row
        size = ROTARY_DROP_BLOCK  # whole blocks round, so that they wrap round cleanly
        self.columns = max(1, math.ceil(around / resolution / size)) * size
        self.turn = 2 * math.pi / self.columns  # radians per column
        self.radius = np.zeros((self.rows + 1, self.columns), np.float32)  # at the nodes; 0: no model

    @classmethod
    def of_mesh(cls, mesh, axis, low, high, resolution, max_cells):
        """The surface of ``mesh`` between ``low`` and ``high`` along the axis."""
        vertices = np.asarray(mesh.vertices, float)
        reach = float(axis.polar(vertices)[2].max()) if len(vertices) else axis.swing
        surface = cls(axis, low, high, resolution, max_cells, reach=reach)
        triangles = vertices[np.asarray(mesh.triangles)]
        surface.raise_to(triangles.reshape(-1, 3))
        surface.raise_to(triangles.mean(axis=1))
        surface._sample(triangles)
        return surface

    @classmethod
    def of_stock(cls, axis, like):
        """The uncut stock on the grid of ``like``."""
        surface = cls.__new__(cls)
        surface.__dict__.update(like.__dict__)
        angle = np.arange(like.columns) * like.turn
        # The furthest the stock reaches within half a column either way, so a corner is never cut short.
        spread = np.stack([axis.stock_radius(angle + d * like.turn) for d in (-0.5, 0.0, 0.5)])
        spread[~np.isfinite(spread)] = axis.swing
        row = np.minimum(spread.max(axis=0), axis.swing).astype(np.float32)
        position = like.low + np.arange(like.rows + 1) * like.step
        inside = (position >= axis.low - like.step) & (position <= axis.high + like.step)
        surface.radius = np.where(inside[:, None], row[None, :], np.float32(0)).astype(np.float32)
        surface.as_placed = True  # the same all along it: RotaryPasses looks it up by angle
        surface._maxima = None
        return surface

    # ------------------------------------------------------------------ building
    def raise_to(self, points):
        """Raise the grid to ``points`` (N, 3) of the model: each lifts the node nearest to it."""
        if not len(points):
            return
        along, angle, distance = self.axis.polar(points)
        row = np.rint((along - self.low) / self.step).astype(np.int64)
        keep = (row >= 0) & (row <= self.rows)
        column = np.rint(angle[keep] / self.turn).astype(np.int64) % self.columns
        cell = row[keep] * self.columns + column
        order = np.argsort(cell, kind="stable")
        cell, distance = cell[order], distance[keep][order].astype(np.float32)
        if not len(cell):
            return
        first = np.flatnonzero(np.r_[True, cell[1:] != cell[:-1]])
        flat = self.radius.reshape(-1)
        flat[cell[first]] = np.maximum(flat[cell[first]], np.maximum.reduceat(distance, first))

    def _sample(self, triangles):
        """Raise the grid to points spread over every triangle larger than a cell.

        Points are laid on a square grid in the plane of each triangle, along its
        longest edge and across it, ``ROTARY_SAMPLES_PER_CELL`` to a cell, so a long
        thin triangle costs what its area does. Triangles of the same number of
        points each way are taken together.
        """
        pitch = min(self.step, self.resolution) / ROTARY_SAMPLES_PER_CELL
        edges = np.stack([triangles[:, (k + 1) % 3] - triangles[:, k] for k in range(3)], axis=1)
        longest = np.linalg.norm(edges, axis=2).argmax(axis=1)
        index = np.arange(len(triangles))
        a = triangles[index, longest]
        b = triangles[index, (longest + 1) % 3]
        c = triangles[index, (longest + 2) % 3]
        length = np.linalg.norm(b - a, axis=1)
        big = length > pitch
        a, b, c, length = a[big], b[big], c[big], length[big]
        if not len(a):
            return
        e = (b - a) / length[:, None]
        foot = np.einsum("ij,ij->i", c - a, e)
        across = (c - a) - foot[:, None] * e
        height = np.linalg.norm(across, axis=1)
        n = across / np.maximum(height, 1e-30)[:, None]
        nx = np.maximum(1, np.ceil(length / pitch)).astype(np.int64)
        ny = np.maximum(1, np.ceil(height / pitch)).astype(np.int64)
        sizes, group = np.unique(np.stack([nx, ny], axis=1), axis=0, return_inverse=True)
        group = group.ravel()
        for g, (sx, sy) in enumerate(sizes):
            chosen = np.flatnonzero(group == g)
            s, t = np.meshgrid((np.arange(sx) + 0.5) / sx, (np.arange(sy) + 0.5) / sy, indexing="ij")
            s, t = s.ravel(), t.ravel()
            batch = max(1, ROTARY_BATCH_SAMPLES // len(s))
            for start in range(0, len(chosen), batch):
                k = chosen[start : start + batch]
                x = s[None, :] * length[k, None]  # along the longest edge
                share = foot[k, None] / length[k, None]  # where the third corner stands over it
                inside = (x >= share * length[k, None] * t[None, :] - 1e-12) & (
                    x <= length[k, None] - (1 - share) * length[k, None] * t[None, :] + 1e-12
                )
                points = (
                    a[k, None, :]
                    + x[:, :, None] * e[k, None, :]
                    + (t[None, :] * height[k, None])[:, :, None] * n[k, None, :]
                )
                self.raise_to(points[inside])

    # ------------------------------------------------------------------- cutters
    def drop_at(self, along, angle, radius, ball=False, offset=0.0):
        """The lowest height above the axis a cutter's tip can take at points (``along``, ``angle`` in radians).

        ``offset``: the cutter is that far to the side of the axis (in the sense its angle grows), still upright:
        it comes at the part at a slant (see RotaryAxis for the senses).

        The cutter stands over the axis, pointing at it: a flat cutter of
        ``radius`` (any other shape of that diameter stays higher still, so it
        is never wrong for one), or a ball nose (``ball``). Every node of the
        grid is the outer end of a spoke of model from the axis, standing for
        model up to half a cell either way: the cutter is raised over the
        highest point of each spoke under its footprint.

        Not every spoke is looked at. The spokes are taken in blocks: a block
        whose highest spoke, at the block's nearest corner, could not lift the
        cutter above what is already found is passed over; the others are
        taken spoke by spoke, the most promising first. The answer is the same
        as taking every spoke.
        """
        radius = float(radius)
        if radius <= 0:
            raise ValueError("The cutter radius must be positive")
        along, angle = np.broadcast_arrays(np.asarray(along, float).ravel(), np.asarray(angle, float).ravel())
        out = np.zeros(len(along))
        for start in range(0, len(along), ROTARY_DROP_BATCH):
            part = slice(start, start + ROTARY_DROP_BATCH)
            out[part] = self._drop_batch(along[part], angle[part], radius, ball, float(offset))
        return out

    def _drop_batch(self, along, angle, radius, ball, offset=0.0):
        # In rows and columns of the grid (single precision: 1e-4 of a row or a column at most).
        row = ((along - self.low) / self.step).astype(np.float32)
        column = (np.mod(angle, 2 * math.pi) / self.turn).astype(np.float32)
        maxima, size = self._block_maxima()
        # A first height from the spokes round where the cutter's middle meets the part (straight under it,
        # or round by the slant of an offset cutter).
        centre = column
        if offset:
            here = self.radius[
                np.clip(np.rint(row), 0, self.rows).astype(np.int64), np.rint(column).astype(np.int64) % self.columns
            ]
            centre = column + np.arcsin(np.clip(offset / np.maximum(here, 1e-6), -1, 1)) / self.turn
        best = self._spokes(
            row,
            column,
            np.floor(row).astype(np.int64) - 1,
            np.floor(centre).astype(np.int64) - 1,
            4,
            radius,
            ball,
            offset,
        )
        best = np.maximum(best, np.float32(0))
        # How far round a spoke can still matter: beyond that lean the cutter's edge passes below what is found.
        if offset:
            # A point of a spoke as high as what is found, within the cutter's width of its middle, and no
            # further from the axis than the longest spoke: between these leans.
            floor_ = np.maximum(best, 1e-6)
            longest = max(float(maxima.max()), 1e-6)
            near_side, far_side = offset - radius, offset + radius
            low_lean = np.where(
                near_side > 0,
                np.arcsin(np.clip(near_side / longest, -1, 1)),
                np.arcsin(np.clip(near_side / floor_, -1, 1)),
            )
            high_lean = np.where(
                far_side < 0,
                np.arcsin(np.clip(far_side / longest, -1, 1)),
                np.arcsin(np.clip(far_side / floor_, -1, 1)),
            )
        elif ball:
            high_lean = np.arcsin(np.minimum(1.0, radius / (best + radius)))
            low_lean = -high_lean
        else:
            high_lean = np.arctan2(radius, best)
            low_lean = -high_lean
        reach_rows = radius / self.step + 0.5
        first_row = np.floor((row - reach_rows) / size).astype(np.int64)
        last_row = np.floor((row + reach_rows) / size).astype(np.int64)
        first_col = np.floor((column + low_lean / self.turn - 0.5) / size).astype(np.int64)
        last_col = np.floor((column + high_lean / self.turn + 0.5) / size).astype(np.int64)
        block_rows, block_cols = maxima.shape
        first_row, last_row = np.maximum(first_row, 0), np.minimum(last_row, block_rows - 1)
        last_col = np.minimum(last_col, first_col + block_cols - 1)  # once round at most
        n_rows = np.maximum(last_row - first_row + 1, 0)
        n_cols = last_col - first_col + 1
        count = n_rows * n_cols
        point = np.repeat(np.arange(len(row)), count)
        index = np.arange(len(point)) - np.repeat(np.cumsum(count) - count, count)
        br = first_row[point] + index // n_cols[point]
        bc = first_col[point] + index % n_cols[point]
        # The block's nearest node to the point, half a cell nearer still.
        r0 = br * size
        near_r = np.maximum(np.maximum(r0 - row[point], row[point] - (r0 + size - 1)), 0.0)
        along_gap = (np.maximum(near_r - 0.5, 0.0) * self.step).astype(np.float32)
        if offset:
            # The block's leans from the point, half a cell wider: the most any spoke in it can lift the cutter.
            first = np.mod(bc * size - column[point] + self.columns / 2, self.columns) - self.columns / 2
            bound = self._offset_bound(
                maxima[br, bc % block_cols],
                along_gap,
                (first - 0.5) * self.turn,
                (first + size - 0.5) * self.turn,
                radius,
                offset,
            )
        else:
            place = np.mod(column[point] - bc * size, self.columns)  # the point's column from the block's first
            near_c = np.where(place <= size - 1, 0.0, np.minimum(place - (size - 1), self.columns - place))
            bound = self._contribution(
                maxima[br, bc % block_cols],
                along_gap,
                (np.maximum(near_c - 0.5, 0.0) * self.turn).astype(np.float32),
                radius,
                ball,
            )
        keep = bound > best[point] + 1e-9
        point, br, bc, bound = point[keep], br[keep], bc[keep], bound[keep]
        order = np.lexsort((-bound, point))
        point, br, bc, bound = point[order], br[order], bc[order], bound[order]
        rank = np.arange(len(point)) - np.searchsorted(point, point)
        last = int(rank.max()) if len(rank) else -1
        for start in range(0, last + 1, ROTARY_DROP_ROUND):
            chosen = (rank >= start) & (rank < start + ROTARY_DROP_ROUND)
            chosen &= bound > best[point]
            if not chosen.any():
                later = rank >= start + ROTARY_DROP_ROUND
                if not (later & (bound > best[point])).any():
                    break
                continue
            p = point[chosen]
            found = self._spokes(row[p], column[p], br[chosen] * size, bc[chosen] * size, size, radius, ball, offset)
            np.maximum.at(best, p, found)
        return best.astype(float)

    def changed(self):
        """Say that ``radius`` was changed in place (the blocks' maxima are worked out again when next needed)."""
        self._maxima = None

    def _block_maxima(self):
        """The highest spoke of each block of ROTARY_DROP_BLOCK x ROTARY_DROP_BLOCK nodes (cached)."""
        cached = getattr(self, "_maxima", None)
        if cached is None or cached[1] is not self.radius:
            size = ROTARY_DROP_BLOCK
            rows, columns = self.radius.shape
            padded = np.zeros((-(-rows // size) * size, -(-columns // size) * size), np.float32)
            padded[:rows, :columns] = self.radius
            maxima = padded.reshape(padded.shape[0] // size, size, padded.shape[1] // size, size).max(axis=(1, 3))
            self._maxima = cached = (maxima, self.radius, size)
        return cached[0], cached[2]

    def _spokes(self, row, column, first_row, first_col, size, radius, ball, offset=0.0):
        """The highest the cutter is lifted at each point by the size x size spokes from (first_row, first_col)."""
        rows, columns = self.radius.shape
        k = np.arange(size)
        r = first_row[:, None, None] + k[None, :, None]
        c = first_col[:, None, None] + k[None, None, :]
        spoke = self.radius[np.clip(r, 0, rows - 1), c % columns]  # (P, size, size)
        half = np.float32(0.5)
        along = np.maximum(np.abs(r - row[:, None, None]) - half, 0) * np.float32(self.step)  # (P, size, 1)
        along = np.where((r >= 0) & (r < rows), along, np.float32(2 * radius))  # rows off the grid: out of reach
        signed = np.mod(c - column[:, None, None] + columns / 2, columns) - columns / 2  # (P, 1, size)
        if offset:
            # A spoke stands for model anywhere in its cell: the most it lifts the cutter over its cell's leans.
            found = self._offset_spoke(spoke, along, signed * self.turn, self.turn / 2, radius, ball, offset)
        else:
            lean = np.maximum(np.abs(signed) - half, 0) * np.float32(self.turn)
            found = self._contribution(spoke, along, lean, radius, ball)
        return found.reshape(len(row), -1).max(axis=1)

    @staticmethod
    def _contribution(spoke, along, lean, radius, ball):
        """Tip height that clears spokes of length ``spoke``, ``along`` mm from the cutter's middle along the axis
        and leaning ``lean`` radians from it (arrays that broadcast together). Spokes out of the cutter's reach
        give 0 or less: no spoke can hold the cutter below the axis.
        """
        radius = np.float32(radius)
        wide2 = radius * radius - along * along
        inside = wide2 > 0
        wide = np.sqrt(np.maximum(wide2, 0))
        lean = np.minimum(lean, np.float32(math.pi / 2))
        cos, sin = np.cos(lean), np.sin(lean)
        sin = np.maximum(sin, np.float32(1e-20))
        if ball:
            # Over a point p along the spoke the tip is at p cos - radius + sqrt(wide^2 - (p sin)^2), highest at
            # p = wide cos / sin, or at the spoke's end when it is shorter.
            p = np.minimum(spoke * inside, wide * cos / sin)
            return p * cos - radius + np.sqrt(np.maximum(wide2 - (p * sin) ** 2, 0))
        # A flat end: the highest point of the spoke under it, its end or where it leaves the cutter's side.
        return np.minimum(spoke * inside, wide / sin) * cos

    @staticmethod
    def _offset_at(spoke, along, lean, radius, ball, offset):
        """As _contribution, for a cutter ``offset`` to the side and a signed ``lean``: the spoke's points across
        the cutter's width (``offset`` -/+ its half width there) lift it; -1e9 where none are.
        """
        radius = np.float32(radius)
        wide2 = radius * radius - along * along
        wide = np.sqrt(np.maximum(wide2, 0))
        cos, sin = np.cos(lean), np.sin(lean)
        flat = np.abs(sin) < 1e-9
        safe = np.where(flat, 1.0, sin)
        lo, hi = (offset - wide) / safe, (offset + wide) / safe  # where the spoke crosses the two sides
        first = np.where(flat, np.where((offset - wide <= 0) & (offset + wide >= 0), 0.0, np.inf), np.minimum(lo, hi))
        last = np.where(flat, np.inf, np.maximum(lo, hi))
        first, last = np.maximum(first, 0.0), np.minimum(last, spoke)
        # (A hair's breadth of slack: a spoke's end just at the cutter's side, worked out in single precision, is
        # counted as under it.)
        valid = (wide2 > 0) & (cos > 0) & (last >= first - 1e-4) & (spoke > 0)
        last = np.maximum(last, first)
        with np.errstate(invalid="ignore", over="ignore"):  # (spokes it does not meet give nan here: masked)
            if ball:
                # Highest where the spoke meets the ball's side square on (or at the nearest end of what it crosses).
                best = np.where(flat, last, (offset + wide * cos * np.sign(safe)) / safe)
                t = np.clip(best, first, last)
                found = t * cos - radius + np.sqrt(np.maximum(wide2 - (t * sin - offset) ** 2, 0))
            else:
                found = last * cos
        return np.where(valid, found, np.float32(-1e9))

    @classmethod
    def _offset_spoke(cls, spoke, along, lean, half, radius, ball, offset):
        """The most a spoke lifts an offset cutter anywhere within ``half`` of its ``lean``: the ends of that
        range, and where in it the cutter's side or its middle meets the spoke's end."""
        wide = np.sqrt(np.maximum(np.float32(radius) ** 2 - along * along, 0))
        # (A flat cutter's height over a spoke changes only at these: its ends and where a side meets the end.)
        candidates = [lean + half * share for share in np.linspace(-1.0, 1.0, ROTARY_OFFSET_LEANS if ball else 2)]
        for edge in (offset - wide, offset + wide, offset):
            turned = np.arcsin(np.clip(edge / np.maximum(spoke, 1e-6), -1, 1))
            candidates.append(np.clip(turned, lean - half, lean + half))
        candidates.append(np.clip(0.0, lean - half, lean + half))
        return np.max([cls._offset_at(spoke, along, c, radius, ball, offset) for c in candidates], axis=0)

    @staticmethod
    def _offset_bound(spoke, along, low, high, radius, offset):
        """The most a block of spokes up to ``spoke`` long, between leans ``low`` and ``high``, can lift an offset
        cutter (a flat one, which is never lower than a ball): at the lean nearest square on, the spoke cut off
        where it leaves the cutter's width on that side."""
        radius = np.float32(radius)
        wide = np.sqrt(np.maximum(radius * radius - along * along, 0))
        nearest = np.clip(0.0, low, high)
        sin, cos = np.abs(np.sin(nearest)), np.cos(nearest)
        edge = np.where(nearest > 0, offset + wide, wide - offset)  # how far that side of the cutter reaches out
        length = np.where(sin < 1e-9, spoke, np.minimum(spoke, edge / np.maximum(sin, 1e-9)))
        ok = (wide > 0) & ((sin < 1e-9) | (edge > 0)) & (cos > 0)
        # A point under the cutter is at least the gap between its width and the axis to the side: no higher
        # than a spoke's length allows at that distance.
        gap = np.maximum(np.maximum(offset - wide, -(offset + wide)), 0.0)
        highest = np.sqrt(np.maximum(spoke * spoke - gap * gap, 0.0))
        return np.where(ok & (spoke > gap), np.minimum(length * cos, highest), np.float32(-1e9))

    # -------------------------------------------------------------------- reading
    def positions(self):
        """Where the rows of the grid lie along the axis."""
        return self.low + np.arange(self.rows + 1) * self.step
