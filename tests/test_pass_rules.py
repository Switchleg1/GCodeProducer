"""The rules every kind of work applies to its passes (core.cam.pass_rules)."""

import math

import numpy as np

from gcodeproducer.core.cam.pass_rules import cutting, joined, stretches


def test_a_move_cuts_only_more_than_the_least_below_what_is_left():
    assert list(cutting(np.array([-1.0, -0.015, -0.03]), 0.0, 0.02)) == [True, False, True]


def test_stretches_leave_out_the_ends_and_split_only_over_long_gaps():
    on = np.array([False, True, True, False, True, False, False, False, True, False])
    places = np.arange(len(on), dtype=float)
    # Moves of 1 mm: the off move between 2 and 4 spans 1 mm, the three between 4 and 8 span 3 mm.
    assert stretches(on, places, places + 1, 2.0) == [(1, 4), (8, 8)]
    assert stretches(on, places, places + 1, 3.0) == [(1, 8)]  # not more than the gap: kept
    assert stretches(on, places, places, math.inf) == [(1, 8)]
    assert stretches(np.zeros(4, bool), places[:4], places[:4], 1.0) == []


def test_neighbouring_moves_are_made_one_unless_the_value_or_the_way_changes():
    points = np.array([[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [2, 1], [2, 0]], float)
    values = np.array([1, 1, 1, 1, 0.5, 0.5])
    # A corner at (2, 0); at (2, 2) the way turns back and the value changes; the last two moves are one.
    assert list(joined(points, values, 0, 5)) == [0, 2, 4]
    assert list(joined(points, np.ones(6), 2, 5)) == [2, 4]
