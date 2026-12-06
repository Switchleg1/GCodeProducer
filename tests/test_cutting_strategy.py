"""Operation-specific strategy controls and real X/Y path directions."""

import os
from types import SimpleNamespace
import numpy as np
import pytest
from shapely.ops import unary_union
from shapely.geometry import box

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication
from gcodeproducer.core.cam import CAMSetup, Operation, Depth, Reference
from gcodeproducer.core.cam.reference_shape import ReferenceShape
from gcodeproducer.core.cam.surface_paths import surface_raster
from gcodeproducer.stages.base import StageContext
from tests.helpers import MODEL_POCKET, surface_job, assert_program_clear
from gcodeproducer.core.cam.surface_band import SurfaceBand


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_operation_specific_choices_and_hidden_rows(app):
    from gcodeproducer.gui.editors.cam_editor import CAMEditor
    from gcodeproducer.core.libraries.profile import Profile

    editor = CAMEditor()
    editor.set_tools([Profile("tool", "Cutter")])
    editor.add_tool()
    try:
        for kind in ("pocket", "contour", "profile", "drill"):
            editor.kind.setCurrentIndex(editor.kind.findData(kind))
            editor.add_operation()
            labels = [editor.strategy.itemText(i) for i in range(editor.strategy.count())]
            expected = (
                ["Wall-parallel contours", "Raster lines X", "Raster lines Y", "Adaptive clearing"]
                if kind == "pocket"
                else ["Wall-parallel contours", "Raster lines X", "Raster lines Y", "Spiral from the centre"]
                if kind == "contour"
                else []
            )
            assert labels == expected
            form = editor.operation_form
            assert form.labelForField(editor.strategy).text() == "Cutting strategy"
            assert editor.strategy.isHidden() == (not expected)
            assert form.labelForField(editor.strategy).isHidden() == (not expected)
            assert editor.side.isHidden() == (kind != "profile")
            assert form.labelForField(editor.side).isHidden() == (kind != "profile")
            assert [editor.side.itemText(i) for i in range(editor.side.count())] == ["Outside", "Inside", "Middle"]
            editor.cutter.lead_angle.setValue(4.5)
            assert editor.operation().lead_angle == 4.5
            assert CAMSetup.from_dict(editor.setup.to_dict()).groups[0].operations[-1].lead_angle == 4.5
            if kind == "contour":
                assert editor.cutter.lead_in.isEnabled() and editor.cutter.lead_out.isEnabled()
                assert all(field.isEnabled() for field in editor.cutter.feed_controls.values())
                editor.cutter.feed_controls["slotting_feed"].setValue(42)
                assert editor.operation().slotting_feed == 42
            if expected:
                strategy = "adaptive" if kind == "pocket" else "raster_y"
                editor.strategy.setCurrentIndex(editor.strategy.findData(strategy))
                assert editor.operation().strategy == strategy
                restored = CAMSetup.from_dict(editor.setup.to_dict())
                assert restored.groups[0].operations[-1].strategy == strategy
                assert not hasattr(editor, "adaptive_engagement")  # the stepover is Adaptive's limit
                assert "engagement limit" in editor.cutter.stepover.toolTip()
                if strategy == "adaptive":
                    editor.cutter.stepover.setValue(12.5)
                    assert CAMSetup.from_dict(editor.setup.to_dict()).groups[0].operations[-1].stepover == 12.5
    finally:
        editor.close()


def test_hidden_fields_and_legacy_on_are_not_silently_overwritten(app):
    from gcodeproducer.gui.editors.cam_editor import CAMEditor
    from gcodeproducer.core.libraries.profile import Profile

    editor = CAMEditor()
    editor.set_tools([Profile("tool", "Cutter")])
    editor.add_tool()
    editor.kind.setCurrentIndex(editor.kind.findData("profile"))
    editor.add_operation()
    try:
        op = editor.operation()
        op.side = "on"
        op.strategy = "raster_y"
        editor.rebuild()
        assert editor.side.currentIndex() == -1
        editor.name.setText("Legacy centerline")
        editor._edit()
        assert op.side == "on" and op.strategy == "raster_y"
        editor.side.setCurrentIndex(editor.side.findData("inside"))
        assert op.side == "inside"
    finally:
        editor.close()


