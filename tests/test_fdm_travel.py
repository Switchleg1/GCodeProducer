"""FDM output ordering, seam placement and bounded detours."""

import math

import numpy as np
import pytest
from shapely.geometry import LineString, Polygon

from gcodeproducer.core.fdm.path_order import closed_loop, ordered_paths
from gcodeproducer.core.fdm.travel_router import TravelRouter
from gcodeproducer.core.gcode.builder import GCodeBuilder
from gcodeproducer.core.gcode.simulation import simulate
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.stages.fdm.fdm_emit import FDMEmit


OUTER = [(0, 0), (12, 0), (12, 10), (0, 10)]
HOLE = [(5, 3), (7, 3), (7, 7), (5, 7)]


def test_mixed_fill_nearby_in_both_areas_without_moving_a_wall():
    def path(feature, x, y):
        return Path(feature, np.array([(x, y), (x + 1, y)], float))

    wall = path("outer_perimeter", 0, 0)
    near_top, far_top = path("top_infill", 1, 1), path("top_infill", 80, 1)
    near_sparse, far_sparse = path("infill", 2, 2), path("infill", 81, 2)
    near_bottom = path("solid_infill", 4, 3)
    paths = [wall, near_top, far_top, near_bottom, near_sparse, far_sparse, wall]
    result = list(ordered_paths(paths, lambda: (1, 1)))
    assert [id(p) for p in result] == [
        id(p) for p in [wall, near_top, near_sparse, near_bottom, far_top, far_sparse, wall]
    ]
    assert list(ordered_paths([far_top, near_top], lambda: (1, 1))) == [far_top, near_top]


def test_detour_around_hole_within_budget_and_fallback():
    a, b = (2, 5), (10, 5)
    router = TravelRouter([OUTER, HOLE, [(20, 0), (30, 0), (30, 10), (20, 10)]], 3)
    routed = router.route(a, b, 2.0)
    assert len(routed) > 1 and routed[-1] == b
    line = LineString([a, *routed])
    assert Polygon(OUTER, [HOLE]).covers(line)
    assert math.dist(a, b) < line.length <= math.dist(a, b) + 2.0
    assert router.route(a, b, 0.5) == [b]
    assert router.route(a, b, 0.0) == [b]
    assert router.route(a, (22, 5), 50.0) == [(22, 5)]
    assert router.route(a, (3, 5), 5.0) == [(3, 5)]


def test_large_budget_does_not_disable_detours_on_dense_outlines():
    angles = np.linspace(0, 2 * np.pi, 160, endpoint=False)
    remote_hole = [(3 + np.cos(t), 8 + np.sin(t)) for t in angles]
    a, b = (2, 5), (10, 5)
    router = TravelRouter([OUTER, HOLE, remote_hole], 3)
    small = router.route(a, b, 2.0)
    large = router.route(a, b, 100 * 150.0)
    assert len(small) > 1 and len(large) > 1
    assert LineString([a, *large]).length <= LineString([a, *small]).length
    assert Polygon(OUTER, [HOLE, remote_hole]).covers(LineString([a, *large]))
    assert router.detours == 2


def test_simplified_travel_checks_original_hole_and_can_fall_back():
    a, b = (2, 5), (10, 5)
    for tolerance in (0.1, 20.0):
        router = TravelRouter([OUTER, HOLE], 3, simplification=tolerance)
        route = router.route(a, b, 4.0)
        assert len(route) > 1
        assert Polygon(OUTER, [HOLE]).covers(LineString([a, *route]))
        assert ((0, 0.0) in router._waypoints) == (tolerance == 20.0)


def test_island_jump_moves_to_facing_edges_when_budget_allows():
    other = [(16, 2), (23, 2), (23, 12), (16, 12)]
    router = TravelRouter([OUTER, other], 3)
    a, b = (4, 1), (20, 11)
    route = router.route(a, b, 8.0)
    assert len(route) == 3 and route[-1] == b
    source, dest = Polygon(OUTER), Polygon(other)
    assert source.covers(LineString([a, route[0]]))
    assert dest.covers(LineString([route[1], b]))
    direct = LineString([a, b])
    routed = LineString([a, *route])
    assert routed.difference(router.region).length < direct.difference(router.region).length
    assert routed.length <= direct.length + 8.0
    assert router.bridges == 1
    assert router.route(a, b, 0.001) == [b]


