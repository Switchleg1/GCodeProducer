"""VerticalRays — straight up or down through a mesh from a point, fast enough to follow the mouse."""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.geometry.kernel import ray_triangles


class VerticalRays:
    """A mesh's triangles binned by their XY extent, so a vertical ray tests only those over its point (a
    two-million-triangle relief: about half a second for every triangle, a few milliseconds for its bin)."""

    def __init__(self, mesh, per_cell=16, widest=64):
        """``per_cell``: about how many triangles a cell of the bins holds (count); ``widest``: a triangle over
        more cells than this (a model's flat bottom, two triangles over all of it) is tested by every ray
        instead of being binned (count)."""
        self.tris = np.asarray(mesh.vertices, float)[np.asarray(mesh.triangles)]
        count = len(self.tris)
        lo, hi = self.tris[:, :, :2].min(axis=1), self.tris[:, :, :2].max(axis=1)
        self.low = lo.min(axis=0) if count else np.zeros(2)
        size = (hi.max(axis=0) - self.low) if count else np.ones(2)
        self.cell = max(math.sqrt(max(float(size[0] * size[1]), 1e-9) * per_cell / max(count, 1)), 1e-3)
        self.shape = np.maximum(1, np.ceil(size / self.cell).astype(np.int64) + 1)
        first = np.floor((lo - self.low) / self.cell).astype(np.int64)
        last = np.floor((hi - self.low) / self.cell).astype(np.int64)
        wide = last - first + 1
        spans = wide[:, 0] * wide[:, 1]
        self.big = np.flatnonzero(spans > widest)
        spans = np.where(spans > widest, 0, spans)
        owner = np.repeat(np.arange(count), spans)
        local = np.arange(len(owner)) - np.repeat(np.cumsum(spans) - spans, spans)
        cx = first[owner, 0] + local % wide[owner, 0]
        cy = first[owner, 1] + local // wide[owner, 0]
        key = cx * self.shape[1] + cy
        order = np.argsort(key, kind="stable")
        self.members = owner[order]
        self.starts = np.searchsorted(key[order], np.arange(self.shape[0] * self.shape[1] + 1))

    def hit(self, x, y, z, up=True):
        """Distance from (x, y, z) straight up (or down) to the nearest triangle, inf if none."""
        cell = np.floor((np.array([x, y]) - self.low) / self.cell).astype(np.int64)
        if np.any(cell < 0) or np.any(cell >= self.shape):
            return math.inf
        key = int(cell[0] * self.shape[1] + cell[1])
        index = np.concatenate([self.members[self.starts[key] : self.starts[key + 1]], self.big])
        if not len(index):
            return math.inf
        direction = np.array([0.0, 0.0, 1.0 if up else -1.0])
        return ray_triangles(np.array([x, y, z], float), direction, self.tris[index])[0]
