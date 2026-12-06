import numpy as np
import pytest
from gcodeproducer.core.cam.hybrid_stock import HybridStock


def test_whole_cutter_hits_ridge_even_with_centre_in_clear_strip():
    s = HybridStock((-6, -5, 6, 5), -5, 0, 4.0, 0.5)
    for y in (-2.02, 2.02):
        s.cut((-5, y, -2), (5, y, -2), 2.0)
    assert not s.occupied(0, 0.5, -2)
    assert s.occupied(0, 0, -2)
    assert not s.clear_at_depth((-2, 0.5), (2, 0.5), 0.6, -2)
    assert s.clear_at_depth((-2, 1), (2, 1), 0.2, -2)
    s.cut((0, 0, 0), (0, 0, -3), 0.3)
    assert not s.occupied(0, 0, -2)
    assert s.occupied(1, 0, -2)


def test_display_and_travel_both_preserve_subcell_ridge():
    from shapely.geometry import Polygon, Point
    from shapely.ops import unary_union
    from types import SimpleNamespace
    from gcodeproducer.core.cam.planner.link_planner import LinkPlanner
    from gcodeproducer.core.cam.sweep_surface import surface

    s = HybridStock((-6, -5, 6, 5), -5, 0, 4.0, 0.5)
    for y in (-2.02, 2.02):
        s.cut((-4, y, -2), (4, y, -2), 2.0)
    mesh = surface(s, [-2], 0.005).reshape(-1, 3, 3)
    top = unary_union([Polygon(t[:, :2]) for t in mesh if np.all(t[:, 2] == 0)])
    assert top.contains(Point(0, 0)) and not top.covers(Point(0, 0.05))
    links = LinkPlanner(15, 1, 0.5, True, 0.6)
    grid = SimpleNamespace(contact=lambda *args: False, height_at=lambda *args: -2, hybrid=s)
    assert not links.stay_at_depth(grid, np.array([-2, 0.5, -2]), [2, 0.5], -2)
    assert links.stay_at_depth(grid, np.array([-2, 1, -2]), [2, 1], -2)


def test_incremental_bounds_match_sweeps():
    s = HybridStock((-3, -3, 3, 3), -6, 0, 1.0, 0.36)
    rng = np.random.default_rng(341)
    xy = rng.uniform(-3, 3, (100, 2))
    for _ in range(20):
        a, b = rng.uniform([-4, -4, -7], [4, 4, 1], (2, 3))
        s.cut(a, b, rng.uniform(0.1, 2.0))
        for x, y in xy:
            h = s.height(x, y)
            for z in (-3.0, h, h - 0.001):
                assert s.occupied(x, y, z) == (h > z)


def test_a_travel_the_sweeps_cannot_show_clear_goes_up_only_as_far_as_they_can():
    """A skin the height grid cannot see stands between two cuts: a short retract over it is not sent to Safe Z
    (the cat's paw: 919 travels at Z8), but as little higher as the recorded sweeps show clear, or just above the
    stock's top."""
    from types import SimpleNamespace
    from gcodeproducer.core.cam.planner.link_planner import LinkPlanner

    s = HybridStock((-6, -5, 6, 5), -5, 0, 4.0, 0.5)
    for y in (-2.02, 2.02):
        s.cut((-4, y, -2), (4, y, -2), 2.0)  # a skin along y = 0, up to the top (Z0)
    links = LinkPlanner(15, 1, 0.5, True, 0.6)

    def grid(height):
        """A height grid that cannot see the skin: ``height`` everywhere."""
        return SimpleNamespace(
            contact=lambda *args: False, height_at=lambda *args: height, max_height_along=lambda *args: height, hybrid=s
        )

    across = np.array([0.0, -1.5, -2.0]), (0.0, 1.5)
    assert links.travel_height(grid(-2.0), *across, -2.0) == pytest.approx(1.0)  # over the skin: the top + 1 mm
    s.cut((-4, 0, -1.4), (4, 0, -1.4), 0.6)  # the skin taken down to Z-1.4
    assert links.travel_height(grid(-2.5), *across, -2.0) == pytest.approx(-1.0)  # 0.5 mm up from Z-1.5: clear
    assert links.travel_height(grid(-2.0), *across, -2.0) == pytest.approx(-1.0)  # clear as it is
