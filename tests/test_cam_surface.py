"""Pocket limited by the model surface (depth-limited clearing) and Contour surface passes."""

import numpy as np
import pytest
from shapely.geometry import Point, Polygon, box

from gcodeproducer.core.cam import CAMSetup, Depth, Operation, Reference
from gcodeproducer.core.cam.planning import generate
from gcodeproducer.core.cam.cam_constants import KINDS, KIND_LABELS, AREA_KINDS, SURFACE_TOLERANCE
from gcodeproducer.core.cam.drop_surface import DropSurface
from gcodeproducer.core.cam.operations import contour_generator
from gcodeproducer.core.cam.model_shadow import ModelShadow, clip_band
from gcodeproducer.core.cam.reference_shape import ReferenceShape
from gcodeproducer.core.cam.surface_paths import selection_region, simplify3d, surface_raster
from gcodeproducer.core.geometry import Mesh
from gcodeproducer.stages.base import StageContext
from gcodeproducer.stages.cam.cam_emit import CAMEmit
from gcodeproducer.core.cam.surface_band import SurfaceBand
from tests.helpers import MODEL_POCKET, RADIUS, assert_program_clear, floor_z, surface_job, wedge_pocket

POCKET = box(10, 8, 30, 22)


def box_triangles(lo, hi, offset=0):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [
        (0, 2, 1),
        (0, 3, 2),
        (4, 5, 6),
        (4, 6, 7),
        (0, 1, 5),
        (0, 5, 4),
        (1, 2, 6),
        (1, 6, 5),
        (2, 3, 7),
        (2, 7, 6),
        (3, 0, 4),
        (3, 4, 7),
    ]
    return v, [tuple(i + offset for i in t) for t in f]


def assert_clear_of_model(job, tolerance=0.02):
    """Every cutter position stays inside the pocket walls and above the sloped floor under its footprint."""
    checked = 0
    for layer in job.layers:
        for path in layer.paths:
            p = np.asarray(path.points, float)
            z = p[:, 2] if p.shape[1] == 3 else np.full(len(p), layer.z)
            inside = (
                (p[:, 0] > 10 + RADIUS - tolerance)
                & (p[:, 0] < 30 - RADIUS + tolerance)
                & (p[:, 1] > 8 + RADIUS - tolerance)
                & (p[:, 1] < 22 - RADIUS + tolerance)
            )
            # Below the top face the cutter must be within the walls, and never below the
            # highest floor point under its footprint (the floor rises toward smaller x).
            assert np.all(inside | (z >= -1e-6)), "cutter left the pocket below the top surface"
            limit = floor_z(np.maximum(p[:, 0] - RADIUS, 10))
            assert np.all(z[inside] >= limit[inside] - tolerance)
            checked += len(p)
    assert checked


def test_kind_tables_have_one_pocket_and_a_contour():
    assert set(KINDS) == {"pocket", "profile", "drill", "contour"} and AREA_KINDS == ("pocket", "contour")
    assert set(KIND_LABELS) == set(KINDS)
    assert KIND_LABELS["pocket"] == "Pocket" and KIND_LABELS["contour"] == "Contour"
    # The model's surface always bounds a Contour; a Pocket only with its switch on.
    assert Operation(kind="contour").surface_limited and not Operation(kind="pocket").surface_limited
    assert Operation(kind="pocket", limit_by_model=True).surface_limited
    assert not Operation(kind="profile", limit_by_model=True).surface_limited
    # Operations of the kinds that are gone are refused, not converted.
    for old in ("pocket3d", "contour3d"):
        with pytest.raises(ValueError, match="Unsupported CAM operation kind"):
            Operation(kind=old)
    from gcodeproducer.core.cam.operations import generator_for

    assert type(generator_for(Operation(kind="pocket"))).__name__ == "PocketGenerator"
    assert type(generator_for(Operation(kind="pocket", limit_by_model=True))).__name__ == "SurfacePocketGenerator"
    assert type(generator_for(Operation(kind="contour"))).__name__ == "ContourGenerator"


def test_clip_band_and_shadow_levels():
    triangle = np.array([(0, 0, 0), (4, 0, -4), (0, 4, 0)], float)
    assert clip_band(triangle, -1, np.inf).area == pytest.approx(8 - 0.5 * 3 * 3)
    assert clip_band(triangle, -10, -5) is None
    assert clip_band(triangle, -2, -1).area == pytest.approx(0.5 * 3 * 3 - 0.5 * 2 * 2)
    shadow = ModelShadow(wedge_pocket())
    assert shadow.at(1).is_empty
    # Just below the top face: everything except the pocket opening is blocked.
    top = shadow.at(-1)
    assert top.area == pytest.approx(40 * 30 - POCKET.area, abs=0.05)
    # At Z-6 the floor above that level (x < 20) is blocked as well; lower levels only grow.
    middle = shadow.at(-6)
    assert middle.contains(Point(15, 15)) and not middle.contains(Point(25, 15))
    assert shadow.at(-6.5).area > middle.area
    assert shadow.at(-1).area == pytest.approx(top.area)  # going back up restarts correctly
    assert shadow.at(-10 - 2 * SURFACE_TOLERANCE).area == pytest.approx(40 * 30, abs=0.05)


def test_shadow_protects_undercuts():
    v1, f1 = box_triangles((-2, -2, -10), (2, 2, -2))
    v2, f2 = box_triangles((-8, -8, -2), (8, 8, 0), 8)
    shadow = ModelShadow(Mesh(np.asarray(v1 + v2, float), np.asarray(f1 + f2)))
    # Beside the stem but under the cap: unreachable for a vertical cutter.
    assert shadow.at(-5).contains(Point(6, 6))
    assert shadow.at(-5).area == pytest.approx(16 * 16, abs=0.01)


def test_drop_surface_is_conservative_and_close():
    surface = DropSurface(wedge_pocket(), (5, 5), (35, 25), 0.1, 10**7)
    xy = np.column_stack((np.linspace(12, 28, 60), np.full(60, 15.0)))
    z = surface.heights(xy, RADIUS)
    exact = floor_z(xy[:, 0] - RADIUS)
    assert np.all(z >= exact - 1e-9)
    assert np.all(z <= exact + 0.4 * 4 * surface.resolution + 1e-9)
    assert surface.heights([(10.5, 15)], RADIUS)[0] == pytest.approx(0)  # footprint overlaps the top face
    assert surface.heights([(100, 100)], RADIUS)[0] == -np.inf
    coarse = DropSurface(wedge_pocket(), (5, 5), (35, 25), 0.1, 100)
    assert coarse.resolution > 0.1 and np.all(coarse.heights(xy, RADIUS) >= exact - 1e-9)
    with pytest.raises(ValueError):
        DropSurface(wedge_pocket(), (5, 5), (5, 25), 0.1, 100)