@pytest.mark.parametrize("kind", ["pocket", MODEL_POCKET])
@pytest.mark.parametrize("strategy,axis", [("raster_x", 0), ("raster_y", 1)])
def test_planar_clearing_raster_axis(libset, kind, strategy, axis):
    from gcodeproducer.core.cam.planning import generate

    shape = ReferenceShape("rectangle", "edge", (10, 8), (30, 22), 0)
    job, _ = surface_job(
        libset, kind=kind, refs=[Reference("drawing", [shape.id])], end=Depth("absolute", -2), strategy=strategy
    )
    job.cam_setup.reference_shapes = [shape]
    generate(job, StageContext())
    paths = [np.asarray(p.points) for layer in job.layers for p in layer.paths if not p.closed]
    assert paths
    for p in paths:
        delta = np.diff(p[:, :2], axis=0)
        assert np.abs(delta[:, 1 - axis]).max() < 1e-6
        assert np.abs(delta[:, axis]).max() > 1


@pytest.mark.parametrize("strategy,axis", [("raster_x", 0), ("raster_y", 1)])
@pytest.mark.parametrize("direction", ["climb", "conventional"])
def test_contour_one_way_lines_cut_the_same_way_in_order_across_the_whole_width(strategy, axis, direction):
    """One path per line (the cutter lifts back to the start of the next), never reordered."""
    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.full(len(xy), -2.0))
    paths = surface_raster(SurfaceBand(box(0, 0, 10, 6), surface, 1, 1, -5, 0, direction=direction), strategy=strategy)
    assert len(paths) > 5
    across = [float(p[0, 1 - axis]) for p in paths]
    assert np.all(np.diff(across) > 0)  # in order, stepping one way
    # Climb keeps the uncut lines on the right (M3): along X that is travelling -X, along Y +Y.
    climb_sign = -1 if axis == 0 else 1
    sign = climb_sign if direction == "climb" else -climb_sign
    for p in paths:
        assert np.ptp(p[:, 1 - axis]) < 1e-9  # a straight line
        assert np.all(np.sign(np.diff(p[:, axis])) == sign)  # cut one way
        assert np.ptp(p[:, axis]) > (10 if axis == 0 else 6) - 0.01  # the whole width


@pytest.mark.parametrize("strategy,axis", [("raster_x", 0), ("raster_y", 1)])
def test_contour_one_way_staying_down_returns_over_the_cut_line_without_lifting(strategy, axis):
    """Stay down between contours: one path, each line cut one way and travelled back over exactly."""
    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.full(len(xy), -2.0))
    lifting = surface_raster(SurfaceBand(box(0, 0, 10, 6), surface, 1, 1, -5, 0, direction="climb"), strategy=strategy)
    (p,) = surface_raster(
        SurfaceBand(box(0, 0, 10, 6), surface, 1, 1, -5, 0, direction="climb", stay_down=True), strategy=strategy
    )
    p = p[np.r_[True, np.any(np.abs(np.diff(p, axis=0)) > 1e-9, axis=1)]]
    across = p[:, 1 - axis]
    assert np.all(np.diff(across) >= -1e-9)  # same order, stepping one way
    assert len(np.unique(np.round(across, 6))) == len(lifting)
    sign = -1 if axis == 0 else 1
    for line in lifting[:-1]:
        on = p[np.isclose(across, line[0, 1 - axis])]
        turn = np.flatnonzero(np.sign(np.diff(on[:, axis])) == -sign)[0]
        assert np.allclose(on[: turn + 1][[0, -1]], line[[0, -1]])  # the same cut as when lifting
        assert np.allclose(on[: turn + 1][::-1], on[turn : 2 * turn + 1])  # and back over it exactly
    assert not Operation(kind="contour").stay_down_lines  # off unless chosen; old files too


@pytest.mark.parametrize("strategy,axis", [("raster_x", 0), ("raster_y", 1)])
def test_contour_meander_alternates_and_links_without_lifting(strategy, axis):
    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.full(len(xy), -2.0))
    paths = surface_raster(SurfaceBand(box(0, 0, 10, 6), surface, 1, 1, -5, 0, direction="meander"), strategy=strategy)
    assert len(paths) == 1
    delta = np.diff(paths[0][:, :2], axis=0)
    assert delta[:, axis].min() < -1 and delta[:, axis].max() > 1
    assert np.ptp(paths[0][:, 1 - axis]) > 5
    assert np.ptp(paths[0][:, 2]) < 1e-9  # never lifts