@pytest.mark.parametrize(
    "end,avoid,force,expected",
    [
        ((4.5, 5), False, False, False),  # inside threshold reached, but disabled
        ((4.5, 5), False, True, True),  # inside threshold reached
        ((4, 5), False, True, False),  # meets open minimum, not the inside threshold
        ((10, 5), False, False, True),  # open space, no routing
        ((10, 5), True, False, False),  # selected detour stays inside
        ((10, 5), True, True, True),  # long even after avoiding the hole
        ((-0.5, 5), False, False, True),  # leaves the island
    ],
)
def test_retract_policy_uses_chosen_route(end, avoid, force, expected):
    builder = GCodeBuilder()
    builder.travel(2, 5)
    path = Path("infill", np.array([end, (end[0] + 0.25, end[1])], float))
    params = {
        "retraction_mode": "separate" if force else "open",
        "min_travel_retract": 1.5,
        "inside_travel_retract": 2.5,
    }
    FDMEmit()._print_path(
        builder,
        path,
        path.points,
        0.04,
        1000,
        5000,
        params,
        0.4,
        25,
        0,
        TravelRouter([OUTER, HOLE], builder.dx),
        2.0 if avoid else 0.0,
    )
    assert any(line.params.get("E", 0) < 0 for line in builder.program().lines) == expected


@pytest.mark.parametrize(
    "legacy, mode",
    [
        ({}, "all"),
        ({"retract": False}, "off"),
        ({"retract_open_only": "true", "force_travel_retract": False}, "open"),
        ({"retract_open_only": True}, "separate"),
        ({"retraction_mode": "open", "retract": False}, "open"),
    ],
)
def test_retraction_mode_preserves_legacy_processes(legacy, mode):
    values = FDMEmit.resolve({**legacy, "min_travel_retract": 2.5}, strict=True)
    assert values["retraction_mode"] == mode
    assert values["min_travel_retract"] == 2.5


@pytest.mark.parametrize("relative", [True, False])
@pytest.mark.parametrize(
    "length, expected", [(0.0, []), (1.5, [(4.0, 1.0), (5.0, 1.0)]), (2.0, [(4.0, 1.0), (5.0, 1.0)]), (6.0, [])]
)
def test_coast_follows_path_tail_without_extruding(relative, length, expected):
    builder = GCodeBuilder(relative_e=relative)
    path = Path("infill", np.array([(0.0, 0.0), (4.0, 0.0), (4.0, 1.0), (5.0, 1.0)]))
    params = {"retraction_mode": "off", "coast_length": length}
    FDMEmit()._print_path(builder, path, path.points, 0.05, 1000, 5000, params, 0, 25, 0)
    lines = builder.program().lines
    coasts = [line for line in lines if line.raw.endswith(";coast")]
    assert len(coasts) == len(expected)
    assert all(line.cmd == "G1" and "E" not in line.params for line in coasts)
    assert (builder.x, builder.y) == (5.0, 1.0)
    assert builder.e == pytest.approx(0.05 * (6.0 - (length if coasts else 0.0)))
    if coasts:
        assert [(line.params.get("X", 4.0), line.params.get("Y", 1.0)) for line in coasts] == expected


@pytest.mark.parametrize(
    "settings, budget",
    [
        ({}, 0.0),
        ({"travel_detour_time": 0.25}, 0.25),
        ({"avoid_open_spaces": False, "travel_detour_time": 0.25}, 0.0),
        ({"avoid_open_spaces": True, "travel_detour_time": 0.25}, 0.25),
        ({"avoid_open_spaces": True}, 0.1),
        ({"avoid_open_spaces": True, "travel_detour_time": 0.0}, 0.0),
    ],
)
def test_detour_time_replaces_legacy_checkbox(settings, budget):
    resolved = FDMEmit.resolve(settings, strict=True)
    assert resolved["travel_detour_time"] == budget
    assert "avoid_open_spaces" not in resolved


def test_short_open_crossing_skips_retraction_even_with_lower_inside_threshold():
    builder = GCodeBuilder()
    builder.travel(4.9, 5)
    path = Path("infill", np.array([(5.1, 5), (5.3, 5)]))
    params = {"retraction_mode": "separate", "min_travel_retract": 1.5, "inside_travel_retract": 0.1}
    FDMEmit()._print_path(
        builder, path, path.points, 0.04, 1000, 5000, params, 0.4, 25, 0, TravelRouter([OUTER, HOLE], builder.dx)
    )
    assert not any(line.params.get("E", 0) < 0 for line in builder.program().lines)


