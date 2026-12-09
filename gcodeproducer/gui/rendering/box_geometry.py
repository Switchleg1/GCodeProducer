"""Boxes in the Prepare view: their corners for drawing, and where a ray meets one."""

from __future__ import annotations

import math

import numpy as np


def box_corners(b):
    """The eight corners of a box, bottom four then top four."""
    return np.array(
        [
            [b.x0, b.y0, b.z0],
            [b.x1, b.y0, b.z0],
            [b.x1, b.y1, b.z0],
            [b.x0, b.y1, b.z0],
            [b.x0, b.y0, b.z1],
            [b.x1, b.y0, b.z1],
            [b.x1, b.y1, b.z1],
            [b.x0, b.y1, b.z1],
        ],
        np.float32,
    )


def ray_box(o, d, b):
    """Slab test: distance along the ray to the box, or inf."""
    lo = np.array([b.x0, b.y0, b.z0])
    hi = np.array([b.x1, b.y1, b.z1])
    with np.errstate(divide="ignore", invalid="ignore"):
        t1 = (lo - o) / d
        t2 = (hi - o) / d
    tmin = np.nanmax(np.minimum(t1, t2))
    tmax = np.nanmin(np.maximum(t1, t2))
    if tmax < max(tmin, 0.0):
        return math.inf
    return float(tmin if tmin > 0 else tmax)