def test_contour_lines_cross_cleared_ground_and_gaps_without_stopping():
    """A line traces the whole contour: over ground already at its floor, and over a gap in the selection
    at the top of the material (rising and descending vertically), never cutting outside the selection."""
    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.where(xy[:, 0] < 5, -6.0, 1.0))
    region = box(0, 0, 4, 6).union(box(6, 0, 10, 6))  # a 2 mm gap in the selection at x 4..6
    paths = surface_raster(
        SurfaceBand(region, surface, 1, 1, -5, 0, direction="meander", ceiling=0.0), strategy="raster_x"
    )
    assert len(paths) == 1
    p = paths[0]
    gap = (p[:, 0] > 4 + 1e-6) & (p[:, 0] < 6 - 1e-6)
    assert gap.any() and np.all(p[gap, 2] >= 0.0)  # at or above the top in the gap
    inside = ~gap
    assert np.all(p[inside & (p[:, 0] < 4), 2] == -5.0)  # down at the floor, model below it
    assert np.all(p[inside & (p[:, 0] > 6), 2] == 1.0)  # on the model where it stands above
    moves = np.diff(p, axis=0)
    crossing = np.abs(moves[:, 2]) > 1e-9
    assert np.all((np.linalg.norm(moves[crossing][:, :2], axis=1) < 1e-9) | (np.abs(moves[crossing][:, 2]) < 1.5))


@pytest.mark.parametrize("strategy", ["raster_x", "raster_y"])
def test_contour_axis_strategies_keep_depth_cap_and_model_clearance(libset, strategy):
    from gcodeproducer.core.cam.planning import generate
    from gcodeproducer.stages.cam.cam_emit import CAMEmit

    job, _ = surface_job(libset, kind="contour", strategy=strategy)
    generate(job, StageContext())
    assert len(job.layers) == 10
    assert np.all(-np.diff([0] + [layer.z for layer in job.layers]) <= 1 + 1e-9)
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)
    assert not any("uncleared entry depth" in w for w in job.warnings)


@pytest.mark.parametrize("kind", ["pocket", MODEL_POCKET])
def test_adaptive_incomplete_pass_exports_only_debug_prefix(libset, kind, monkeypatch):
    from copy import deepcopy
    from gcodeproducer.core.cam.planning import generate
    from gcodeproducer.core.cam.wavefront import app_paths
    from gcodeproducer.stages.cam.cam_emit import CAMEmit

    monkeypatch.setattr(app_paths, "WAVEFRONT_LEFT_MM2", -1.0)  # Treat any result as incomplete.
    shape = ReferenceShape("rectangle", "edge", (10, 8), (30, 22), 0)
    job, op = surface_job(
        libset,
        kind=kind,
        refs=[Reference("drawing", [shape.id])],
        end=Depth("absolute", -2),
        strategy="adaptive",
        lead_angle=4.0,
    )
    job.cam_setup.reference_shapes = [shape]
    following = deepcopy(op)
    following.name, following.strategy = "Must not execute", "contour"
    job.cam_setup.groups[0].operations.append(following)
    generate(job, StageContext())
    assert len(job.layers) == 1 and job.layers[0].paths  # Only the first depth: the run stops there.
    assert job.layers[0].paths[0].closed  # The helix orbit the lead planner ramps on.
    assert any(w.startswith("DEBUG ONLY") for w in job.warnings)
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert job.program.to_text().startswith(";DEBUG ONLY")
    assert "Must not execute" not in job.program.to_text()


def test_adaptive_can_return_a_covered_cut_but_never_falls_back_for_tabs():
    from shapely.geometry import LineString, Point
    from gcodeproducer.core.cam.operations.pocket_generator import pocket_paths

    area = box(-3, -3, 3, 3)
    stock = Point(0, 0).buffer(1)
    op = Operation(kind="pocket", limit_by_model=True, strategy="adaptive")
    paths = pocket_paths(op, [], area, 3.0, "climb", material=stock)
    assert paths and paths[0].closed and not any(p.closed for p in paths[1:])  # Orbit, then stay-down cuts.
    assert all(
        p.stay_down and p.stay_down_from == tuple(paths[i].points[-1 if not paths[i].closed else 0])
        for i, p in enumerate(paths[1:])
        if p.stay_down
    )
    swept = unary_union(
        [LineString(np.vstack((p.points, p.points[:1])) if p.closed else p.points).buffer(1.5) for p in paths]
    )
    assert stock.difference(swept).area < 1e-3
    with pytest.raises(ValueError, match="tab-protected.*No contour fallback"):
        pocket_paths(op, [], area, 3.0, "climb", tabs=True)


