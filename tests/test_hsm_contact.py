import math

import pytest
from shapely import union_all
from shapely.geometry import Polygon, box

from tools.hsm_contact import contact_angle, occupied_arcs


@pytest.mark.parametrize(
    "radial_width, expected", [(0.0, 0.0), (0.25, 2 * math.degrees(math.acos(0.75))), (1.0, 180.0), (2.0, 360.0)]
)
def test_straight_stock_face_contact_matches_analytic_circle(radial_width, expected):
    stock = box(1.0 - radial_width, -3.0, 3.0, 3.0)
    assert contact_angle((0.0, 0.0), 1.0, stock) == pytest.approx(expected, abs=1e-9)


def test_opposite_stock_faces_form_separate_contact_arcs():
    stock = union_all([box(0.5, -3.0, 3.0, 3.0), box(-3.0, -3.0, -0.5, 3.0)])
    arcs = occupied_arcs((0.0, 0.0), 1.0, stock)
    assert len(arcs) == 3  # the positive-X patch is split by the angular seam
    assert contact_angle((0.0, 0.0), 1.0, stock) == pytest.approx(240.0)


def test_inside_corner_and_cleared_hole():
    corner = box(0, 0, 3, 3)
    outline = box(-3, -3, 3, 3)
    cleared = Polygon(outline.exterior.coords, [box(-2, -2, 2, 2).exterior.coords])
    assert contact_angle((0.0, 0.0), 1.0, corner) == pytest.approx(90.0)
    assert contact_angle((0.0, 0.0), 1.0, cleared) == 0.0
    assert contact_angle((0.0, 0.0), 1.0, outline) == 360.0


def test_translation_and_scale_do_not_change_contact():
    assert contact_angle((100.0, -50.0), 4.0, box(102.0, -65.0, 120.0, -30.0)) == pytest.approx(120.0)