def test_surface_simplifier_reuses_unchanged_spans(monkeypatch):
    from gcodeproducer.core.cam.surface_simplifier import SurfaceSimplifier

    x = np.linspace(0, 16, 801)
    first = np.column_stack((x, np.zeros_like(x), np.cos(x) * 0.1))
    second = first.copy()
    second[360:400, 2] *= 0.98
    simplify = SurfaceSimplifier()
    np.testing.assert_array_equal(simplify([first])[0], simplify3d(first))
    expected = simplify3d(second)
    norm = np.linalg.norm
    calls = []

    def count(*args, **kwargs):
        calls.append(1)
        return norm(*args, **kwargs)

    monkeypatch.setattr(np.linalg, "norm", count)
    reduced = simplify([second])[0]
    reused_calls = len(calls)
    np.testing.assert_array_equal(reduced, expected)
    assert simplify([second.copy()])[0] is reduced
    assert len(calls) == reused_calls
    simplify3d(second)
    assert reused_calls < len(calls) - reused_calls
    np.testing.assert_array_equal(simplify([second[10:]])[0], simplify3d(second[10:]))


def test_simplify3d_keeps_tolerance_and_ends():
    x = np.linspace(0, 10, 400)
    line = np.column_stack((x, np.zeros_like(x), np.where(x < 5, 0, -(x - 5))))
    reduced = simplify3d(line, 0.005)
    assert len(reduced) <= 4 and np.array_equal(reduced[0], line[0]) and np.array_equal(reduced[-1], line[-1])
    # Every original sample stays within the tolerance of the reduced polyline.
    z = np.interp(line[:, 0], reduced[:, 0], reduced[:, 2])
    assert np.abs(z - line[:, 2]).max() <= 0.005 + 1e-9


def test_overlapping_selection_boundaries_merge_instead_of_failing():
    logged = []
    region = selection_region(
        [np.array([(0, 0), (10, 0), (10, 10), (0, 10)]), np.array([(5, 5), (15, 5), (15, 15), (5, 15)])],
        logged.append,
        "Op",
    )
    assert region.area == pytest.approx(175) and "merged" in logged[0]
    nested = selection_region(
        [np.array([(0, 0), (10, 0), (10, 10), (0, 10)]), np.array([(4, 4), (6, 4), (6, 6), (4, 6)])]
    )
    assert nested.area == pytest.approx(96)


def test_model_pocket_with_sloped_boundary_follows_the_floor_in_terraces(libset):
    job, op = surface_job(libset)
    ctx = StageContext()
    generate(job, ctx)
    assert any("limited by the model surface" in message for message in ctx.messages)
    levels = sorted({layer.z for layer in job.layers}, reverse=True)
    # The selected Start is Z-2, but the stock ABOVE it must be cleared first.
    # Z-10 itself has no cutter-sized area.
    assert levels[0] == -1 and levels[-1] == -8
    assert_clear_of_model(job)
    # Deeper terraces begin further along the slope.
    reach = [min(float(np.asarray(p.points)[:, 0].min()) for p in layer.paths) for layer in job.layers]
    assert reach == sorted(reach) and reach[-1] > reach[0] + 5
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert job.program is not None and any(line.cmd == "G1" for line in job.program.lines)
    assert_program_clear(job.program)


def test_model_pocket_can_vary_each_depth_to_follow_the_slope(libset):
    flat, _ = surface_job(libset)
    generate(flat, StageContext())
    job, op = surface_job(libset, follow_surface=True)
    ctx = StageContext()
    generate(job, ctx)
    assert any("paths follow the surface up to the depth above" in message for message in ctx.messages)
    # The same depths, and a lower one where only riding up the slope reaches; no extra passes in between.
    assert {l.z for l in flat.layers} <= {l.z for l in job.layers} and len(job.layers) <= len(flat.layers) + 1
    assert_clear_of_model(job)
    levels = [layer.z for layer in job.layers]
    lifted_levels = 0
    for layer, above in zip(job.layers, [0.0] + levels[:-1]):
        lifted = [np.asarray(p.points) for p in layer.paths if np.asarray(p.points).shape[1] == 3]
        if not lifted:
            continue
        lifted_levels += 1
        z = np.concatenate([q[:, 2] for q in lifted])
        assert z.min() >= layer.z - 1e-6 and z.max() <= above + 1e-6 and z.max() > layer.z + 0.1
    assert lifted_levels
    # A ring riding at the depth above all the way round (here the top of the stock) cuts nothing: left out.
    assert not any(
        np.asarray(p.points).shape[1] == 3
        and np.ptp(np.asarray(p.points)[:, 2]) < 1e-9
        and np.asarray(p.points)[0, 2] > layer.z + 1e-6
        for layer in job.layers
        for p in layer.paths
    )
    # Reaching up the slope at each depth also reaches further than the flat depth did.
    reach = {layer.z: min(float(np.asarray(p.points)[:, 0].min()) for p in layer.paths) for layer in job.layers}
    flat_reach = {layer.z: min(float(np.asarray(p.points)[:, 0].min()) for p in layer.paths) for layer in flat.layers}
    # (Its rings are laid from the wall of the depth above, so its outermost cutting ring may sit up to a
    # stepover inside the flat depth's; the ring beyond it rode at the depth above and was left out.)
    step = 3 * op.stepover / 100
    assert all(reach[z] <= x + step + 1e-6 for z, x in flat_reach.items()) and any(
        reach[z] < x - 0.5 for z, x in flat_reach.items()
    )
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)
    restored = CAMSetup.from_dict(job.cam_setup.to_dict()).groups[0].operations[0]
    assert restored.follow_surface


@pytest.mark.parametrize("strategy", ["raster_x", "adaptive"])
def test_model_pocket_varies_depth_for_raster_and_adaptive_stays_planar(libset, strategy):
    job, op = surface_job(libset, follow_surface=True, strategy=strategy)
    generate(job, StageContext())
    assert_clear_of_model(job)
    lifted = any(np.asarray(p.points).shape[1] == 3 for layer in job.layers for p in layer.paths)
    assert lifted == (strategy == "raster_x")
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)


