"""RotaryDrop — how low a cutter's tip can come over the model in 4-axis work, from the model's own triangles.

The cutter stands upright over the turning axis (or to its side by an
offset) with the stock turned to an angle; seen from the cutter the model is
its triangles turned the other way. The tip's height is the classic
drop-cutter test against each triangle under the cutter: a flat end over a
corner, along an edge or over a face, and for a ball nose the sphere resting
on a corner, an edge or a face. The highest wins.

Unlike the model as a distance from the axis in each direction
(:class:`RotarySurface`), this sees into a groove between two fins, or under
an ear: what a direction passes through before it meets model further out is
air here, as it is.

Only the triangles that can be under the cutter are tried. They are kept in
bins by place along the axis and angle round it, and only the triangles that
could hold the cutter above a guess less a margin are tried first. Points
whose answer comes out lower than that are tried again with every triangle
that could be under the cutter at all. (The guess is the model straight under
the cutter's middle, from the distance model: the tip can be no lower, up to
the distance model's rounding.)

Holding-tab rods (round, on the axis) count as model too.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.four_axis.four_axis_constants import (
    ROTARY_EXACT_ALONG,
    ROTARY_EXACT_BATCH,
    ROTARY_EXACT_BINS,
    ROTARY_EXACT_MARGIN,
)


class RotaryDrop:
    """The model's triangles about the turning axis, binned, and cutter heights over them (see the module)."""

    def __init__(self, mesh, axis, grid, rods=()):
        """``rods``: the holding tabs' rods, (from, to along the axis, radius) each."""
        self.axis, self.grid, self.rods = axis, grid, list(rods)
        vertices = np.asarray(mesh.vertices, float)
        along = vertices[:, axis.along]
        across = axis.sign * (vertices[:, axis.side] - axis.centre[0])  # sideways, in the sense angles grow
        up = vertices[:, 2] - axis.centre[1]
        triangles = np.asarray(mesh.triangles)
        self.along = along[triangles]  # (T, 3)
        self.across = across[triangles]
        self.up = up[triangles]
        self.reach = np.hypot(self.across, self.up).max(axis=1)  # the furthest each reaches from the axis
        self.first_along, self.last_along = self.along.min(axis=1), self.along.max(axis=1)
        self.bin_along = ROTARY_EXACT_ALONG
        self._index()

    # -------------------------------------------------- what the grid knows
    @property
    def columns(self):
        return self.grid.columns

    @property
    def turn(self):
        return self.grid.turn

    @property
    def step(self):
        return self.grid.step

    @property
    def low(self):
        return self.grid.low

    @property
    def rows(self):
        return self.grid.rows

    @property
    def resolution(self):
        return self.grid.resolution

    @property
    def radius(self):
        return self.grid.radius

    def positions(self):
        return self.grid.positions()

    # -------------------------------------------------------------- binning
    def _index(self):
        """Each triangle in the bins of place along the axis and angle round it it reaches into."""
        count = ROTARY_EXACT_BINS
        self.bins = count
        angle = np.mod(np.arctan2(self.across, self.up), 2 * math.pi)
        ordered = np.sort(angle, axis=1)
        gaps = np.diff(np.c_[ordered, ordered[:, :1] + 2 * math.pi], axis=1)
        widest = gaps.argmax(axis=1)
        rows = np.arange(len(angle))
        start = ordered[rows, (widest + 1) % 3]
        span = 2 * math.pi - gaps[rows, widest]
        # A triangle round the axis (its outline about the axis holds it) reaches every angle.
        a, b, c = (np.stack([self.across[:, k], self.up[:, k]], axis=1) for k in range(3))

        def side(p, q):
            return p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]

        s1, s2, s3 = side(a, b), side(b, c), side(c, a)
        around = ((s1 >= 0) & (s2 >= 0) & (s3 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0))
        first_angle = np.floor(start / (2 * math.pi) * count).astype(np.int64)
        many = np.where(around, count, np.ceil((start + span) / (2 * math.pi) * count).astype(np.int64) - first_angle)
        many = np.minimum(np.maximum(many, 1), count)
        first_angle = np.where(around, 0, first_angle)
        low = self.grid.low
        first_along = np.floor((self.along.min(axis=1) - low) / self.bin_along).astype(np.int64)
        last_along = np.floor((self.along.max(axis=1) - low) / self.bin_along).astype(np.int64)
        self.along_bins = int(max(last_along.max(), 0)) + 2
        first_along = np.clip(first_along, 0, self.along_bins - 1)
        last_along = np.clip(last_along, 0, self.along_bins - 1)
        rows_n = last_along - first_along + 1
        per = rows_n * many
        triangle = np.repeat(np.arange(len(angle)), per)
        k = np.arange(len(triangle)) - np.repeat(np.cumsum(per) - per, per)
        bin_row = first_along[triangle] + k // many[triangle]
        bin_col = (first_angle[triangle] + k % many[triangle]) % count
        key = bin_row * count + bin_col
        order = np.argsort(key, kind="stable")
        self.members = triangle[order]
        self.starts = np.searchsorted(key[order], np.arange(self.along_bins * count + 1))

    # -------------------------------------------------------------- heights
    def drop_at(self, along, angle, radius, ball=False, offset=0.0):
        """The lowest height above the axis a cutter's tip can take at points (``along``, ``angle`` in radians),
        the cutter ``offset`` to the side of the axis (see RotarySurface.drop_at)."""
        along, angle = np.broadcast_arrays(np.asarray(along, float).ravel(), np.asarray(angle, float).ravel())
        guess = self._under(along, angle, offset)
        out = np.zeros(len(along))
        for start in range(0, len(along), ROTARY_EXACT_BATCH):
            part = slice(start, start + ROTARY_EXACT_BATCH)
            out[part] = self._batch(along[part], angle[part], guess[part], float(radius), ball, float(offset))
        for low, high, rod in self.rods or ():
            out = np.maximum(out, self._rod(along, low, high, rod, float(radius), ball, float(offset)))
        return out

    @staticmethod
    def _rod(along, low, high, rod, radius, ball, offset):
        """The tip's height resting on a rod of radius ``rod`` round the axis from ``low`` to ``high`` along it."""
        gap = np.maximum(np.maximum(low - along, along - high), 0.0)
        wide2 = radius * radius - gap * gap
        wide = np.sqrt(np.maximum(wide2, 0.0))
        if ball:  # the ball's cross-section there, a circle of that half width, resting on the rod's
            height = np.sqrt(np.maximum((rod + wide) ** 2 - offset * offset, 0.0)) - radius
        else:  # the flat end's part nearest the axis sideways
            side = np.where(np.abs(offset) <= wide, 0.0, np.abs(offset) - wide)
            height = np.where(side < rod, np.sqrt(np.maximum(rod * rod - side * side, 0.0)), 0.0)
        return np.where(wide2 > 0, height, 0.0)

    def _under(self, along, angle, offset):
        """A height the tip cannot be below: the model straight under the cutter's middle, as far as the distance
        model holds it there (no further out than the model reaches along that direction)."""
        grid = self.grid
        row = np.clip(np.rint((along - grid.low) / grid.step).astype(np.int64), 0, grid.rows)
        here = grid.radius[row, np.rint(np.mod(angle, 2 * math.pi) / grid.turn).astype(np.int64) % grid.columns]
        if offset:
            slant = np.arcsin(np.clip(offset / np.maximum(here, 1e-6), -1, 1))
            column = np.rint(np.mod(angle + slant, 2 * math.pi) / grid.turn).astype(np.int64) % grid.columns
            reach = grid.radius[row, column]
            return np.sqrt(np.maximum(reach.astype(float) ** 2 - offset * offset, 0.0))
        return here.astype(float)

    def _batch(self, along, angle, guess, radius, ball, offset):
        best = np.zeros(len(along))
        floor_ = np.maximum(guess - ROTARY_EXACT_MARGIN, 0.0)
        todo = np.arange(len(along))
        for _ in range(2):
            found = self._tried(along[todo], angle[todo], floor_[todo], radius, ball, offset)
            best[todo] = np.maximum(best[todo], found)
            again = best[todo] < floor_[todo] - 1e-9  # lower than the triangles tried could show: try them all
            if not again.any():
                break
            todo = todo[again]
            floor_[todo] = 0.0
        return best

    def _tried(self, along, angle, floor_, radius, ball, offset):
        """The tip's height at each point from the triangles that could hold it at ``floor_`` or above."""
        count = self.bins
        # Points of a spoke under the cutter at or above the floor lean within these angles of the cutter's.
        # (From the nearest a point can be, the floor, to the furthest any triangle reaches: the sin of the lean
        # is the side over the distance, so its extremes are at one or the other.)
        reach = np.maximum(floor_, 1e-6)
        furthest = max(float(self.reach.max()), 1e-6)
        near_side, far_side = offset - radius, offset + radius
        low_lean = np.minimum(
            np.arcsin(np.clip(near_side / reach, -1, 1)), math.asin(min(1.0, max(-1.0, near_side / furthest)))
        )
        high_lean = np.maximum(
            np.arcsin(np.clip(far_side / reach, -1, 1)), math.asin(min(1.0, max(-1.0, far_side / furthest)))
        )
        low_lean = np.where(np.abs(near_side) < reach, low_lean, -math.pi / 2)
        high_lean = np.where(np.abs(far_side) < reach, high_lean, math.pi / 2)
        low_lean = np.where(floor_ > 0, low_lean, -math.pi / 2)
        high_lean = np.where(floor_ > 0, high_lean, math.pi / 2)
        first_col = np.floor((angle + low_lean) / (2 * math.pi) * count).astype(np.int64)
        n_col = np.floor((angle + high_lean) / (2 * math.pi) * count).astype(np.int64) - first_col + 1
        n_col = np.minimum(n_col, count)
        first_row = np.clip(np.floor((along - radius - self.grid.low) / self.bin_along).astype(np.int64), 0, None)
        last_row = np.clip(
            np.floor((along + radius - self.grid.low) / self.bin_along).astype(np.int64), None, self.along_bins - 1
        )
        n_row = np.maximum(last_row - first_row + 1, 0)
        per = n_row * n_col
        point = np.repeat(np.arange(len(along)), per)
        k = np.arange(len(point)) - np.repeat(np.cumsum(per) - per, per)
        key = (first_row[point] + k // n_col[point]) * count + (first_col[point] + k % n_col[point]) % count
        sizes = self.starts[key + 1] - self.starts[key]
        pair_point = np.repeat(point, sizes)
        k = np.arange(len(pair_point)) - np.repeat(np.cumsum(sizes) - sizes, sizes)
        triangle = self.members[np.repeat(self.starts[key], sizes) + k]
        keep = (
            (self.reach[triangle] > floor_[pair_point])
            & (self.first_along[triangle] <= along[pair_point] + radius)
            & (self.last_along[triangle] >= along[pair_point] - radius)
        )
        pair_point, triangle = pair_point[keep], triangle[keep]
        if len(triangle):  # (a triangle in several of the bins looked in is tried once)
            unique = np.unique(pair_point.astype(np.int64) * len(self.reach) + triangle)
            pair_point, triangle = unique // len(self.reach), unique % len(self.reach)
        best = np.zeros(len(along))
        if len(triangle):
            heights = self._contact(along[pair_point], angle[pair_point], triangle, radius, ball, offset)
            np.maximum.at(best, pair_point, heights)
        return best

    def _contact(self, along, angle, triangle, radius, ball, offset):
        """The tip's height resting on each triangle (vertices, edges, face), -inf where it is not under it."""
        cos, sin = np.cos(angle)[:, None], np.sin(angle)[:, None]
        across, up = self.across[triangle], self.up[triangle]
        a = self.along[triangle] - along[:, None]  # (P, 3): along the axis from the cutter's middle
        x = across * cos - up * sin - offset  # sideways from the cutter's middle
        z = up * cos + across * sin  # height above the axis, seen from the cutter
        # Only triangles that reach under the cutter's width sideways (those along it are already sorted out).
        under = (x.min(axis=1) <= radius) & (x.max(axis=1) >= -radius)
        if not under.all():
            out = np.full(len(triangle), -np.inf)
            if under.any():
                out[under] = self._contact(along[under], angle[under], triangle[under], radius, ball, offset)
            return out
        r2 = radius * radius
        d2 = a * a + x * x
        inside = d2 <= r2
        if ball:
            best = np.where(inside, z + np.sqrt(np.maximum(r2 - d2, 0)) - radius, -np.inf).max(axis=1)
        else:
            best = np.where(inside, z, -np.inf).max(axis=1)
        for i, j in ((0, 1), (1, 2), (2, 0)):
            best = np.maximum(best, self._edge(a[:, i], x[:, i], z[:, i], a[:, j], x[:, j], z[:, j], radius, ball))
        return np.maximum(best, self._face(a, x, z, radius, ball))

    @staticmethod
    def _edge(a1, x1, z1, a2, x2, z2, radius, ball):
        da, dx, dz = a2 - a1, x2 - x1, z2 - z1
        flat2 = da * da + dx * dx
        ok = flat2 > 1e-18
        length = np.sqrt(np.maximum(flat2, 1e-36))
        ea, ex = da / length, dx / length
        foot = -(a1 * ea + x1 * ex)  # along the edge, from its first end, to nearest the cutter's middle
        side2 = a1 * a1 + x1 * x1 - foot * foot  # the square of how far the edge's line passes from the middle
        r2 = radius * radius
        reach2 = r2 - side2
        ok &= reach2 >= 0
        if ball:
            slope = dz / length
            rise = np.sqrt(1 + slope * slope)
            wide = np.sqrt(np.maximum(reach2, 0))
            touch = foot + wide * slope / rise  # where along the edge the ball rests on it (uphill of the middle)
            ok &= (touch >= 0) & (touch <= length)
            height = z1 + slope * foot + wide * rise - radius
            return np.where(ok, height, -np.inf)
        root = np.sqrt(np.maximum(reach2, 0))
        out = np.full(a1.shape, -np.inf)
        for u in (foot - root, foot + root):  # where the edge crosses the flat end's rim
            hit = ok & (u >= 0) & (u <= length)
            out = np.where(hit, np.maximum(out, z1 + dz * u / length), out)
        return out

    @staticmethod
    def _face(a, x, z, radius, ball):
        p1 = np.stack([a[:, 0], x[:, 0], z[:, 0]], axis=1)
        e1 = np.stack([a[:, 1] - a[:, 0], x[:, 1] - x[:, 0], z[:, 1] - z[:, 0]], axis=1)
        e2 = np.stack([a[:, 2] - a[:, 0], x[:, 2] - x[:, 0], z[:, 2] - z[:, 0]], axis=1)
        normal = np.cross(e1, e2)
        length = np.linalg.norm(normal, axis=1)
        normal = normal / np.maximum(length, 1e-30)[:, None]
        normal *= np.where(normal[:, 2] < 0, -1.0, 1.0)[:, None]  # the side the cutter comes from
        nz = normal[:, 2]
        ok = (length > 1e-18) & (nz > 1e-9)
        horizontal = np.hypot(normal[:, 0], normal[:, 1])
        if ball:
            pa, px = -radius * normal[:, 0], -radius * normal[:, 1]  # where the ball touches, seen from above
        else:
            scale = np.where(horizontal > 1e-12, radius / np.maximum(horizontal, 1e-12), 0.0)
            pa, px = -normal[:, 0] * scale, -normal[:, 1] * scale  # the rim's point the plane is highest at
        # The plane's height there, and whether the point lies on the triangle.
        da, dx = pa - p1[:, 0], px - p1[:, 1]
        height = p1[:, 2] - (normal[:, 0] * da + normal[:, 1] * dx) / np.maximum(nz, 1e-12)
        det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        safe = np.where(np.abs(det) > 1e-18, det, 1.0)
        u = (da * e2[:, 1] - dx * e2[:, 0]) / safe
        v = (e1[:, 0] * dx - e1[:, 1] * da) / safe
        ok &= (np.abs(det) > 1e-18) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        if ball:
            height = height + radius * nz - radius
        return np.where(ok, height, -np.inf)
