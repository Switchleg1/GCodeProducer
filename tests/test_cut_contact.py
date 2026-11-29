"""The one contact measurement: its two evaluators agree, and it reads what a cut is."""

import numpy as np
import pytest
from shapely import contains_xy, distance, points
from shapely.geometry import LineString, Point, box

from gcodeproducer.core.cam.cam_constants import CONTACT_FLOOR
from gcodeproducer.core.cam.cut_contact import grid_contact, path_contact

RADIUS = 2.0
MOVE = [(0.0, 0.0), (1.0, 0.0)]
CUTS = {  # material, (left mm, right mm, width share) of a move along +X from the origin
    "side cut on the right": (box(-10, -10, 30, -1.2), (0.0, 0.8, 0.2)),
    "side cut on the left": (box(-10, 1.2, 30, 10), (0.8, 0.0, 0.2)),
    "half the cutter": (box(-10, -10, 30, 0), (0.0, 2.0, 0.5)),
    "slot": (box(-10, -10, 30, 10), (2.0, 2.0, 1.0)),
    "air": (box(-10, -10, 30, -2.5), (0.0, 0.0, 0.0)),
}


def exact(material):
    return lambda x, y, t: contains_xy(material, x, y)


@pytest.mark.parametrize("name", CUTS)
def test_width_and_sides_of_plain_cuts(name):
    material, expected = CUTS[name]
    left, right, width, lengths = path_contact(MOVE, False, material, RADIUS)
    assert (left[0], right[0], width[0]) == pytest.approx(expected, abs=1e-6)
    assert lengths[0] == pytest.approx(1.0)
    # The height-field evaluator tests points along the edge: within one point's stretch of it.
    assert grid_contact((0, 0, 0), (1, 0, 0), RADIUS, exact(material))[:3] == pytest.approx(expected, abs=0.04)


@pytest.mark.parametrize(
    "material, path",
    [
        (box(2.5, -10, 30, 10), MOVE),  # running head-on into a wall
        (box(-10, -10, 30, -1.5), [(0.0, 0.0), (1.0, 0.3)]),  # closing on a wall at a slant
        (Point(2.6, 1.2).buffer(1.0), [(0.0, 0.0), (0.8, 0.0)]),  # a boss ahead and to the left
    ],
)
def test_both_evaluators_agree_on_other_shapes(material, path):
    left, right, width, _ = path_contact(path, False, material, RADIUS)
    by_grid = grid_contact((*path[0], 0), (*path[1], 0), RADIUS, exact(material))
    assert by_grid[:3] == pytest.approx((left[0], right[0], width[0]), abs=0.04)


def test_both_evaluators_agree_on_a_pass_beside_an_earlier_one():
    """Stock as each side keeps it: polygons less a sweep, and grid cells whose centre a sweep missed."""
    t = np.linspace(0.1, 1.4, 200)
    first = LineString(np.c_[20 * np.cos(t), 20 * np.sin(t)])
    second = np.c_[20.5 * np.cos(t), 20.5 * np.sin(t)]
    pitch = 0.05
    centres = np.arange(pitch / 2, 40, pitch)
    x, y = np.meshgrid(centres, centres)
    standing = distance(points(x.ravel(), y.ravel()), first).reshape(x.shape) > RADIUS

    def cells(px, py, t):
        col = np.clip((px / pitch).astype(int), 0, len(centres) - 1)
        row = np.clip((py / pitch).astype(int), 0, len(centres) - 1)
        return standing[row, col] & (px > 0) & (px < 40) & (py > 0) & (py < 40)

    exact_width = path_contact(second, False, box(0, 0, 40, 40).difference(first.buffer(RADIUS)), RADIUS)[2]
    grid_width = [grid_contact((*a, 0), (*b, 0), RADIUS, cells)[2] for a, b in zip(second, second[1:])]
    inner = slice(20, -20)  # away from the ends of the earlier pass
    assert np.abs(np.asarray(grid_width)[inner] - exact_width[inner]).max() * 2 * RADIUS < 2 * pitch
    assert exact_width[inner].mean() * 2 * RADIUS == pytest.approx(0.547, abs=0.01)  # 0.5 mm over, outside a curve


def test_a_grazing_move_is_never_air():
    # Within the rounding of two sweeps (0.002 mm) of touching: no sample sees it, and it still is not air.
    material = box(-10, -10, 30, -RADIUS - 0.001)
    assert path_contact([(0.0, 0.0), (3.0, 0.0)], False, material, RADIUS)[2][0] == CONTACT_FLOOR
    clear = box(-10, -10, 30, -RADIUS - 0.01)
    assert path_contact([(0.0, 0.0), (3.0, 0.0)], False, clear, RADIUS)[2][0] == 0


def test_a_closed_path_measures_its_closing_segment():
    square = [(0, 0), (6, 0), (6, 6), (0, 6)]
    left, right, width, lengths = path_contact(square, True, box(-20, -20, 20, 20), RADIUS)
    assert len(width) == 4 and lengths.tolist() == [6, 6, 6, 6]
    assert (width > 0.95).all()