def test_loading_a_setup_leaves_out_operations_this_version_does_not_have():
    old = [
        {"kind": "pocket3d", "name": "An old 3D pocket", "start": {}, "end": {}},
        {"kind": "pocket", "name": "Old strategy", "strategy": "trochoidal", "start": {}, "end": {}},
        {"kind": "contour3d", "name": "An old 3D contour", "start": {}, "end": {}},
    ]
    # A setting that is gone is simply not read; the operation is kept.
    kept = {"kind": "pocket", "name": "Kept", "limit_by_model": True, "protect_model": False, "start": {}, "end": {}}
    setup = CAMSetup.from_dict({"groups": [{"tool_id": "tool", "operations": [*old, kept]}], "stock": {"margin": 3.5}})
    assert [(o.name, o.kind, o.limit_by_model) for o in setup.groups[0].operations] == [("Kept", "pocket", True)]
    assert setup.unread == ("An old 3D pocket", "Old strategy", "An old 3D contour")
    assert setup.stock.margin == 3.5  # the rest of the setup is read
    assert "unread" not in setup.to_dict() and CAMSetup.from_dict(setup.to_dict()).unread == ()
    with pytest.raises(ValueError, match="Unsupported CAM operation kind"):
        Operation(kind="pocket3d")
    with pytest.raises(ValueError, match="Unsupported cutting strategy"):
        Operation(kind="contour", strategy="contour")
    # One name for wall contours in both kinds (a Pocket's was "contour" until 0.3.41: such a saved operation
    # is left out and reported, not converted).
    old_wall = {"kind": "pocket", "name": "Old wall contours", "strategy": "contour", "start": {}, "end": {}}
    assert CAMSetup.from_dict({"groups": [{"tool_id": "tool", "operations": [old_wall]}]}).unread == (
        "Old wall contours",
    )
    assert Operation(kind="contour").strategy == "wall_parallel" == Operation(kind="pocket").strategy
    assert Operation(kind="profile", strategy="contour").strategy is None  # kinds without strategies have none
    assert [Operation(kind=k).name for k in ("pocket", "profile", "drill", "contour")] == [
        "Pocket",
        "Profile",
        "Drill",
        "Contour",
    ]


def _hands(paths, area):
    from shapely.geometry import LineString
    from gcodeproducer.core.cam.cut_contact import path_contact

    stock, left, right = area, 0.0, 0.0
    for path in paths:
        q = np.asarray(path.points, float)
        if path.closed:
            q = np.vstack((q, q[:1]))
        for a, b in zip(q, q[1:]):
            l, r, e, lengths = path_contact(np.array([a, b]), False, stock, 2.0)
            if 1e-6 < e[0] < 0.9:  # one-sided cuts only, not slots or air
                left += float(lengths[0]) * (l[0] > r[0])
                right += float(lengths[0]) * (r[0] > l[0])
            stock = stock.difference(LineString([a, b]).buffer(2.0))
    return left, right


@pytest.mark.parametrize("direction", ["climb", "conventional"])
def test_adaptive_follows_the_cutting_direction_and_its_orbit_turns_the_same_way(direction):
    """M3 spindle: climb keeps uncut stock on the right of the cutter's travel, like G41."""
    from shapely.geometry import LinearRing
    from gcodeproducer.core.cam.operations.pocket_generator import pocket_paths

    area = box(0, 0, 30, 20)
    op = Operation(kind="pocket", limit_by_model=True, strategy="adaptive")
    paths = pocket_paths(op, [], area, 4.0, direction, material=area)
    left, right = _hands(paths, area)
    assert (right > 5 * left) if direction == "climb" else (left > 5 * right)
    ccw = direction == "climb"
    assert paths[0].closed and LinearRing(paths[0].points).is_ccw == ccw  # the orbit the helix ramps down on
    centre = np.asarray(paths[0].points, float).mean(axis=0)
    spiral = np.asarray(paths[1].points, float)[:60] - centre
    turned = np.unwrap(np.arctan2(spiral[:, 1], spiral[:, 0]))
    assert (turned[-1] > turned[0]) == ccw  # the spiral carries on the same way