def test_surface_following_heights_are_smooth_and_never_below_the_safe_grid():
    from gcodeproducer.core.cam.surface_paths import fill_dips, follow_heights

    surface = DropSurface(wedge_pocket(), (-2, -2), (42, 32), 0.3, 10**7)
    rng = np.random.default_rng(1)
    points = rng.uniform(-1, 41, (20000, 2))
    safe, smooth = surface.heights(points, 1.5), surface.follow(points, 1.5)
    assert np.all(smooth >= safe - 1e-9) and np.all(np.isfinite(smooth)[np.isfinite(safe)])
    line = np.column_stack((np.linspace(14, 26, 2000), np.full(2000, 15.0)))  # down the sloped floor
    stairs, ramp = surface.heights(line, 1.5), follow_heights(surface, line, 1.5, 0.2)
    assert np.all(ramp >= stairs + 0.2 - 1e-9) and float((ramp - stairs - 0.2).max()) < 3 * 0.3
    flat_runs = lambda z: int((np.abs(np.diff(z)) < 1e-12).sum())
    assert flat_runs(ramp) < flat_runs(stairs) / 10  # a slope, not a staircase
    saw = np.array([0.0, 1, 0, 1, 0, 1, 0, 5, 5, 5, 0, 0, 0, 0, 0, 0, 0])
    filled = fill_dips(saw, 1)
    assert np.all(filled >= saw) and np.all(filled[:7] == 1) and np.all(filled[10:] == 0)
    assert np.all(fill_dips(saw, 1, 0.25) == np.minimum(filled, saw + 0.25))  # a corner is not filled in


def test_3d_contour_follows_the_same_smoothed_heights_as_the_model_pocket():
    """Contour samples its rasters with follow_heights, the rule a model-limited Pocket's lifted paths use."""
    surface = DropSurface(wedge_pocket(), (-2, -2), (42, 32), 0.3, 10**7)
    (path,) = surface_raster(
        SurfaceBand(box(14, 10, 26, 20), surface, 1.5, 1.5, -20, 0.0, direction="meander"), strategy="raster_x"
    )
    rows = np.flatnonzero(np.abs(np.diff(path[:, 1])) > 1e-9)
    lines = [line for line in np.split(path, rows + 1) if len(line) > 1]
    assert len(lines) > 3
    for line in lines:
        assert np.all(line[:, 2] >= surface.follow(line[:, :2], 1.5) - 1e-9)  # the interpolated heights
        assert np.all(line[:, 2] >= surface.heights(line[:, :2], 1.5) - 1e-9)
        turns = np.diff(np.sign(np.round(np.diff(line[:, 2]), 6)))
        assert int((turns != 0).sum()) <= 2  # no sawing up and down


def test_one_pocket_cuts_straight_down_or_stops_at_the_model(libset):
    rim = ReferenceShape("rectangle", "edge", (10, 8), (30, 22), z=0)
    ref = [Reference("drawing", [rim.id])]
    flat, op = surface_job(libset, kind="pocket", refs=ref, end=Depth("absolute", -6))
    assert not op.limit_by_model
    flat.cam_setup.reference_shapes = [rim]
    generate(flat, StageContext())
    deepest = min(flat.layers, key=lambda layer: layer.z)
    # Unchecked: the selected shape, the same at every depth, whatever the model is (here: into the sloped floor).
    assert min(float(np.asarray(p.points)[:, 0].min()) for p in deepest.paths) < 12
    data = flat.cam_setup.to_dict()
    assert data["groups"][0]["operations"][0]["limit_by_model"] is False
    data["groups"][0]["operations"][0]["limit_by_model"] = True
    job, op = surface_job(libset, refs=ref, end=Depth("absolute", -6))
    job.cam_setup = CAMSetup.from_dict(data)
    limited = job.cam_setup.groups[0].operations[0]
    assert limited.kind == "pocket" and limited.limit_by_model
    generate(job, StageContext())
    assert_clear_of_model(job)  # checked: the same pocket stops at the model
    assert min(layer.z for layer in job.layers) == -6
    restored = CAMSetup.from_dict(job.cam_setup.to_dict()).groups[0].operations[0]
    assert restored.kind == "pocket" and restored.limit_by_model


