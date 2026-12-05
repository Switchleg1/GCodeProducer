"""An image as a height map: a closed solid whose top stands as high as the image is bright.

Each point of the image (averaged down to at most ``options.cells`` along its
longer side) is a point of the top surface: its brightness, from 0 (black) to
1 (white), times the relief, on a base. The solid is closed (walls down to a
flat underside at Z0) so every workflow can use it like any STL: its top is
row 0 of the image at the far side (+Y), as the image is seen from above.
"""

from __future__ import annotations

import numpy as np

from .mesh import Mesh


def reduced(brightness, cells):
    """``brightness`` (rows, columns) averaged over whole blocks so that neither side has more than ``cells``."""
    brightness = np.asarray(brightness, float)
    rows, columns = brightness.shape
    block = max(1, -(-max(rows, columns) // max(int(cells), 2)))
    if block == 1:
        return brightness
    rows, columns = rows // block * block, columns // block * block
    if not rows or not columns:
        return brightness
    return brightness[:rows, :columns].reshape(rows // block, block, columns // block, block).mean(axis=(1, 3))


def height_map_mesh(brightness, options):
    """The solid of ``brightness`` (rows, columns; 0 black to 1 white; row 0 the top of the image) as ``options``
    (HeightMapOptions) says: a Mesh, its underside at Z0, one corner at the origin."""
    values = np.clip(reduced(brightness, options.cells), 0.0, 1.0)
    rows, columns = values.shape
    if rows < 2 or columns < 2:
        raise ValueError("The image is too small for a height map: it needs at least 2 x 2 points")
    if options.width <= 0 or options.relief < 0 or options.base < 0 or options.relief + options.base <= 0:
        raise ValueError("A height map needs a width above zero and some height (relief or base)")
    if not options.lighter_higher:
        values = 1.0 - values
    step = options.width / (columns - 1)
    x = np.arange(columns) * step
    y = (rows - 1 - np.arange(rows)) * step  # row 0 at the far side
    gx, gy = np.meshgrid(x, y)
    top = np.column_stack([gx.ravel(), gy.ravel(), (options.base + options.relief * values).ravel()])
    index = np.arange(rows * columns).reshape(rows, columns)
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]  # a far-left, d near-left
    faces = [np.column_stack([a.ravel(), d.ravel(), c.ravel()]), np.column_stack([a.ravel(), c.ravel(), b.ravel()])]
    # The rim, counter-clockwise seen from above: near side left to right, right side, far side, left side.
    rim = np.r_[index[-1, :-1], index[1:, -1][::-1], index[0, 1:][::-1], index[:-1, 0]]
    low = top[rim] * [1.0, 1.0, 0.0]
    first = len(top)
    lower = first + np.arange(len(rim))
    after, lower_after = np.roll(rim, -1), np.roll(lower, -1)
    faces.append(np.column_stack([rim, lower, lower_after]))  # the walls, facing out
    faces.append(np.column_stack([rim, lower_after, after]))
    centre = first + len(rim)
    faces.append(np.column_stack([np.full(len(rim), centre), lower_after, lower]))  # the underside, facing down
    middle = [[options.width / 2, (rows - 1) * step / 2, 0.0]]
    return Mesh(np.vstack([top, low, middle]), np.vstack(faces).astype(np.int64))