def test_adaptive_meander_cuts_fronts_from_the_nearer_end_instead_of_travelling_back():
    from gcodeproducer.core.cam.operations.pocket_generator import pocket_paths

    area = box(0, 0, 60, 30)
    op = Operation(kind="pocket", limit_by_model=True, strategy="adaptive")
    travel = {}
    for direction in ("climb", "meander"):
        paths = pocket_paths(op, [], area, 4.0, direction, material=area)
        left, right = _hands(paths, area)
        travel[direction] = (left, right)
    assert travel["meander"][0] > 0.05 * sum(travel["meander"])  # both hands
    assert travel["climb"][0] < 0.02 * sum(travel["climb"])  # climb stays climb
    from shapely import from_wkt
    from pathlib import Path
    from gcodeproducer.core.cam.wavefront.planner import clear_pocket

    pocket = from_wkt(Path("examples/hsm-shapes/l-shape.wkt").read_text())
    one, both = (
        clear_pocket(pocket, 2.0, wall_pull_back=False, wall_profile=False, leave_wall_crescents=True, both_ways=b)[2]
        for b in (False, True)
    )
    assert both.link_feed_mm < 0.5 * one.link_feed_mm  # far less travel back over cut ground
    assert both.reachable_residual_mm2 < 0.05


def test_adaptive_walks_up_to_a_cutter_radius_from_the_area_edge_whatever_the_stock_to_leave():
    """The selected area (plus overcut) is a wall: the cutter's edge comes up to it, never past it.

    Stock to leave belongs to the part; the generator keeps it from the part's shadow and passes
    stock_applied, so the area's own edge is not pulled in by it.
    """
    from shapely import distance, points
    from gcodeproducer.core.cam.wavefront.app_paths import wavefront_paths

    area = box(0, 0, 40, 25)
    op = Operation(kind="pocket", limit_by_model=True, strategy="adaptive", stock=1.0)
    paths = wavefront_paths(op, area, 4.0, "climb", material=area, stock_applied=True)
    xy = np.vstack([np.asarray(p.points, float)[:, :2] for p in paths])
    gap = distance(area.exterior, points(xy))
    assert area.buffer(-2.0 + 1e-6).covers(points(xy)).all()  # never past a cutter radius from the edge
    assert gap.min() == pytest.approx(2.0, abs=0.02)  # and right up to it
    shrunk = wavefront_paths(op, area, 4.0, "climb", material=area)  # the old rule: stock from every wall
    assert distance(area.exterior, points(np.vstack([np.asarray(p.points)[:, :2] for p in shrunk]))).min() > 2.9


@pytest.mark.parametrize("direction", ["climb", "conventional", "meander"])
def test_contour_spiral_starts_at_the_centre_and_covers_the_area(direction):
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from gcodeproducer.core.cam.surface_paths import surface_spiral

    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.full(len(xy), -2.0))
    region = box(0, 0, 10, 6)
    paths = surface_spiral(SurfaceBand(region, surface, 1, 1, -5, 0, direction=direction))
    *paths, edge = paths
    # The last pass goes round the edge of the area, the stock inside it on the climb side.
    from shapely.geometry import LinearRing

    assert region.exterior.buffer(1e-6).covers(LineString(edge[:, :2])) and LineString(
        edge[:, :2]
    ).length == pytest.approx(32)
    assert LinearRing(edge[:-1, :2]).is_ccw == (direction == "conventional")
    assert np.allclose(paths[0][0], (5, 3, -2))  # the centre of the area
    first = paths[0][:, :2] - (5, 3)
    turned = np.unwrap(np.arctan2(first[5:, 1], first[5:, 0]))
    # Climb (M3) keeps the uncut turns outside on the right: counter-clockwise. Meander as climb.
    assert (turned[-1] > turned[0]) == (direction != "conventional")
    assert np.all(np.diff(np.hypot(first[:, 0], first[:, 1])) > -1e-9)  # only ever outwards
    assert len(paths) > 3  # cut off at the walls: lifts between
    for p in paths:
        assert region.buffer(1e-6).covers(LineString(p[:, :2])) and np.all(p[:, 2] == -2)
    swept = unary_union([LineString(p[:, :2]).buffer(0.5 + 0.02) for p in paths])  # a turn apart: 1 mm
    assert region.difference(swept).area > 0.5  # strips by the walls without the edge pass
    swept = swept.union(LineString(edge[:, :2]).buffer(0.5 + 0.02))
    assert region.difference(swept).area < 0.01
    order = [float(np.hypot(*(p[0, :2] - (5, 3)))) for p in paths]
    assert order == sorted(order)  # from the centre outwards, in order


