"""Rules every kind of work applies to its passes, stated once: does a move cut, where a pass lifts over a stretch
with nothing to do, and which neighbouring moves are made one.

Three-axis and 4-axis cutters and the laser each call these with their own figures (cam_constants: "What a pass
does where there is nothing to cut"), so a rule cannot drift between them.
"""

from __future__ import annotations

import numpy as np


def cutting(height, left, least):
    """Whether a move at ``height`` cuts what is ``left`` there: it goes more than ``least`` below it (arrays or
    numbers, the same units)."""
    return height < left - least


def stretches(on, starts, ends, gap):
    """The stretches a pass runs, (first, last) indices into ``on`` (in order along it): what is off at its ends is
    left out, and off between two that are on ends a stretch where it spans more than ``gap`` (from the end of the
    one before, ``ends``, to the start of the next, ``starts``: positions along the pass). Empty when none is on."""
    index = np.flatnonzero(on)
    if not len(index):
        return []
    starts, ends = np.asarray(starts, float), np.asarray(ends, float)
    split = np.flatnonzero(starts[index[1:]] - ends[index[:-1]] > gap)
    firsts, lasts = index[np.r_[0, split + 1]], index[np.r_[split, len(index) - 1]]
    return [(int(a), int(b)) for a, b in zip(firsts, lasts)]


def joined(points, values, first, last):
    """Which moves of a stretch (first to last, moves between ``points``) start a new move when neighbours are made
    one: where the value changes, or the way turns a corner or back. ``points``: the positions that say the way
    (XY, or along and round an axis). Indices of the moves that start one, from ``first``."""
    points = np.asarray(points, float)
    move = np.diff(points[first : last + 2], axis=0)
    length = np.linalg.norm(move, axis=1)
    turns = np.abs(move[1:, 0] * move[:-1, 1] - move[1:, 1] * move[:-1, 0]) > 1e-9 * np.maximum(
        length[1:] * length[:-1], 1e-12
    )
    back = (move[1:] * move[:-1]).sum(axis=1) < 0
    values = np.asarray(values)[first : last + 1]
    return first + np.flatnonzero(np.r_[True, (values[1:] != values[:-1]) | turns | back])
