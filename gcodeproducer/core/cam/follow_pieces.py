"""The stretches of a Contour pass that cut, when it follows other operations."""

from __future__ import annotations


import numpy as np

from .cam_constants import FOLLOW_CUT_LEAST


def cutting_pieces(lines, before, gap, step, margin=0.0):
    """``lines`` (XYZ paths, in order) without their stretches with nothing to cut longer than ``gap`` mm:
    (the pieces, in order; mm kept; mm left out).

    ``before(xy)`` gives the Z the material stands at for this cutter at each point before the pass: a move cuts
    where it goes more than FOLLOW_CUT_LEAST below it (looked at every ``step`` mm along it). A stretch with
    nothing to cut at the start or the end of a line is left out whatever its length; shorter ones between cuts
    are kept, so a piece is never broken up for less than lifting is worth. A piece starts and ends ``margin`` mm
    before and after its cuts where the line goes on: the cutter comes down over ground with nothing to cut and
    meets the material going along, not straight down beside it.
    """
    pieces, kept, dropped = [], 0.0, 0.0
    step = max(float(step), 1e-6)
    for line in lines:
        line = np.asarray(line, float)
        if len(line) < 2:
            continue
        move = np.diff(line, axis=0)
        length = np.linalg.norm(move, axis=1)
        along = np.r_[0.0, np.cumsum(length)]  # distance along the line at each of its points
        total = float(along[-1])
        if total <= 0:
            continue
        # The line in stretches of at most a step, none across one of its points.
        count = np.maximum(1, np.ceil(length / step).astype(np.int64))
        owner = np.repeat(np.arange(len(move)), count)
        share = (np.arange(len(owner)) - np.repeat(np.cumsum(count) - count, count)) / count[owner]
        start = along[owner] + share * length[owner]
        end = start + length[owner] / count[owner]
        middle = line[owner] + ((share + 0.5 / count[owner]) * 1.0)[:, None] * move[owner]
        cutting = middle[:, 2] < before(middle[:, :2]) - FOLLOW_CUT_LEAST
        if not cutting.any():
            dropped += total
            continue
        # Stretches with nothing to cut: left out at the ends, and between cuts when longer than the gap.
        edges = np.flatnonzero(np.diff(np.r_[False, cutting, False].astype(np.int8)))
        spans = [[float(start[a]), float(end[b - 1])] for a, b in zip(edges[::2], edges[1::2])]
        merged = [spans[0]]
        for a, b in spans[1:]:
            if a - merged[-1][1] <= gap:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        for a, b in merged:
            a, b = max(0.0, a - margin), min(total, b + margin)
            inner = line[(along > a + 1e-9) & (along < b - 1e-9)]
            ends = np.column_stack([np.interp([a, b], along, line[:, k]) for k in range(line.shape[1])])
            piece = np.vstack([ends[:1], inner, ends[1:]])
            if len(piece) >= 2 and b - a > 1e-9:
                pieces.append(piece)
                kept += b - a
                dropped -= b - a
        dropped += total
    return pieces, kept, dropped