def test_contour_spiral_staying_down_walks_the_wall_instead_of_lifting():
    from shapely.geometry import LineString
    from gcodeproducer.core.cam.surface_paths import surface_spiral, _along_the_wall

    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.where(xy[:, 0] > 8, -1.0, -2.0))
    region = box(0, 0, 10, 6)
    lifting = surface_spiral(SurfaceBand(region, surface, 1, 1, -5, 0))[:-1]
    path, _ = surface_spiral(SurfaceBand(region, surface, 1, 1, -5, 0, stay_down=True))
    assert region.buffer(1e-6).covers(LineString(path[:, :2]))  # never outside the area
    assert LineString(path[:, :2]).length > sum(LineString(p[:, :2]).length for p in lifting)
    for piece in lifting:  # the same cuts, joined along the edge
        assert LineString(path[:, :2]).distance(LineString(piece[:, :2])) < 1e-9
    on_wall = [
        k
        for k in range(len(path) - 1)
        if region.exterior.distance(LineString(path[k : k + 2, :2])) < 1e-9
        and region.exterior.buffer(1e-6).covers(LineString(path[k : k + 2, :2]))
    ]
    assert on_wall  # stretches along the edge itself
    assert set(np.round(path[:, 2], 6)) <= {-2.0, -1.0}  # following the model there too
    # The shorter way round, and none where the points are on different edges of the area.
    way = _along_the_wall(region, (1, 0), (0, 1), 0.1)
    assert LineString(way).length == pytest.approx(2.0)
    holed = region.difference(box(4, 2, 6, 4))
    assert _along_the_wall(holed, (1, 0), (4, 3), 0.1) is None


def test_tool_library_rates_the_machine_caps_are_reported():
    from gcodeproducer.core.cam.value_overrides import tool_overrides

    machine = {"spindle_max": 12000, "max_feed": 1500}
    found = tool_overrides(
        {
            "spindle_rpm": 18000,
            "feed": 2000,
            "plunge_feed": 300,
            "max_spindle_rpm": 24000,
            "length": 20,
            "stickout": 30,
        },
        machine,
    )
    assert set(found) == {"spindle_rpm", "feed"} and "12000 rpm" in found["spindle_rpm"]
    assert tool_overrides({"spindle_rpm": 18000, "max_spindle_rpm": 16000, "stickout": 30}, {}).keys() == {
        "spindle_rpm"
    }
    assert tool_overrides({"auto_cutting_data": True, "spindle_rpm": 1e6, "stickout": 30}, machine) == {}


@pytest.mark.parametrize("direction", ["climb", "conventional", "meander"])
def test_contour_wall_parallel_grows_from_the_centre_in_the_shape_of_the_area(direction):
    from shapely import contains_xy
    from shapely.geometry import LinearRing, LineString, Point
    from shapely.ops import unary_union
    from gcodeproducer.core.cam.surface_paths import surface_contours

    # A square area with a boss in it: the contours are squares whatever the model's shape.
    boss = Point(9, 11).buffer(3.0)
    surface = SimpleNamespace(
        resolution=0.1, heights=lambda xy, radius: np.where(contains_xy(boss, xy[:, 0], xy[:, 1]), -1.0, -9.0)
    )
    region = box(0, 0, 20, 20)
    paths = surface_contours(SurfaceBand(region, surface, 1, 1, -5, 0, direction=direction))
    assert len(paths) == 11  # 0.5, 1 ... 9 mm from the centre, and the edge
    reach = [np.abs(p[:, :2] - (10, 10)).max(axis=1) for p in paths]  # a square about the centre: constant
    for r in reach:
        assert r.max() - r.min() < 1e-6
    sizes = [float(r.mean()) for r in reach]
    assert sizes == pytest.approx([0.5, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])  # from the centre out, a stepover apart
    for p in paths:
        assert np.allclose(p[0, :2], p[-1, :2])
        assert LinearRing(p[:-1, :2]).is_ccw == (direction != "conventional")  # uncut contours outside: on the right
        assert region.buffer(1e-6).covers(LineString(p[:, :2]))
        on_boss = contains_xy(boss, p[:, 0], p[:, 1])
        # On the model, never below the depth (the cutter rises vertically at the foot of the boss).
        assert np.all(p[on_boss, 2] == -1.0) and set(p[~on_boss, 2]) <= {-1.0, -5.0}
    assert LineString(paths[-1][:, :2]).length == pytest.approx(80.0)  # the last is the edge of the area
    assert paths[-1][:, 2].min() == -5.0 and paths[0][:, 2].max() == -1.0  # the floor at the edge, the boss inside
    for before, after in zip(paths, paths[1:]):  # each starts nearest the last one's end
        assert np.hypot(*(after[0, :2] - before[-1, :2])) <= 1.0 + 1e-6
    swept = unary_union([LineString(p[:, :2]).buffer(1.0) for p in paths])  # the cutter: 1 mm radius, 50 % stepover
    assert region.difference(swept).area < 1e-6
    # An L-shaped area gives L-shaped contours, and a hole in it is gone round the other way.
    ell = box(0, 0, 20, 20).difference(box(10, 10, 21, 21))
    for p in surface_contours(SurfaceBand(ell, surface, 1, 2, -5, 0, direction=direction))[:-1]:
        from shapely.geometry import Polygon

        assert len(Polygon(p[:, :2]).simplify(1e-6).exterior.coords) == 7  # six corners
    holed = box(0, 0, 20, 20).difference(box(8, 8, 12, 12))
    last = surface_contours(SurfaceBand(holed, surface, 1, 2, -5, 0, direction=direction))[-2:]
    assert sorted(LinearRing(p[:-1, :2]).is_ccw for p in last) == [False, True]


