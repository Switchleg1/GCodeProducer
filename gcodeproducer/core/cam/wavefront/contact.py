"""Cutting a path through planar stock while measuring the cutter contact angle."""

import math
import numpy as np

from shapely import dwithin, points, prepare
from shapely.geometry import LineString, box

from gcodeproducer.core.cam.cut_contact import chunk_contact
from .wavefront_constants import CUT_SEGMENTS


def cutting_pieces(path, stock, radius, *, run_out=1.0, closed=False, run_in=None):
    """Keep the stretches of a dense path that touch stock, with a short run in and out through air.

    run_in, if given, is the run in through air before each stretch; otherwise run_out.
    """
    run_in = run_out if run_in is None else run_in
    if stock.is_empty or len(path) < 2:
        return []
    xy = np.asarray(path, float)[:, :2]
    lo, hi = xy.min(axis=0) - radius, xy.max(axis=0) + radius
    near = stock.intersection(box(lo[0], lo[1], hi[0], hi[1]))  # far faster than measuring the whole stock
    if near.is_empty:
        return []
    prepare(near)
    touching = dwithin(near, points(xy), radius - 1e-6).tolist()
    if not any(touching):
        return []
    if closed and not all(touching):
        # Start in the middle of the longest stretch of air so no piece straddles the seam.
        n, best, i = len(path) - 1, (0, 0), 0
        while i < n:
            if touching[i]:
                i += 1
                continue
            j = i
            while j - i < n and not touching[(j + 1) % n]:
                j += 1
            best = max(best, (j - i + 1, i))
            i = j + 1
        first = (best[1] + best[0] // 2) % n
        path, touching = path[first:] + path[1 : first + 1], touching[first:] + touching[1 : first + 1]
    along = [0.0]
    for a, b in zip(path, path[1:]):
        along.append(along[-1] + math.dist(a, b))
    spans, i = [], 0
    while i < len(path):
        if touching[i]:
            j = i
            while j + 1 < len(path) and touching[j + 1]:
                j += 1
            lo, hi = along[i] - run_in, along[j] + run_out
            if spans and lo <= spans[-1][1]:
                spans[-1][1] = hi
            else:
                spans.append([lo, hi])
            i = j
        i += 1
    pieces = []
    for lo, hi in spans:
        piece = [q for q, d in zip(path, along) if lo <= d <= hi]
        if len(piece) > 1 and LineString(piece).length >= 0.3:
            pieces.append(piece)
    return pieces


def cut(path, stock, radius, sample_step, *, where=None, tally=None, stop_above=None, measure="angle", ends=None):
    """Sampled peak contact and updated stock; chunked so each replay stays local.

    where, if given, receives the distance along the path of the peak sample.
    tally, if given, is [angle x distance, distance, distance in contact] and is added to.
    stop_above, if given, ends the replay at the first sample over it: the cut is refused
    anyway, and the returned stock is then not the stock after the cut.
    measure is what the peak (and stop_above) is: the contact 'angle' in degrees, or the
    engaged 'width' as a share of the cutter diameter. The tally is always of angles.
    ends, if given as (mm, factor), lets the first and last mm of the path reach factor times
    the limit: the peak is then reported scaled to the limit that applies where it occurs,
    so comparing it with stop_above still decides the cut.
    """
    total = sum(math.dist(a, b) for a, b in zip(path, path[1:])) if ends else 0.0
    peak, chunk, length, travelled = 0.0, [path[0]], 0.0, 0.0
    for i in range(1, len(path)):
        chunk.append(path[i])
        length += math.dist(path[i - 1], path[i])
        if length >= 6.0 or i == len(path) - 1:
            xs, ys = zip(*chunk)
            reach = radius + 0.01
            local = stock.intersection(box(min(xs) - reach, min(ys) - reach, max(xs) + reach, max(ys) + reach))
            across = [] if measure == "width" else None
            angles, steps = chunk_contact(chunk, local, radius, sample_step, widths=across)
            for angle, step, value in zip(angles, steps, across if across is not None else angles):
                travelled += step
                if tally is not None:
                    tally[0] += angle * step
                    tally[1] += step
                    tally[2] += step if angle > 0 else 0.0
                if ends and (travelled < ends[0] or total - travelled < ends[0]):
                    value = value / ends[1]  # A short transient where the cut starts or ends.
                if value > peak:
                    peak = value
                    if where is not None:
                        where[:] = [travelled]
                    if stop_above is not None and peak > stop_above:
                        return peak, stock
            stock = stock.difference(LineString(chunk).buffer(radius, quad_segs=CUT_SEGMENTS))
            chunk, length = [path[i]], 0.0
    return peak, stock