def test_dense_route_retries_with_more_waypoints(monkeypatch):
    import gcodeproducer.core.fdm.travel_router as travel_router

    # A single candidate cannot route around both corners of this hole.
    monkeypatch.setattr(travel_router, "TRAVEL_VERTEX_LIMIT", 1)
    a, b = (2, 5), (10, 5)
    router = TravelRouter([OUTER, HOLE], 3)
    line = LineString([a, *router.route(a, b, 100 * 150.0)])
    assert len(line.coords) >= 4
    assert Polygon(OUTER, [HOLE]).covers(line)
    assert router.detours == 1 and router.fallbacks == 0


def test_routed_waypoints_keep_single_decimal_step_in_gcode():
    class Router:
        def route(self, start, end, extra):
            return [(2.0, 3.0), (2.001, 4.0), end]

    builder = GCodeBuilder()
    path = Path("infill", np.array([(4.0, 5.0), (5.0, 5.0)]))
    FDMEmit()._print_path(
        builder, path, path.points, 0.04, 1000, 5000, {"retraction_mode": "off"}, 0, 25, 0, Router(), 20.0
    )
    program = builder.program()
    sim = simulate(program)
    assert [(sim.x[i], sim.y[i]) for i, ln in enumerate(program.lines) if ln.cmd == "G0"] == [
        (2.0, 3.0),
        (2.001, 4.0),
        (4.0, 5.0),
    ]


def test_mixed_infill_setting_migrates_from_output():
    from gcodeproducer.core.pipeline.slice_pipeline import SlicePipeline

    process = SlicePipeline.default("fdm").to_dict()
    next(s for s in process["steps"] if s["stage"] == "fdm_emit")["params"]["optimize_mixed_infill"] = False
    pipe = SlicePipeline.from_dict(process)
    assert "optimize_mixed_infill" not in pipe.step("fdm_emit").params
    assert pipe.step("fdm_infill").params["optimize_mixed_infill"] is False


def test_detour_stays_inside_concave_island():
    outline = [(0, 0), (9, 0), (9, 9), (6, 9), (6, 3), (3, 3), (3, 9), (0, 9)]
    a, b = (1, 7), (8, 7)
    points = TravelRouter([outline], 3).route(a, b, 10.0)
    assert len(points) > 1
    assert Polygon(outline).covers(LineString([a, *points]))


def test_emit_one_retract_for_detour_and_no_extrusion_in_waypoints():
    builder = GCodeBuilder()
    builder.travel(2, 5)
    path = Path("infill", np.array([(10, 5), (11, 5)], float))
    FDMEmit()._print_path(
        builder,
        path,
        path.points,
        0.04,
        1000,
        5000,
        {"retraction_mode": "all", "min_travel_retract": 8.5},
        0.4,
        25,
        0,
        TravelRouter([OUTER, HOLE], builder.dx),
        2.0,
    )
    program = builder.program()
    sim = simulate(program)
    travel_points = [(sim.x[i], sim.y[i]) for i, line in enumerate(program.lines) if line.cmd == "G0"]
    assert len(travel_points) > 2 and travel_points[-1] == (10, 5)
    assert Polygon(OUTER, [HOLE]).covers(LineString(travel_points))
    assert [line.params["E"] for line in program.lines if "E" in line.params] == [-0.4, 0.4, 0.04]


@pytest.mark.parametrize("mode, expected", [("xy", (7, 10)), ("nearest", (4, 0)), ("origin", (0, 0))])
def test_emitted_wall_seam_start_stop(mode, expected):
    builder = GCodeBuilder()
    builder.command("M83")
    builder.travel(4, -1)
    path = Path("outer_perimeter", np.asarray(OUTER, float), closed=True)
    params = {"seam": mode, "seam_x": 7, "seam_y": 25, "retraction_mode": "off"}
    FDMEmit()._print_path(builder, path, path.points, 0.05, 1000, 5000, params, 0, 25, 0)
    program = builder.program()
    sim = simulate(program)
    first = next(i for i, line in enumerate(program.lines) if "E" in line.params)
    assert (sim.px[first], sim.py[first]) == expected
    assert (sim.x[-1], sim.y[-1]) == expected
    assert sim.de.sum() == pytest.approx(44 * 0.05)
    np.testing.assert_array_equal(path.points, OUTER)


def test_target_aligns_nested_walls_on_facing_edges():
    target = np.array([7, 20])
    inner = np.array([(1, 1), (11, 1), (11, 9), (1, 9)])
    assert tuple(closed_loop(np.array(OUTER), target)[0]) == (7, 10)
    assert tuple(closed_loop(inner, target)[0]) == (7, 9)