def test_contour_wall_parallel_staying_down_steps_across_to_the_next_contour():
    from shapely.geometry import LineString
    from gcodeproducer.core.cam.surface_paths import surface_contours

    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.where(xy[:, 0] > 8, -1.0, -2.0))
    region = box(0, 0, 10, 6)
    lifting = surface_contours(SurfaceBand(region, surface, 1, 1, -5, 0))
    assert [round(LineString(p[:, :2]).distance(region.exterior), 2) for p in lifting] == [2.5, 2.0, 1.0, 0.0]
    down = surface_contours(SurfaceBand(region, surface, 1, 1, -5, 0, stay_down=True))
    assert len(down) == 1  # one path, out to the edge
    path = down[0]
    for piece in lifting:
        assert LineString(path[:, :2]).distance(LineString(piece[:, :2])) < 1e-9
    assert region.buffer(1e-6).covers(LineString(path[:, :2]))
    assert LineString(path[:, :2]).length == pytest.approx(
        sum(LineString(p[:, :2]).length for p in lifting) + 2.5, abs=0.01
    )  # three steps across: 0.5 + 1 + 1
    assert set(np.round(path[:, 2], 6)) <= {-2.0, -1.0}  # following the model on the steps too
    # A ring riding on the top of the material all the way cuts nothing and is left out.
    high = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.where(np.abs(xy[:, 1] - 3) < 1.2, 0.0, -2.0))
    assert len(surface_contours(SurfaceBand(region, high, 1, 1, -5, 0, ceiling=0.0))) == 2


def test_every_number_in_the_operation_pane_shows_its_unit(app):
    """Start / End Z, the unlocked rates and every other number of an operation carry their unit in the box."""
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.controls import NumberBox
    from gcodeproducer.gui.editors.cam_editor import CAMEditor

    editor = CAMEditor()
    editor.set_tools([Profile("tool", "Cutter")])
    editor.add_tool()
    editor.add_operation()
    units = {
        "Start Z": editor.cutter.depth_controls["start"][1].unit(),
        "End Z": editor.cutter.depth_controls["end"][1].unit(),
        "rpm": editor.cutter.rate_controls["rpm"][1].unit(),
        "feed": editor.cutter.rate_controls["feed"][1].unit(),
        "lead feed": editor.cutter.rate_controls["lead_feed"][1].unit(),
        "plunge feed": editor.cutter.rate_controls["plunge_feed"][1].unit(),
        "depth of cut": editor.cutter.stepdown.unit(),
        "lead length": editor.cutter.lead_length.unit(),
        "lead-in angle": editor.cutter.lead_angle.unit(),
        "lead-out angle": editor.cutter.lead_out_angle.unit(),
        "stepover": editor.cutter.stepover.unit(),
        "roughing clearance": editor.cutter.stock.unit(),
        "overcut": editor.overcut.unit(),
        "material boundary": editor.material_limit.unit(),
    }
    assert units == {
        "Start Z": "mm",
        "End Z": "mm",
        "rpm": "rpm",
        "feed": "mm/min",
        "lead feed": "mm/min",
        "plunge feed": "mm/min",
        "depth of cut": "mm/pass",
        "lead length": "mm",
        "lead-in angle": "\u00b0",
        "lead-out angle": "\u00b0",
        "stepover": "%",
        "roughing clearance": "mm",
        "overcut": "mm",
        "material boundary": "mm",
    }
    # And none is left without one: every number box of the pane, the engagement feeds included.
    assert all(box.unit() for box in editor.findChildren(NumberBox)), [
        box.toolTip()[:40] for box in editor.findChildren(NumberBox) if not box.unit()
    ]
    editor.close()


