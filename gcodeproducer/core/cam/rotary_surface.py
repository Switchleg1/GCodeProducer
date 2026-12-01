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

from .cam_constants import ROTARY_BATCH_SAMPLES, ROTARY_SAMPLES_PER_CELL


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
        self.columns = max(8, math.ceil(around / resolution))
        self.turn = 2 * math.pi / self.columns  # radians per column
        self.radius = np.zeros((self.rows + 1, self.columns), np.float32)  # at the nodes; 0: no model

    @classmethod
    def of_mesh(cls, mesh, axis, low, high, resolution, max_cells):
        """The surface of ``mesh`` between ``low`` and ``high`` along the axis."""
        vertices = np.asarray(mesh.vertices, float)
        reach = float(axis.polar(vertices)[2].max()) if len(vertices) else axis.swing
        surface = cls(axis, low, high, resolution, max_cells, reach=max(reach, axis.swing))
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
    def drop(self, radius, ball=False):
        """The lowest height above the axis a cutter's tip can take, at every node of the grid.

        The cutter stands over the axis, pointing at it. A flat cutter of
        ``radius`` is the default (any other shape of that diameter stays
        higher still, so it is never wrong for one); ``ball`` is a ball nose.
        Every node of the model is the outer end of a spoke of model from the
        axis: the cutter is raised over the highest point of each spoke that
        lies under its footprint.
        """
        radius = float(radius)
        if radius <= 0:
            raise ValueError("The cutter radius must be positive")
        rows, columns = self.radius.shape
        reach = int(math.ceil(radius / self.step)) + 1
        padded = np.zeros((rows + 2 * reach, columns), np.float32)
        padded[reach : reach + rows] = self.radius
        # Half the cutter's width at each step along the axis, grown by half a cell: narrower the further along.
        along = np.maximum(np.arange(reach + 1) - 0.5, 0) * self.step
        wide = np.sqrt(np.maximum(radius * radius - along * along, 0.0))
        wide = wide[wide > 0]
        furthest = padded.max(axis=1)
        span = len(wide) - 1  # rows either way the cutter reaches
        window = np.max([furthest[reach + j : reach + j + rows] for j in range(-span, span + 1)], axis=0)
        highest = float(furthest.max())
        tip = np.full((rows, columns), -np.inf, np.float32)
        for k in range(columns // 4 + 1):
            # Grown by half a column: a spoke k columns round is taken as leaning k - 1/2.
            lean = max(k - 0.5, 0) * self.turn
            cos, sin = math.cos(lean), math.sin(lean)
            first, last = 0, rows - 1
            if sin > 0:
                # No spoke leaning this far can lift the cutter above bound; rows already higher are done.
                todo = np.flatnonzero(tip.min(axis=1) < np.minimum(window * cos, radius * cos / sin))
                if not len(todo):
                    break
                first, last = int(todo[0]), int(todo[-1])
            best = tip[first : last + 1]
            for shift in (k, -k) if k else (0,):
                source = np.roll(padded, -shift, axis=1) if shift else padded
                # The highest spoke within w rows either way, w growing: under a cutter that narrows along the
                # axis, the highest spoke of each such stretch lifts it by what the narrowest part there allows.
                most = source[reach + first : reach + last + 1].copy()
                for w, width in enumerate(wide):
                    if w:
                        np.maximum(most, source[reach + first + w : reach + last + 1 + w], out=most)
                        np.maximum(most, source[reach + first - w : reach + last + 1 - w], out=most)
                    if not ball and w + 1 < len(wide) and (sin <= 0 or wide[w + 1] * cos / sin >= highest * cos):
                        continue  # the next, narrower stretch limits no spoke either, and takes in these too
                    np.maximum(best, self._over_spoke(most, width, radius, cos, sin, ball), out=best)
        return np.maximum(tip, 0.0)

    @staticmethod
    def _over_spoke(spoke, wide, radius, cos, sin, ball):
        """Tip height that clears a spoke of model of length ``spoke`` leaning by (cos, sin) from the cutter's axis,
        where the cutter is ``wide`` to each side.
        """
        if not ball:
            if sin <= 0:
                return spoke
            return np.minimum(spoke * np.float32(cos), np.float32(wide * cos / sin))
        # Ball nose: over a point p along the spoke the tip is at p cos - radius + sqrt(wide^2 - (p sin)^2);
        # that is highest at p = wide cos / sin, or at the spoke's end when it is shorter.
        if sin <= 0:
            return spoke - np.float32(radius - wide)
        p = np.minimum(spoke, np.float32(wide * cos / sin))
        inner = np.maximum(np.float32(wide * wide) - (p * np.float32(sin)) ** 2, 0)
        return p * np.float32(cos) - np.float32(radius) + np.sqrt(inner)

    # -------------------------------------------------------------------- reading
    def at(self, grid, along, angle):
        """``grid`` (as from :meth:`drop`) between its nodes: at positions ``along`` and angles (radians)."""
        row = np.clip((np.asarray(along, float) - self.low) / self.step, 0, self.rows)
        column = np.mod(np.asarray(angle, float), 2 * math.pi) / self.turn
        r0 = np.minimum(np.floor(row).astype(np.int64), self.rows - 1) if self.rows else np.zeros_like(row, np.int64)
        c0 = np.floor(column).astype(np.int64) % self.columns
        c1 = (c0 + 1) % self.columns
        fr, fc = row - r0, column - np.floor(column)
        near = grid[r0, c0] * (1 - fc) + grid[r0, c1] * fc
        far = grid[r0 + 1, c0] * (1 - fc) + grid[r0 + 1, c1] * fc
        return near * (1 - fr) + far * fr

    def positions(self):
        """Where the rows of the grid lie along the axis."""
        return self.low + np.arange(self.rows + 1) * self.step
