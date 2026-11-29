"""Easing a front back toward cleared ground where it would cut wider than the limit."""

import math
import numpy as np

from shapely.geometry import LineString, box

from gcodeproducer.core.cam.cut_contact import chunk_contact
from .wavefront_constants import CUT_SEGMENTS, RELIEF_GRID, RELIEF_MARGIN, RELIEF_RETURN, RELIEF_SLOPE, RELIEF_TARGET


def profile(path, stock, radius, sample_step, *, ends=None):
    """Engaged width at every sample of a path: (distance along, width as a share of the diameter).

    The replay is the one contact.cut makes (in stretches, each against the
    stock the stretches before it left), but it is not stopped at the first
    sample over a limit. ends, as (mm, factor), scales the first and last mm
    down by factor as cut does, so the values compare with the same limit.
    """
    total = sum(math.dist(a, b) for a, b in zip(path, path[1:]))
    along, values, chunk, length, travelled = [], [], [path[0]], 0.0, 0.0
    for i in range(1, len(path)):
        chunk.append(path[i])
        length += math.dist(path[i - 1], path[i])
        if length >= 6.0 or i == len(path) - 1:
            xs, ys = zip(*chunk)
            reach = radius + 0.01
            local = stock.intersection(box(min(xs) - reach, min(ys) - reach, max(xs) + reach, max(ys) + reach))
            across = []
            _, steps = chunk_contact(chunk, local, radius, sample_step, widths=across)
            for step, value in zip(steps, across):
                travelled += step
                if ends and (travelled < ends[0] or total - travelled < ends[0]):
                    value = value / ends[1]
                along.append(travelled)
                values.append(value)
            stock = stock.difference(LineString(chunk).buffer(radius, quad_segs=CUT_SEGMENTS))
            chunk, length = [path[i]], 0.0
    return np.asarray(along), np.asarray(values)


def relieve(path, stock, radius, limit, sample_step, *, most, ends=None, side=1):
    """The path moved toward cleared ground where its cut is wider than the limit, or None.

    A front is the cleared region grown by one stepover. Where the stock has
    a hollow (an earlier pass turned there) the cutter is wrapped by it and
    cuts wider than the stepover, usually for under a millimetre of travel.
    Refusing the whole front for that and cutting all of it at a smaller
    stepover leaves the rest of the front well under the limit. Here each sample over the limit is
    moved toward the cleared side
    in proportion to how far it is over (a cut twice as wide as the limit
    steps in half as far), tapering off along the path so it stays smooth: at
    RELIEF_SLOPE before the spot and the gentler RELIEF_RETURN after it. The stock left
    behind is the next front's. Returns None where nothing is over the limit.

    most is the furthest any point may move (the stepover: further would be
    behind the front this one grew from). side is 1 with the stock on the
    left of the path, -1 on the right. The caller replays the result; a move
    changes the heading, and with it the width, so it may take a few rounds.
    """
    if len(path) < 2:
        return None
    along, values = profile(path, stock, radius, sample_step, ends=ends)
    if not len(values):
        return None
    # In a hollow of the stock the cutter is wrapped, and its cut is wider than the distance it steps
    # in by some factor; stepping in less narrows it in proportion.
    excess = most * np.maximum(0.0, 1.0 - RELIEF_TARGET * limit / np.maximum(values, 1e-9))
    if not (values > limit).any():
        return None
    xy = np.asarray(path, float)[:, :2]
    seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    at = np.concatenate(([0.0], np.cumsum(seg)))
    total = float(at[-1])
    grid = np.linspace(0.0, total, max(2, math.ceil(total / RELIEF_GRID) + 1))
    # The most any sample near a grid point is over, then spread along the path as a cone.
    need = np.zeros(len(grid))
    np.maximum.at(need, np.clip(np.rint(along / total * (len(grid) - 1)).astype(int), 0, len(grid) - 1), excess)
    need = np.minimum(need, most)
    pitch = total / (len(grid) - 1)
    # Coming back out to the front the cutter heads into the stock, and a heading only a few degrees
    # into a wall widens the cut by a good share of the limit: that way the path moves slowly. Moving
    # back before the spot it heads away from the stock and may do so quickly.
    for i in range(1, len(grid)):
        need[i] = max(need[i], need[i - 1] - RELIEF_RETURN * pitch)
    for i in range(len(grid) - 2, -1, -1):
        need[i] = max(need[i], need[i + 1] - RELIEF_SLOPE * pitch)
    moved = need > 1e-6
    if not moved.any():
        return None
    # Original points where nothing moves; the grid (with a margin) where it does.
    reach = math.ceil(RELIEF_MARGIN / pitch)
    count = np.concatenate(([0], np.cumsum(moved)))
    index = np.arange(len(grid))
    near = count[np.minimum(len(grid), index + reach + 1)] > count[np.maximum(0, index - reach)]
    still = ~np.interp(at, grid, near.astype(float)).astype(bool)
    still[[0, -1]] = True
    where = np.unique(np.concatenate((at[still], grid[near])))
    x, y = np.interp(where, at, xy[:, 0]), np.interp(where, at, xy[:, 1])
    # Heading over a short span either side, so a corner of the path does not kink the result.
    span = max(pitch, 0.5)
    ahead, behind = np.minimum(total, where + span), np.maximum(0.0, where - span)
    dx = np.interp(ahead, at, xy[:, 0]) - np.interp(behind, at, xy[:, 0])
    dy = np.interp(ahead, at, xy[:, 1]) - np.interp(behind, at, xy[:, 1])
    norm = np.hypot(dx, dy)
    norm[norm == 0] = 1.0
    shift = side * np.interp(where, grid, need)
    out = np.column_stack((x + shift * dy / norm, y - shift * dx / norm))
    result = [tuple(q) for q in out.tolist()]
    return [q for i, q in enumerate(result) if i == 0 or math.dist(q, result[i - 1]) > 1e-9]