def test_every_kind_of_work_lists_strategies_and_kinds_from_one_table_in_one_order():
    """The names and the order are the same in every workflow: contours, lines X, lines Y, spiral, adaptive;
    around, along. What a kind of work does not have it refuses, naming what it has."""
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.core.cam.cam_constants import KINDS, KINDS_OF, STRATEGIES, STRATEGIES_OF, STRATEGY_LABELS
    from gcodeproducer.core.cam.work_offers import check_offered, strategy_choices

    order = list(STRATEGY_LABELS)
    for (work, kind), offered in STRATEGIES_OF.items():
        assert kind in KINDS_OF[work] and list(offered) == sorted(offered, key=order.index)
        assert set(offered) <= set(STRATEGIES[kind])  # every one can be saved
    for kind, every in STRATEGIES.items():
        assert set(every) == {s for (_, k), offered in STRATEGIES_OF.items() if k == kind for s in offered}
    for kinds in KINDS_OF.values():
        assert list(kinds) == [kind for kind in KINDS if kind in kinds]  # one order
    assert (
        strategy_choices("cam", "pocket")[0]
        == strategy_choices("laser", "pocket")[0]
        == (
            "Wall-parallel contours",
            "wall_parallel",
        )
    )
    assert [label for label, _ in strategy_choices("laser", "contour")] == [
        "Wall-parallel contours",
        "Raster lines X",
        "Raster lines Y",
        "Spiral from the centre",
    ]
    assert "adaptive" not in STRATEGIES_OF[("laser", "pocket")]  # never for a laser
    assert strategy_choices("cam4", "contour", "b") == strategy_choices("laser4", "contour", "b")
    assert strategy_choices("laser4", "contour", "b") == [("Raster around B", "around"), ("Raster along Y", "along")]
    assert strategy_choices("cam", "profile") == []
    setup = CAMSetup()
    assert setup.work == "cam"
    setup.set_mode("cam4", "a")
    assert setup.work == "cam4" and setup.mode.label == "CAM 4D"
    setup.set_mode("laser4", "b")
    assert setup.work == "laser4" and setup.rotary == "b" and setup.laser
    setup.set_mode("laser")
    assert setup.work == "laser" and setup.rotary == ""
    setup.set_mode("cam2")
    assert setup.work == "cam" and setup.mode.key == "cam2" and not setup.laser
    with pytest.raises(ValueError, match="Laser 3D work has Pocket, Profile, Contour; switch the Drill operation off"):
        check_offered(Operation(kind="drill"), "laser")
    with pytest.raises(ValueError, match="CAM 4D work cuts a Contour by one of: Raster around A, Raster along X"):
        check_offered(Operation(kind="contour", strategy="spiral"), "cam4", "a")
    check_offered(Operation(kind="contour", strategy="spiral"), "laser")


def test_every_operation_may_plan_eight_million_moves_and_the_spiral_is_refused_beyond_its_limit(monkeypatch):
    """One limit per operation, all 8 M (a finishing spiral was refused at 2 M); the spiral reads its own."""
    from gcodeproducer.core.cam.cam_constants import MAX_MOVES
    from gcodeproducer.core.cam.surface_paths import surface_spiral

    assert MAX_MOVES == {"contour": 8_000_000, "pocket": 8_000_000, "rotary": 8_000_000, "laser": 8_000_000}
    surface = SimpleNamespace(resolution=0.1, heights=lambda xy, radius: np.full(len(xy), -2.0))
    monkeypatch.setitem(MAX_MOVES, "contour", 1000)
    with pytest.raises(ValueError, match="too many surface samples"):
        surface_spiral(SurfaceBand(box(0, 0, 10, 6), surface, 1, 1, -5, 0))
