"""Fewer triangles for a mesh that has far more than its use needs (vertex clustering)."""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.geometry.geometry_constants import REDUCE_AIM, REDUCE_NEAR, REDUCE_ROUNDS
from gcodeproducer.core.geometry.mesh import Mesh


def cluster(mesh: Mesh, cell: float) -> Mesh:
    """``mesh`` with all the vertices in each cube of side ``cell`` merged into one, at their mean.

    No vertex moves further than the cube's diagonal (``cell`` x 1.73).
    Triangles that collapse to a line or a point go, as do the second of two
    identical triangles and both of a pair lying back to back (a wall thinner
    than a cell, closed up into a sheet). A closed solid stays closed; detail
    smaller than a cell is lost. Fast and simple, not optimal: it does not
    keep more triangles where the surface curves.
    """
    vertices = np.asarray(mesh.vertices, float)
    triangles = np.asarray(mesh.triangles)
    if cell <= 0 or not len(triangles):
        return mesh
    keys = np.floor((vertices - vertices.min(axis=0)) / cell).astype(np.int64)
    span = keys.max(axis=0) + 1
    flat = (keys[:, 0] * span[1] + keys[:, 1]) * span[2] + keys[:, 2]
    _, group, count = np.unique(flat, return_inverse=True, return_counts=True)
    group = group.ravel()
    merged = np.zeros((len(count), 3))
    np.add.at(merged, group, vertices)
    merged /= count[:, None]
    faces = group[triangles]
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    if len(faces):
        # Each face turned to start at its lowest index keeps its winding: identical faces then match exactly.
        first = np.argmin(faces, axis=1)
        faces = np.take_along_axis(faces, (first[:, None] + np.arange(3)) % 3, axis=1)
        faces = np.unique(faces, axis=0)
        # A face and the same face wound the other way (a, c, b): a collapsed thin wall. Both go.
        n = len(merged)
        code = (faces[:, 0] * n + faces[:, 1]) * n + faces[:, 2]
        back = (faces[:, 0] * n + faces[:, 2]) * n + faces[:, 1]
        faces = faces[~np.isin(code, back)]
    used, remap = np.unique(faces, return_inverse=True)
    return Mesh(merged[used], remap.reshape(-1, 3).astype(np.int64))


def within(mesh: Mesh, tolerance: float) -> Mesh:
    """``mesh`` with fewer triangles, no vertex moved further than ``tolerance`` (mm)."""
    return cluster(mesh, tolerance / math.sqrt(3.0))


def to_count(mesh: Mesh, most: int) -> Mesh:
    """``mesh`` with about ``most`` triangles or fewer, for drawing; unchanged if it has no more than that.

    The cell is first guessed from the surface's area (a surface cut into
    cells has about two triangles a cell) and corrected up to REDUCE_ROUNDS
    times from the count it gave.
    """
    triangles = np.asarray(mesh.triangles)
    if most <= 0 or len(triangles) <= most:
        return mesh
    t = np.asarray(mesh.vertices, float)[triangles]
    area = float(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2)
    cell = math.sqrt(2.0 * max(area, 1e-12) / most)
    best = None
    for _ in range(REDUCE_ROUNDS):
        tried = cluster(mesh, cell)
        got = len(tried.triangles)
        if got <= most and (best is None or got > len(best.triangles)):
            best = tried
        if REDUCE_NEAR * most <= got <= most:
            break
        # The count goes with one over the cell squared; aim a little under the limit.
        cell *= math.sqrt(got / (REDUCE_AIM * most))
    return tried if best is None else best