def test_model_pocket_clears_the_interior_not_just_one_wall_contour(libset):
    job, op = surface_job(libset, kind=MODEL_POCKET)
    generate(job, StageContext())
    assert_clear_of_model(job)
    levels = sorted({layer.z for layer in job.layers}, reverse=True)
    assert levels[0] == -1 and levels[-1] <= -8
    interior = []
    for layer in job.layers:
        blocked = ModelShadow(job.mesh).at(layer.z)
        for path in layer.paths:
            p = np.asarray(path.points)
            distances = np.array([blocked.distance(Point(q)) for q in p[:: max(1, len(p) // 25)]])
            assert np.all(distances >= RADIUS - 0.02)
            interior.extend(distances)
    assert max(interior) > 2 * RADIUS  # multiple clearing tracks, not just a wall trace
    assert any(path.closed for layer in job.layers for path in layer.paths)
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    first = job.layers[0]
    sweeps = unary_union(
        [LineString(np.vstack((p.points, p.points[0])) if p.closed else p.points).buffer(RADIUS) for p in first.paths]
    )
    assert POCKET.buffer(-RADIUS - 0.05).difference(sweeps).area < 0.01
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert job.program is not None
    assert_program_clear(job.program)


def test_contour_clears_in_depth_limited_passes_then_follows_the_surface(libset):
    job, op = surface_job(libset, kind="contour")
    generate(job, StageContext())
    assert len(job.layers) == 10
    assert np.all(-np.diff([0] + [layer.z for layer in job.layers]) <= 1 + 1e-9)
    assert_clear_of_model(job)
    paths = [np.asarray(p.points) for p in job.layers[-1].paths]
    assert all(p.shape[1] == 3 for p in paths)
    points = np.vstack(paths)
    # A planar slope simplifies to a few vertices: check along the segments.
    dense = np.vstack([a + (b - a) * np.linspace(0, 1, 30)[:, None] for p in paths for a, b in zip(p, p[1:])])
    inside = (
        (dense[:, 0] > 10 + RADIUS + 0.3)
        & (dense[:, 0] < 30 - RADIUS - 0.3)
        & (dense[:, 1] > 8 + RADIUS + 0.3)
        & (dense[:, 1] < 22 - RADIUS - 0.3)
    )
    exact = floor_z(dense[inside, 0] - RADIUS)
    assert inside.sum() > 100
    assert np.all(dense[inside, 2] >= exact - 0.01)  # never below the true floor
    assert np.all(dense[inside, 2] <= exact + 0.15)  # and close to it
    # The last pass follows the whole reachable floor, including its high end, and rides over the rim at
    # the top of the material where the cutter overlaps the walls, instead of stopping and lifting there.
    assert points[:, 2].min() >= -10 - 1e-9 and points[:, 2].max() <= 1e-9
    starts = [float(p[0, 1]) for p in paths]
    assert len(paths) > 3 and np.all(np.diff(starts) > 0)  # one line per path, in order (climb: no Meander)
    assert points[:, 1].min() > 8 + RADIUS - 0.3 and points[:, 1].max() < 22 - RADIUS + 0.3
    # Passes are stepover apart across the short side of the area.
    ys = np.unique(np.round(points[:, 1], 3))
    assert np.diff(ys).max() <= 3 * op.stepover / 100 + 1e-6
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    cuts = [line for line in job.program.lines if line.cmd == "G1" and "Z" in line.raw and "X" in line.raw]
    assert len(cuts) > 10
    assert_program_clear(job.program)


def test_merged_feed_moves_keep_measurement_material_and_checks(libset):
    def emitted(merge, step=0.0):
        job, _ = surface_job(libset, kind="contour")
        job.preferences.update(cam_merge_moves=merge, cam_engagement_step=step)
        generate(job, StageContext())
        CAMEmit().run(job, CAMEmit.defaults(), StageContext())
        return job

    from gcodeproducer.core.gcode.simulation import simulate

    plain, merged = emitted(False), emitted(True)
    feeds = [sum(line.cmd == "G1" for line in job.program.lines) for job in (plain, merged)]
    assert feeds[1] < feeds[0]
    assert plain.warnings == merged.warnings
    for a, b in zip(plain.material_results, merged.material_results, strict=True):
        np.testing.assert_allclose(a.heights, b.heights, atol=1e-3)
    sim_plain, sim_merged = simulate(plain.program), simulate(merged.program)
    assert sim_plain.dist.sum() == pytest.approx(sim_merged.dist.sum(), rel=1e-6)
    # Peak engagement is preserved on merged lines.
    assert max(l.engagement for l in merged.program.lines if l.note) == pytest.approx(
        max(l.engagement for l in plain.program.lines if l.note)
    )
    assert_program_clear(merged.program)
    # A longer engagement step samples (and so writes) fewer unmerged moves.
    coarse = emitted(False, 4.0)
    assert sum(line.cmd == "G1" for line in coarse.program.lines) < feeds[0]


def test_second_tool_skips_3d_moves_through_material_already_removed(libset):
    """a model-limited Pocket paths that follow the surface may be cut short over cleared ground (Contour may not)."""
    import copy
    from gcodeproducer.core.cam import ToolGroup
    from gcodeproducer.core.gcode.simulation import simulate

    def emitted(skip, kind=MODEL_POCKET):
        job, op = surface_job(libset, kind=kind, strategy="raster_x", follow_surface=True)
        finish = copy.deepcopy(op)
        finish.name = "Finish"
        job.cam_setup.groups.append(ToolGroup(job.tools[0].id, [finish]))
        job.preferences["skip_air_cuts"] = skip
        logs = []
        generate(job, StageContext())
        CAMEmit().run(job, CAMEmit.defaults(), StageContext(logs.append))
        second = {l.index for l in job.layers if l.plan.name == "Finish"}
        feeds = [i for i, l in enumerate(job.program.lines) if l.cmd == "G1" and l.layer in second]
        return job, feeds, logs

    kept, kept_feeds, _ = emitted(False)
    skipped, skipped_feeds, logs = emitted(True)
    # The identical second pass only rubs air: almost every feed move disappears.
    assert len(skipped_feeds) < 0.1 * len(kept_feeds)
    assert any("Remove air cutting: skipped" in line for line in logs)
    # The same material ends up removed and the output stays clear of the part.
    np.testing.assert_allclose(kept.material_results[-1].heights, skipped.material_results[-1].heights, atol=1e-3)
    assert skipped.warnings == kept.warnings
    assert_program_clear(skipped.program)
    # Whatever the second pass still cuts actually meets material.
    sim = simulate(skipped.program)
    cuts = [i for i in skipped_feeds if skipped.program.lines[i].feature not in ("air", "lead_out", "approach")]
    assert all(sim.moved[i] for i in cuts)
    # Contour follows every line from end to end, cleared ground or not.
    _, contour_kept, _ = emitted(False, "contour")
    _, contour_skipped, _ = emitted(True, "contour")
    assert len(contour_skipped) == len(contour_kept)


def test_xyz_pieces_are_visited_nearest_first_without_reversing():
    from gcodeproducer.core.cam.planner.motion_planner import _nearest_order

    # Meander lines cut only at both ends: raster order would cross the middle every time.
    runs = []
    for i in range(6):
        pieces = ((0.0, 2.0), (98.0, 100.0)) if i % 2 == 0 else ((100.0, 98.0), (2.0, 0.0))
        runs += [np.array([[float(i), a, -1.0], [float(i), b, -1.0]]) for a, b in pieces]
    order = _nearest_order(runs, (0.0, 0.0))
    assert sorted(order) == list(range(len(runs)))
    crossings = sum(abs(runs[a][-1, 1] - runs[b][0, 1]) > 50 for a, b in zip(order, order[1:]))
    raster = sum(abs(runs[a][-1, 1] - runs[a + 1][0, 1]) > 50 for a in range(len(runs) - 1))
    assert crossings == 1 and raster > 5


def test_partially_cleared_xyz_path_is_split_at_long_air_gaps():
    from types import SimpleNamespace
    from gcodeproducer.core.cam.height_stock import HeightStock
    from gcodeproducer.core.cam.planner.motion_planner import MotionPlanner
    from gcodeproducer.core.cam.stock import Stock

    state = HeightStock(Stock(width=60, depth=10, height=10), 0.1)
    state.heights[:, 100:450] = -10  # X10..X45 already cleared
    planner = SimpleNamespace(radius=1.0, sample_spacing=0.0, air_skipped=0.0)
    path = np.array([[2.0, 5.0, -1.0], [58.0, 5.0, -1.0]])
    runs = MotionPlanner._material_runs(planner, state, path)
    assert len(runs) == 2
    # The cutter's edge (radius 1) still reaches material until its centre is 1 mm inside the gap.
    assert runs[0][0][0] == 2 and runs[0][-1][0] == pytest.approx(11, abs=0.6)
    assert runs[1][0][0] == pytest.approx(44, abs=0.6) and runs[1][-1][0] == 58
    assert planner.air_skipped == pytest.approx(33, abs=1.2)
    # Short gaps (under two diameters) are fed through instead of retracting.
    state.heights[:, 100:450] = 0
    state.heights[:, 300:320] = -10
    assert MotionPlanner._material_runs(planner, state, path) == [path]


def test_planner_resolution_preferences_reach_contour_geometry(libset):
    lines = []
    for tolerance, resolution in ((0.005, 0.0), (0.2, 0.0), (0.005, 0.5)):
        job, _ = surface_job(libset, kind="contour")
        job.preferences.update(cam_surface_tolerance=tolerance, cam_surface_resolution=resolution)
        generate(job, StageContext())
        lines.append(sum(len(p.points) for layer in job.layers for p in layer.paths))
        assert_clear_of_model(job, tolerance=max(0.02, tolerance + 0.01))
    assert lines[1] < lines[0] and lines[2] != lines[0]


def test_contour_raises_floor_over_retained_areas_and_leaves_stock():
    surface = DropSurface(wedge_pocket(), (5, 5), (35, 25), 0.1, 10**7)
    region = box(12, 10, 28, 20)
    plain = np.vstack(surface_raster(SurfaceBand(region, surface, RADIUS, 1.2, -10, 0.0)))
    stocked = np.vstack(surface_raster(SurfaceBand(region, surface, RADIUS, 1.2, -10, 0.5)))
    assert stocked[:, 2].min() == pytest.approx(plain[:, 2].min() + 0.5, abs=0.05)
    tab = box(18, 10, 22, 20)
    checked = 0
    for path in surface_raster(SurfaceBand(region, surface, RADIUS, 1.2, -10, 0.0, None, [(tab, -3.0)])):
        # Simplified flat runs keep only their ends: check along the segments.
        dense = np.vstack([a + (b - a) * np.linspace(0, 1, 40)[:, None] for a, b in zip(path, path[1:])])
        over = (dense[:, 0] > 18.2) & (dense[:, 0] < 21.8)
        assert np.all(dense[over, 2] >= -3 - 0.01)
        checked += int(over.sum())
    assert checked
    assert surface_raster(SurfaceBand(Polygon(), surface, RADIUS, 1.2, -10, 0.0)) == []
    # The lines cross the whole area even where the cutter rides at or above the ceiling (on material
    # an earlier depth already traced): a Contour band does not stop and lift there.
    whole = np.vstack(surface_raster(SurfaceBand(region, surface, RADIUS, 1.2, -10, 0.0, ceiling=-5)))
    assert whole[:, 0].min() < 12.01 and whole[:, 0].max() > 27.99 and whole[:, 2].max() > -5


def test_rough_then_finish_sequence_shares_one_setup(libset):
    job, op = surface_job(libset)
    refs = list(op.geometry)
    group = job.cam_setup.groups[0]
    for kind in ("contour",):
        group.operations.append(
            Operation(
                name=KIND_LABELS[kind],
                kind=kind,
                geometry=list(refs),
                stepdown=1,
                start=Depth("selection", extreme="max"),
                end=Depth("selection", extreme="min"),
            )
        )
    generate(job, StageContext())
    assert len({layer.plan.key for layer in job.layers}) == 2
    assert_clear_of_model(job)
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert job.program is not None
    assert_program_clear(job.program)


@pytest.mark.parametrize("kind,side", [("profile", "outside"), ("profile", "middle"), ("pocket", "outside")])
def test_planar_operations_still_reject_sloped_edges_clearly(libset, kind, side):
    job, op = surface_job(libset, kind=kind, side=side)
    with pytest.raises(ValueError, match="constant-Z edges. Contour, and Pocket with 'Limit by the model surface'"):
        generate(job, StageContext())


@pytest.mark.parametrize("kind", [MODEL_POCKET, "contour"])
def test_3d_depth_of_cut_clears_stock_above_start_and_obeys_tool_cap(libset, kind):
    job, op = surface_job(libset, kind=kind, stepdown=0.8)
    job.tools[0].values["max_doc"] = 0.5
    job.cam_setup.stock.top = 2
    op.end = Depth("absolute", -6)
    generate(job, StageContext())
    levels = [2.0] + [layer.z for layer in job.layers]
    assert levels[1] == pytest.approx(1.5)
    assert min(levels) == pytest.approx(-6)
    assert np.all(-np.diff(levels) <= 0.5 + 1e-9)
    for i, layer in enumerate(job.layers):
        for path in layer.paths:
            points = np.asarray(path.points)
            if points.shape[1] == 3:
                assert points[:, 2].min() >= 2 - (i + 1) * 0.5 - 1e-9
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert not any("uncleared entry depth" in warning for warning in job.warnings)


def test_model_pocket_removes_air_already_cleared_by_an_earlier_operation(libset):
    import copy

    job, op = surface_job(libset)
    duplicate = copy.deepcopy(op)
    duplicate.name = "Already cleared"
    job.cam_setup.groups[0].operations.append(duplicate)
    ctx = StageContext()
    generate(job, ctx)
    assert {layer.plan.key for layer in job.layers} == {(0, 0)}
    assert any("already cleared by earlier operations" in message for message in ctx.messages)


def test_surface_operation_reports_when_nothing_is_reachable(libset):
    job, op = surface_job(libset, kind=MODEL_POCKET, start=Depth("absolute", 5), end=Depth("absolute", 4))
    job.machine.values["safe_z"] = 30
    with pytest.raises(ValueError, match="End Z is below the surface"):
        generate(job, StageContext())


def test_adaptive_following_the_surface_adds_flat_step_up_levels_on_the_slope(libset, tmp_path):
    """Between two depths, flat passes step in to the model over the stair the lower depth left.

    They stay planar (the engagement is measured in the plane), never cut
    deeper than the distance to the depth above, take only light cuts, and
    the emitted program touches no stock on an air or rapid move.
    """
    import re
    from gcodeproducer.core.gcode.simulation import simulate
    from tools.audit_linear_air import audit

    plain, _ = surface_job(libset, follow_surface=False, strategy="adaptive")
    generate(plain, StageContext())
    depths = sorted({round(float(layer.z), 3) for layer in plain.layers})
    job, op = surface_job(libset, follow_surface=True, strategy="adaptive")
    generate(job, StageContext())
    assert_clear_of_model(job)
    assert job.layers and all(np.asarray(p.points).shape[1] == 2 for layer in job.layers for p in layer.paths)
    steps = [layer for layer in job.layers if round(float(layer.z), 3) not in depths]
    assert steps  # levels between the depths
    assert sorted({round(float(layer.z), 3) for layer in job.layers if layer not in steps}) == depths
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)
    sim = simulate(job.program)
    indices = {layer.index for layer in steps}
    cut = sum(
        sim.dist_xy[i]
        for i, line in enumerate(job.program.lines)
        if line.cmd == "G1" and line.layer in indices and line.feature in ("hsm", "cut", "slot", "high_engagement")
    )
    heavy = sum(
        sim.dist_xy[i]
        for i, line in enumerate(job.program.lines)
        if line.cmd == "G1" and line.layer in indices and line.feature in ("slot", "high_engagement")
    )
    assert cut > 10.0 and heavy < 0.05 * cut  # they cut, and lightly
    nc = tmp_path / "step.nc"
    nc.write_text(job.program.to_text(), encoding="utf8")
    lo, hi = job.cam_setup.stock.bounds
    tool = job.tools[0].resolved()
    hits, worst, deepest = audit(nc, (lo[0], lo[1], hi[0], hi[1]), float(hi[2]), float(tool["diameter"]), 0.05)
    assert not hits, (hits, worst)  # no air-feed or rapid move meets stock
    for layer in job.layers:
        assert deepest.get(layer.index, 0.0) <= layer.height + 0.02  # never deeper than up to the depth above
    hands = re.findall(r"engagement; (climb|conventional)", job.program.to_text())
    assert hands.count("climb") > 5 * hands.count("conventional")


def test_slope_passes_finish_one_patch_before_moving_to_the_next():
    from shapely.geometry import box
    from gcodeproducer.core.cam.operations.surface_pocket_generator import SurfacePocketGenerator

    step = 0.4
    pieces = []
    for k in (1, 2, 3, 4):  # each step's pass crosses both patches, as round a model
        for x0 in (0.0, 30.0):
            y = k * step
            pieces.append((k, np.array([[x0, y], [x0 + 5.0, y]]), False))
    band = box(-1, 0, 6, 2).union(box(29, 0, 36, 2))
    paths = SurfacePocketGenerator.chain_band(pieces, band, step, 3.0)
    assert len(paths) == 2  # one path per patch: one lead-in, one lead-out each
    for path in paths:
        xs = np.asarray(path.points)[:, 0]
        assert xs.max() - xs.min() < 10  # never crosses to the other patch
        q = np.asarray(path.points)
        forward = [(a[1] + b[1]) / 2 for a, b in zip(q, q[1:]) if b[0] - a[0] > 4.0]  # the passes themselves
        assert forward == sorted(forward) and len(forward) == 4  # climbs it step by step


def test_3d_pocket_contours_that_follow_the_surface_keep_the_requested_hand(libset):
    """Wall-parallel rings riding up the slope are cut climb when Climb is asked, not alternately.

    Paths that change height are kept out of the planar material history, so
    each ring used to be measured as a full slot in untouched stock and kept
    the winding it was planned with: half of them conventional.
    """
    import re

    for direction, wanted, other in (("climb", "climb", "conventional"), ("conventional", "conventional", "climb")):
        job, op = surface_job(libset, strategy="wall_parallel", follow_surface=True, cut_direction=direction)
        generate(job, StageContext())
        assert any(np.asarray(p.points).shape[1] == 3 for layer in job.layers for p in layer.paths)
        CAMEmit().run(job, CAMEmit.defaults(), StageContext())
        hands = re.findall(r"engagement; (climb|conventional)", job.program.to_text())
        assert hands.count(wanted) > 3 * max(1, hands.count(other))
        assert_program_clear(job.program)


def test_a_full_width_first_cut_goes_the_way_the_following_passes_do(libset):
    """A slot has stock on both flanks; it is cut with the stock it advances into on the climb side.

    Along the edge of the blank (nothing beyond it) the stock still to be cut is
    inside, and so is every following ring: all are cut the same way round.
    """
    from shapely.geometry import LinearRing
    from gcodeproducer.core.cam.engagement import plan_engagement
    from gcodeproducer.core.cam.engagement_pass import side_of as _side_of
    from gcodeproducer.core.cam.operations.pocket_generator import pocket_paths
    from gcodeproducer.core.cam import Operation

    job, _ = surface_job(libset)
    lo, hi = job.cam_setup.stock.bounds
    blank = box(lo[0], lo[1], hi[0], hi[1])
    for direction, clockwise in (("climb", True), ("conventional", False)):
        op = Operation(
            kind="pocket", limit_by_model=True, strategy="wall_parallel", cut_direction=direction, stepover=40
        )
        paths = pocket_paths(op, [], blank, 3.0, direction)
        plan_engagement(paths, job, op, job.tools[0], None, blank)
        rings = [p for p in paths if p.closed and len(p.points) > 2]
        assert len(rings) > 3 and all(c.hand == "neutral" for c in rings[0].moves.conditions)  # the first is a slot
        assert all(LinearRing(np.asarray(p.points)).is_ccw != clockwise for p in rings)  # all the same way
    square = np.array([[0.0, 0.0], [10, 0], [10, 10], [0, 10]])
    assert (
        _side_of(square, True, square * 0.5 + 2.5) > 0 > _side_of(square, True, square * 2 - 5.0)
    )  # ccw: inside is left


def test_3d_contour_keeps_the_cutters_edge_inside_the_selection_and_follows_the_material_boundary(libset):
    """The selection bounds what is cut: the centre stays a radius inside it, as for Pocket.

    Where the selection reaches the blank's edge, the cutter's edge goes to
    that edge plus Material boundary (0 touches, negative leaves material,
    positive passes beyond). Elsewhere the boundary is the selection itself.
    """
    from types import SimpleNamespace
    from gcodeproducer.core.cam.operations.contour_generator import ContourGenerator

    job, op = surface_job(libset, kind="contour")
    generate(job, StageContext())
    xy = np.vstack([np.asarray(p.points)[:, :2] for layer in job.layers for p in layer.paths])
    assert xy[:, 0].min() >= 10 + RADIUS - 1e-6 and xy[:, 0].max() <= 30 - RADIUS + 1e-6  # the rim is x 10..30, y 8..22
    assert xy[:, 1].min() >= 8 + RADIUS - 1e-6 and xy[:, 1].max() <= 22 - RADIUS + 1e-6
    assert xy[:, 0].min() < 10 + RADIUS + 0.01 and xy[:, 1].max() > 22 - RADIUS - 1.3  # and right up to it

    lo, hi = job.cam_setup.stock.bounds
    blank = box(lo[0], lo[1], hi[0], hi[1])
    planning = SimpleNamespace(setup=job.cam_setup)

    def centre(region, limit):
        run = SimpleNamespace(op=SimpleNamespace(name="c", material_limit=limit), radius=2.0)
        return ContourGenerator.centre_region(run, region, planning)

    for limit in (0.0, -1.0, 1.5):
        assert centre(blank, limit).bounds == pytest.approx(blank.buffer(limit - 2.0, join_style=2).bounds)
    inner = box(lo[0] + 5, lo[1] + 5, lo[0] + 15, lo[1] + 15)  # nowhere near the blank's edge
    for limit in (0.0, -1.0, 1.5):
        assert centre(inner, limit).bounds == pytest.approx(inner.buffer(-2.0, join_style=2).bounds)
    half = box(lo[0], lo[1] + 5, lo[0] + 15, lo[1] + 15)  # reaches the blank's edge on one side only
    assert centre(half, 1.5).bounds == pytest.approx((lo[0] - 1.5 + 2, lo[1] + 7, lo[0] + 13, lo[1] + 13))
    with pytest.raises(ValueError, match="too small"):
        centre(box(lo[0] + 5, lo[1] + 5, lo[0] + 8, lo[1] + 8), 0.0)


@pytest.mark.parametrize("stay_down", [False, True])
def test_3d_contour_wall_parallel_generates_depth_limited_passes_clear_of_the_model(libset, stay_down):
    job, op = surface_job(libset, kind="contour", strategy="wall_parallel", stay_down_lines=stay_down)
    generate(job, StageContext())
    assert_clear_of_model(job)
    assert len(job.layers) == 10 and np.all(-np.diff([0] + [layer.z for layer in job.layers]) <= 1 + 1e-9)
    for layer in job.layers:
        points = np.vstack([np.asarray(p.points) for p in layer.paths])
        assert (
            points[:, 0].min() >= 10 + RADIUS - 1e-6 and points[:, 0].max() <= 30 - RADIUS + 1e-6
        )  # cutter edge in the rim
        assert points[:, 1].min() >= 8 + RADIUS - 1e-6 and points[:, 1].max() <= 22 - RADIUS + 1e-6
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)
    assert CAMSetup.from_dict(job.cam_setup.to_dict()).groups[0].operations[0].strategy == "wall_parallel"


def test_3d_contour_offers_wall_parallel_contours_first_and_keeps_saved_strategies():
    from gcodeproducer.core.cam.work_offers import strategy_choices

    choices = strategy_choices("cam", "contour")
    assert choices[0] == ("Wall-parallel contours", "wall_parallel")
    assert [value for _, value in choices] == ["wall_parallel", "raster_x", "raster_y", "spiral"]
    assert Operation(kind="contour", strategy="wall_parallel").strategy == "wall_parallel"


@pytest.mark.parametrize("stay_down", [False, True])
def test_3d_contour_spiral_generates_depth_limited_passes_clear_of_the_model(libset, stay_down):
    job, op = surface_job(libset, kind="contour", strategy="spiral", stay_down_lines=stay_down)
    generate(job, StageContext())
    assert_clear_of_model(job)
    assert len(job.layers) == 10 and np.all(-np.diff([0] + [layer.z for layer in job.layers]) <= 1 + 1e-9)
    counts = [len(layer.paths) for layer in job.layers]
    for layer in job.layers:
        points = np.vstack([np.asarray(p.points) for p in layer.paths])
        assert (
            points[:, 0].min() >= 10 + RADIUS - 1e-6 and points[:, 0].max() <= 30 - RADIUS + 1e-6
        )  # cutter edge in the rim
        assert points[:, 1].min() >= 8 + RADIUS - 1e-6 and points[:, 1].max() <= 22 - RADIUS + 1e-6
    assert (max(counts) <= 2) == stay_down  # staying down: the spiral in one path, then the edge pass
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)
    assert (
        Operation.__dataclass_fields__["strategy"]
        and CAMSetup.from_dict(job.cam_setup.to_dict()).groups[0].operations[0].strategy == "spiral"
    )


def test_step_in_passes_that_take_no_stock_are_not_made():
    from gcodeproducer.core.cam.operations.surface_pocket_generator import SurfacePocketGenerator
    from gcodeproducer.core.jobs.path import Path

    material = box(0, 0, 20, 3)  # a strip of stock 3 mm wide
    lap = Path(
        "cut", np.array([(0.0, 10.0), (20.0, 10.0), (20.0, 12.0), (0.0, 12.0)]), closed=True, width=4.0
    )  # through air
    dot = Path("cut", np.array([(-1.9, -1.9), (-1.5, -1.5)]), width=4.0)  # grazes a corner: a trace
    cut = Path("cut", np.array([(0.0, 4.0), (20.0, 4.0)]), width=4.0)  # takes 1 mm off the strip
    again = Path("cut", np.array([(0.0, 4.0), (20.0, 4.0)]), width=4.0)  # the same again: nothing left for it
    deeper = Path("cut", np.array([(0.0, 3.0), (20.0, 3.0)]), width=4.0)
    kept = SurfacePocketGenerator.worth_cutting([lap, dot, cut, again, deeper], material, 2.0)
    assert kept == [cut, deeper]
    assert (
        SurfacePocketGenerator.worth_cutting([], material, 2.0) == []
        and SurfacePocketGenerator.worth_cutting(None, material, 2.0) == []
    )


def test_model_shadow_levels_in_any_order_and_merged_bands_give_one_answer(monkeypatch):
    """Asking for a depth, then the depth above again, builds nothing twice and changes nothing."""
    import gcodeproducer.core.cam.model_shadow as module
    from tools import check_example_part

    from gcodeproducer.core.jobs.session import load_mesh

    mesh = load_mesh(str(check_example_part.MODEL))  # 2,400 triangles of curved surface
    levels = [-2.0, -4.0, -6.0, -8.0]
    in_order = ModelShadow(mesh)
    expected = [in_order.at(z) for z in levels]
    assert all(a.area < b.area for a, b in zip(expected, expected[1:]))  # deeper: more of the model above
    # As following the surface asks: each depth, then the depth above it again; and from the bottom up.
    built = []
    real = ModelShadow.band
    monkeypatch.setattr(ModelShadow, "band", lambda self, low, high: built.append((low, high)) or real(self, low, high))
    mixed = ModelShadow(mesh)
    for k, z in enumerate(levels):
        assert mixed.at(z).equals(expected[k])
        if k:
            assert mixed.at(levels[k - 1]) is mixed.at(levels[k - 1])  # kept, not rebuilt
    assert len(built) == len(levels)
    upwards = ModelShadow(mesh)
    for k in reversed(range(len(levels))):
        assert upwards.at(levels[k]).symmetric_difference(expected[k]).area < 1e-6
    # Merging a band's triangles along shared edges is their union.
    monkeypatch.setattr(module, "SHADOW_COVERAGE_LEAST", 10**9)
    plain = ModelShadow(mesh)
    monkeypatch.setattr(module, "SHADOW_COVERAGE_LEAST", 10)
    merged = ModelShadow(mesh)
    for z in levels:
        assert merged.at(z).symmetric_difference(plain.at(z)).area < 1e-9
    # A surface folded over itself (two layers above the same ground) is not merged that way: still right.
    v = np.array(
        [[0, 0, 5], [10, 0, 5], [10, 10, 5], [0, 10, 5], [5, 0, 8], [15, 0, 8], [15, 10, 8], [5, 10, 8]], float
    )
    folded = Mesh(
        np.vstack([v + [k * 1e-3, 0, 0] for k in range(1)]), np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    )
    monkeypatch.setattr(module, "SHADOW_COVERAGE_LEAST", 1)
    assert ModelShadow(folded).at(0.0).area == pytest.approx(150, abs=0.01)  # (sealed: a hair over)
    # Triangles crossing each other without sharing edges cannot be merged along edges at all: still right.
    v = np.array([[0, 0, 5], [10, 0, 5], [5, 10, 5], [0, 6, 8], [10, 6, 8], [5, -4, 8]], float)
    crossing = Mesh(v, np.array([[0, 1, 2], [3, 5, 4]]))
    star = ModelShadow(crossing).at(0.0)
    both = Polygon(v[:3, :2]).union(Polygon(v[[3, 5, 4], :2])).area
    assert star.is_valid and 50 < both < 100 and star.area == pytest.approx(both, abs=0.01)


def test_drop_surface_is_the_same_for_small_and_large_triangles():
    """Rasterised in batches by footprint: one large triangle and the same area as many small ones agree."""
    whole = Mesh(np.array([[0, 0, 0], [8, 0, 4], [0, 8, 2]], float), np.array([[0, 1, 2]]))
    n = 16
    points, faces = [], []
    index = {}
    for i in range(n + 1):
        for j in range(n + 1 - i):
            index[i, j] = len(points)
            x, y = 8 * i / n, 8 * j / n
            points.append((x, y, x / 2 + y / 4))
    for i in range(n):
        for j in range(n - i):
            faces.append((index[i, j], index[i + 1, j], index[i, j + 1]))
            if j < n - i - 1:
                faces.append((index[i + 1, j], index[i + 1, j + 1], index[i, j + 1]))
    pieces = Mesh(np.asarray(points, float), np.asarray(faces))
    a = DropSurface(whole, (-1, -1), (9, 9), 0.25, 10**6)
    b = DropSurface(pieces, (-1, -1), (9, 9), 0.25, 10**6)
    inside = np.isfinite(a.top) & np.isfinite(b.top)
    assert inside.sum() > 400 and np.isfinite(a.top).sum() >= np.isfinite(b.top).sum() > 0.9 * np.isfinite(a.top).sum()
    # One plane: the small triangles bound it at least as tightly (each is capped by its own top), never looser.
    assert np.all(b.top[inside] <= a.top[inside] + 1e-9) and np.abs(a.top[inside] - b.top[inside]).max() < 0.2
    # Never below the true surface, never above the triangle's top.
    xs = -1 + (np.arange(a.shape[0]) + 0.5) * 0.25
    gx, gy = np.meshgrid(xs, xs, indexing="ij")
    true = gx / 2 + gy / 4
    core = (gx > 0.3) & (gy > 0.3) & (gx + gy < 7.4)
    assert np.all(a.top[core] >= true[core] - 1e-9) and a.top[np.isfinite(a.top)].max() <= 4 + 1e-9
    assert np.all(b.top[core] >= true[core] - 1e-9)


def test_a_contour_after_roughing_takes_what_was_left_not_every_depth_again(libset, monkeypatch):
    """The wedge roughed down its slope leaving 0.5 mm, then a Contour with a 1 mm depth of cut: from the top it
    would be ten depth bands over the whole floor, most of each through air. It takes a depth of cut off what
    the roughing left instead: the first pass is on the model all over the floor, and the passes after it only
    go where more than a depth of cut was left, the skin on the walls."""
    # (The pocket is 20 mm long: lift over 6 mm of nothing to cut, not the 30 mm worth lifting for on a big part.)
    monkeypatch.setattr(contour_generator, "FOLLOW_GAP_DIAMETERS", 2)
    job, op = surface_job(libset, follow_surface=True, stock=0.5, strategy="raster_x")
    finish = Operation(
        name="Finish",
        kind="contour",
        strategy="raster_x",
        geometry=list(op.geometry),
        stepdown=1,
        start=Depth("selection", extreme="max"),
        end=Depth("selection", extreme="min"),
    )
    job.cam_setup.groups[0].operations.append(finish)
    logs = []
    generate(job, StageContext(logs.append))
    finishing = [layer for layer in job.layers if layer.plan.name == "Finish"]
    assert 2 <= len(finishing) <= 10

    def length(layer):
        return sum(float(np.linalg.norm(np.diff(np.asarray(p.points), axis=0), axis=1).sum()) for p in layer.paths)

    later = [length(layer) for layer in finishing[1:]]
    assert max(later) < 0.6 * length(finishing[0]) and sum(later) < 0.4 * len(later) * length(finishing[0])
    for layer in finishing[1:]:  # nothing over the middle of the floor again
        points = np.vstack([np.asarray(path.points) for path in layer.paths])
        # (A piece goes on a cutter diameter, 3 mm, past its cuts beside the end walls.)
        assert not np.any((points[:, 0] > 17) & (points[:, 0] < 23) & (points[:, 1] > 12) & (points[:, 1] < 18))
    assert any("on what the operations before it left" in line for line in logs)
    # The first pass is on the model all over the floor.
    points = np.vstack([np.asarray(path.points) for path in finishing[0].paths])
    inner = (points[:, 0] > 13) & (points[:, 0] < 27)
    np.testing.assert_allclose(points[inner, 2], floor_z(points[inner, 0] - RADIUS), atol=0.05)
    assert_clear_of_model(job)
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    assert_program_clear(job.program)
    assert not [w for w in job.warnings if "rapid" in w.lower()]
