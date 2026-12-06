"""Shared CAM motion planner: feed policy, phases, entries/exits and links for every operation."""

import copy
import numpy as np
import pytest
from gcodeproducer.core.cam import Operation, ToolGroup
from gcodeproducer.core.cam.planning import generate
from gcodeproducer.core.cam.planner import FeedPolicy, EntryExitPlanner, LinkPlanner, MotionPlan
from gcodeproducer.core.cam.planner.planner_constants import PHASES, LEAD_BASE_PHASES, FACTOR_PHASES
from gcodeproducer.core.cam.height_stock import HeightStock
from gcodeproducer.core.cam.stock import Stock
from gcodeproducer.core.jobs.cut_condition import CutCondition
from gcodeproducer.core.gcode.simulation import simulate
from gcodeproducer.stages.base import StageContext
from gcodeproducer.stages.cam.cam_emit import CAMEmit
from tests.helpers import stepped_part, floor_ref, job_for

SLOT = CutCondition(1.0, "slot", "neutral", 0.5)
HSM = CutCondition(0.2, "hsm", "climb", 1.1)
AIR = CutCondition(0.0, "air", "air", 1.0)


def test_feed_policy_phase_base_band_factor_and_cap():
    policy = FeedPolicy(0)
    assert set(LEAD_BASE_PHASES) | set(FACTOR_PHASES) <= set(PHASES)
    # A lead-in is a lead-base move AND (normally) slotting: both apply.
    assert policy.rate("lead_in", 1000, 300, SLOT) == 150
    assert policy.rate("lead_in", 1000, 300, AIR) == 300
    assert policy.rate("cut", 1000, 300, SLOT) == 500
    assert policy.rate("cut", 1000, 300, HSM) == 1100
    assert policy.rate("link", 1000, 300, SLOT) == 500
    # A vertical plunge keeps its plunge rate; a verified-air approach is unscaled.
    assert policy.rate("plunge", 1000, 300, SLOT) == 300
    assert policy.rate("approach", 1000, 300, AIR) == 300
    # Down into material steeper than the ramp is a plunge: plunge rate, unscaled, identified as one.
    assert policy.rate("cut", 1000, 300, SLOT, steep=True) == 300
    assert policy.rate("cut", 1000, 300, SLOT, steep=True, plunge_base=120) == 120
    assert policy.rate("lead_in", 1000, 300, SLOT, steep=True, plunge_base=120) == 120
    assert policy.rate("plunge", 1000, 300, SLOT, plunge_base=120) == 120
    assert policy.rate("lead_in", 1000, 300, AIR, plunge_base=120) == 300  # lead-ins keep their own rate
    assert policy.rate("cut", 100, 300, SLOT, steep=True) == 100  # never faster than cutting
    assert policy.feature("cut", SLOT, steep=True) == policy.feature("link", HSM, steep=True) == "plunge"
    assert policy.rate("cut", 1000, 300, AIR, steep=True) == 1000 and policy.feature("cut", AIR, steep=True) != "plunge"
    # An approach the cautious check rated as touching stock is not called air (it was, until 0.2.97).
    assert policy.feature("approach", SLOT, steep=True) == "plunge"
    assert policy.feature("approach", AIR, steep=True) == policy.feature("approach", SLOT) == "air"
    capped = FeedPolicy(400)
    assert capped.rate("cut", 1000, 300, HSM) == 400 and capped.capped == {(1100, 400)}
    with pytest.raises(ValueError, match="nonnegative"):
        FeedPolicy(-1)
    with pytest.raises(ValueError, match="positive"):
        policy.rate("cut", 0, 300)


def test_descent_feed_blends_by_angle_from_level_to_lead_in_to_plunge():
    policy = FeedPolicy(0)
    rate = lambda angle, phase="cut", c=HSM: policy.rate(phase, 1000, 300, c, plunge_base=100, angle=angle, ramp=10)
    # Level: the cut rate (HSM 1100); at the lead-in angle: the lead-in rate (300 x 1.1); straight down: plunge.
    assert rate(0) == 1100 and rate(10) == pytest.approx(330) and rate(90) == 100
    assert rate(5) == pytest.approx((1100 + 330) / 2) and rate(50) == pytest.approx((330 + 100) / 2)
    rates = [rate(a) for a in range(0, 91)]
    assert all(b <= a + 1e-9 for a, b in zip(rates, rates[1:]))  # never faster as it gets steeper
    assert max(abs(b - a) for a, b in zip(rates, rates[1:])) < 0.1 * 1100  # no jumps
    assert rate(30, c=AIR) == 1000  # descending through air is not a descent into material
    assert rate(5, "lead_in", SLOT) == 150 and rate(50, "lead_in", SLOT) == pytest.approx(125)
    assert policy.rate("plunge", 1000, 300, SLOT, plunge_base=100, angle=0) == 100


def test_feed_policy_features_keep_phase_and_engagement_apart():
    policy = FeedPolicy(0)
    assert policy.feature("lead_in", SLOT) == "lead_in"
    assert policy.feature("plunge", SLOT) == "plunge"
    assert policy.feature("approach", AIR) == "air"
    assert policy.feature("cut", SLOT) == "slot"
    assert policy.feature("cut", HSM) == "hsm"
    conflict = CutCondition(0.5, "cut", "conventional", 1.0, conflict=True)
    assert policy.feature("cut", conflict) == "conflict"
    assert FeedPolicy(0, highlight_conflicts=False).feature("cut", conflict) == "cut"


def cleared_state():
    stock = Stock(x=0, y=0, top=0, width=40, depth=40, height=10)
    state = HeightStock(stock, 0.1)
    state.heights[:] = 0
    state.heights[
        (state.y[:, None] > 10) & (state.y[:, None] < 30) & (state.x[None, :] > 10) & (state.x[None, :] < 30)
    ] = -5
    return state


def test_entry_planner_ramps_only_into_material():
    state = cleared_state()
    planner = EntryExitPlanner(10, 0.5, 2)
    square = np.array([[15, 15], [25, 15], [25, 25], [15, 25.0]])
    # Inside the cleared pocket the start column is clear down to Z-5: no lead.
    assert not planner.enters_material(state, (20, 20), -5)
    assert planner.planar(state, square, True, -5, 4) == (None, None)
    # Below the cleared floor the descent meets material: a ramp along the path.
    lead, kind = planner.planar(state, square, True, -6, 4)
    assert lead is not None and kind in ("linear", "helix")
    assert np.allclose(lead[-1], [15, 15, -6]) and lead[0, 2] == pytest.approx(-4.5)
    # Unknown material (no stock) is conservatively treated as entering material.
    assert planner.enters_material(None, (20, 20), -5)
    assert planner.planar(None, square, True, -5, 4) == (None, None)  # but no ramp without a state
    assert planner.planar(state, square[:1], True, -6, 4) == (None, "degenerate")


def test_link_planner_heights_and_stay_down():
    state = cleared_state()
    links = LinkPlanner(10, 1, 0.5, True, 2)
    position = np.array([20, 20, -5.0])
    assert links.stay_at_depth(state, position, (22, 22), -6)
    assert links.stay_at_depth(state, position, (22, 22), -5)  # same cutting Z
    assert not links.stay_at_depth(state, position, (22, 22), -4)  # higher entry
    assert not links.stay_at_depth(state, position, (5, 5), -6)  # material at the target
    assert not links.stay_at_depth(None, position, (22, 22), -5)  # no verified stock
    state.heights[:, (state.x > 24) & (state.x < 25)] = 0
    assert not links.stay_at_depth(state, position, (28, 20), -5)  # clear endpoints, blocked route
    assert not LinkPlanner(10, 1, 0.5, False, 2).stay_at_depth(state, position, (22, 22), -6)
    assert links.travel_height(state, position, (22, 22), -5) == pytest.approx(-4)
    assert links.travel_height(state, position, (5, 5), -5) == pytest.approx(1)
    assert links.travel_height(None, position, (5, 5), -5) == 10
    assert links.descent_height(state, 1, (22, 22), -6, lead=True) == pytest.approx(-4.5)
    assert links.descent_height(state, 1, (22, 22), -6, lead=False) == pytest.approx(-4)


def test_inward_waypoint_routes_around_uncut_material():
    stock = Stock(x=0, y=0, top=0, width=40, depth=40, height=10)
    state = HeightStock(stock, 0.1)
    a = np.array([5.0, 5.0, -2.0])
    b = np.array([15.0, 15.0, -2.0])
    via = np.array([5.0, 15.0, -2.0])
    state.cut(a, via, 3.0)
    state.cut(via, b, 3.0)
    links = LinkPlanner(10, 1, 0.5, True, 2.0)
    assert not links.stay_at_depth(state, a, b[:2], b[2])
    candidates = np.array([[10.0, 10.0], via[:2]])
    np.testing.assert_array_equal(links.inward_waypoint(state, a, b[:2], candidates), via[:2])
    assert links.inward_waypoint(state, a, b[:2], candidates[:1]) is None


def emitted(libset, smoothing=None, **fields):
    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset)
    if smoothing is not None:
        job.preferences["cam_feed_smoothing"] = smoothing
    for key, value in fields.items():
        setattr(op, key, value)
    generate(job, StageContext())
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    return job, op


def test_every_feed_move_is_a_planned_segment_with_a_phase(libset):
    job, _ = emitted(libset)
    plan = job.motion_plan
    assert isinstance(plan, MotionPlan)
    feeds = [l for l in job.program.lines if l.cmd == "G1"]
    planned = [s for s in plan.segments if s.motion and s.phase != "rapid"]
    assert len(feeds) == len(planned)
    assert {s.phase for s in plan.segments if s.motion} <= set(PHASES)
    # Non-motion program lines (layer markers, spindle / tool change) are planned too.
    assert {s.phase for s in plan.segments if not s.motion} == {"comment", "command"}
    assert plan.of("lead_in") and plan.of("cut") and plan.of("link")
    # Lead-ins that contact material carry their measured band (normally slot).
    regimes = plan.regimes(("lead_in",))
    assert regimes["slot"] > 0


def test_move_estimate_counts_xyz_subdivision_and_closed_planar_edges():
    from types import SimpleNamespace
    from gcodeproducer.core.cam.planner.move_estimate import estimate_cut_segments
    from gcodeproducer.core.jobs.path import Path

    layer = SimpleNamespace(
        plan=None,
        paths=[
            Path("cut", np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [2.0, 0.0, -1.0]])),
            Path("cut", np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]), closed=True),
        ],
    )
    assert estimate_cut_segments([layer], {}, {"diameter": 3.0}, SimpleNamespace(resolution=0.05)) == 8


def test_chunked_planning_preserves_commands_feeds_and_checks(libset, monkeypatch):
    from gcodeproducer.core.cam.planner import motion_plan

    expected, _ = emitted(libset)
    monkeypatch.setattr(motion_plan, "MOTION_CHUNK_SIZE", 7)
    streamed, _ = emitted(libset)
    assert not streamed.motion_plan.complete
    assert len(streamed.motion_plan.segments) == 7
    assert streamed.motion_plan.total == expected.motion_plan.total
    assert streamed.program.to_text() == expected.program.to_text()
    assert [line.engagement for line in streamed.program.lines if line.note] == [
        line.engagement for line in expected.program.lines if line.note
    ]
    assert streamed.warnings == expected.warnings
    for a, b in zip(streamed.material_results, expected.material_results, strict=True):
        np.testing.assert_array_equal(a.heights, b.heights)


def test_planar_lead_in_uses_measured_band_and_operation_override(libset):
    # Feed smoothing off: this checks each band's own rate (smoothing may only lower them).
    job, op = emitted(libset, 0, slotting_feed=30, unlock_lead_feed=True, lead_feed=300)
    sim = simulate(job.program)
    slot_leads = [s for s in job.motion_plan.of("lead_in") if s.condition.regime == "slot"]
    assert slot_leads and all(s.rate == pytest.approx(90) for s in slot_leads)  # 300 x operation 30 %
    air_leads = [s for s in job.motion_plan.of("lead_in") if s.condition.regime == "air"]
    assert all(s.rate == pytest.approx(300) for s in air_leads)
    rows = [i for i, l in enumerate(job.program.lines) if l.cmd == "G1" and l.feature == "lead_in"]
    assert set(np.round(sim.feed[rows], 6)) <= {90.0, 300.0} | {s.rate for s in job.motion_plan.of("lead_in")}


def test_operation_lead_angle_reaches_emitted_planar_ramp(libset):
    job, _ = emitted(libset, lead_angle=4.0)
    sim = simulate(job.program)
    ids = [i for i, line in enumerate(job.program.lines) if line.feature == "lead_in" and sim.pz[i] > sim.z[i]]
    assert ids
    drops = sim.pz[ids] - sim.z[ids]
    xy = np.hypot(sim.x[ids] - sim.px[ids], sim.y[ids] - sim.py[ids])
    assert np.all(drops <= np.tan(np.deg2rad(4.0)) * xy + 0.0012)  # serialized XYZ precision
    assert drops.sum() / xy.sum() > np.tan(np.deg2rad(3.0))


def test_planar_reentry_into_cleared_material_skips_the_ramp(libset):
    job, op = emitted(libset)
    first = len(job.motion_plan.of("lead_in"))
    # Repeat the same operation: every entry now descends into material the first one removed.
    repeat = copy.deepcopy(op)
    repeat.name = "Repeat"
    job.cam_setup.groups.append(ToolGroup(job.tools[0].id, [repeat]))
    job.preferences["skip_air_cuts"] = False
    generate(job, StageContext())
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    second_layers = {l.index for l in job.layers if l.plan.name == "Repeat"}
    lines = job.program.lines
    assert not any(l.cmd == "G1" and l.feature in ("lead_in", "plunge") and l.layer in second_layers for l in lines)
    assert any(l.cmd == "G1" and l.feature == "air" and l.layer in second_layers for l in lines)
    assert len(job.motion_plan.of("lead_in")) == first


def test_lead_out_follows_only_cleared_geometry(libset):
    job, _ = emitted(libset)
    outs = job.motion_plan.of("lead_out")
    assert outs and all(s.condition is not None and s.condition.regime == "air" for s in outs)


@pytest.mark.parametrize("kind", ["planar", "surface"])
def test_lead_modes_every_layer_none_for_flat_and_surface_paths(libset, kind):
    from tests.helpers import surface_job

    def leads(mode_in, mode_out):
        if kind == "planar":
            job, op = emitted(libset, lead_in=mode_in, lead_out=mode_out)
        else:
            # A model-limited Pocket raster lines riding the slope: separate lines, many entries (Contour is one path).
            job, op = surface_job(libset, strategy="raster_x", follow_surface=True)
            op.lead_in, op.lead_out = mode_in, mode_out
            generate(job, StageContext())
            CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
        entries, exits, segments = {}, {}, job.motion_plan.segments
        for i, s in enumerate(segments):
            previous = segments[i - 1].phase if i else None
            if s.phase == "lead_in" and previous != "lead_in":
                entries[s.layer] = entries.get(s.layer, 0) + 1
            if s.phase == "lead_out" and previous != "lead_out":
                exits[s.layer] = exits.get(s.layer, 0) + 1
        return entries, exits, job

    every_in, every_out, job = leads("every", "every")
    layer_in, layer_out, _ = leads("layer", "layer")
    assert layer_in and all(n == 1 for n in layer_in.values()) and set(layer_in) <= set(every_in)
    if kind == "surface":
        assert sum(every_in.values()) > sum(layer_in.values())
        # Lead-outs only where carrying on along the line would not cut (others retract straight out).
        assert sum(every_out.values()) >= sum(layer_out.values())
    assert all(n == 1 for n in layer_out.values())
    none_in, none_out, job = leads("none", "none")
    assert not none_in and not none_out
    if kind == "surface":
        from tests.helpers import assert_program_clear

        assert_program_clear(job.program)
    # Saved booleans (older files) read as every / none.
    assert Operation(lead_in=True, lead_out=False).lead_in == "every"
    assert Operation(lead_in=True, lead_out=False).lead_out == "none"


def test_flat_and_surface_paths_share_one_lead_rule():
    from gcodeproducer.core.cam.leads import path_ramp, ramp_entry

    square = np.array([[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]])
    flat, kind = ramp_entry(square, True, -3.0, 1.0, 2.0)
    same, same_kind = path_ramp(np.column_stack((square, np.full(4, -3.0))), True, 1.0, 2.0)
    assert kind == same_kind == "helix" and np.allclose(flat, same)
    planner = EntryExitPlanner(15.0, 0.5, 1.5)
    assert np.allclose(
        planner.planar_exit(square, True, -3.0, 2.0),
        planner.exit(np.column_stack((square, np.full(4, -3.0))), True, 2.0),
    )


@pytest.mark.parametrize("angle", [0.0, 10.0, 30.0])
def test_lead_out_rises_by_an_arc_along_the_cleared_path_or_at_its_angle_where_it_is_short(libset, angle):
    """Out by an arc off the path, of the lead's length as its radius (LeadShape, as 4-axis leads); where the
    way out is shorter than the arc, a ramp at the Lead-out angle (0: level)."""
    square = np.array([[0.0, 0.0, -3.0], [4.0, 0.0, -3.0], [4.0, 4.0, -3.0], [0.0, 4.0, -3.0]])
    planner = EntryExitPlanner(15.0, 0.5, 1.5, lead_out_angle=angle)
    out = planner.exit(square, True, 3.0)  # 16 mm round: room for an arc of 3 mm
    run = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(out[:, :2], axis=0), axis=1))]
    assert out[0, 2] == -3.0 and run[-1] == pytest.approx(0.99 * 3.0) and len(out) >= 12
    assert np.allclose(out[:, 2], -3.0 + 3.0 - np.sqrt(9.0 - run**2))
    assert np.all(out[:, 1] == 0.0) and np.all(np.diff(out[:, 0]) > 0)  # on past the start, the way it was cutting
    tiny = square * [0.25, 0.25, 1.0]  # 4 mm round: no room for an arc of 6 mm
    short = planner.exit(tiny, True, 6.0)
    run = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(short[:, :2], axis=0), axis=1))]
    assert run[-1] == pytest.approx(4.0) and np.allclose(short[:, 2], -3.0 + np.tan(np.radians(angle)) * run)
    # On a surface path it never goes below the path, and never above safe Z.
    rising = np.array([[0.0, 0.0, -5.0], [10.0, 0.0, 0.0]])
    up = EntryExitPlanner(-1.0, 0.5, 1.5, lead_out_angle=angle).exit(rising[::-1], False, 8.0)
    assert np.all(up[:, 2] <= -1.0 + 1e-9) and np.all(np.diff(up[:, 2]) >= -1e-9)
    # In a program: every lead-out climbs (never descends), whatever the angle.
    job, op = emitted(libset, 0, lead_out_angle=angle)
    sim = simulate(job.program)
    rows = [i for i, l in enumerate(job.program.lines) if l.cmd == "G1" and l.feature == "lead_out"]
    assert rows
    rise = sim.z[rows] - sim.pz[rows]
    assert np.all(rise >= -1e-6) and rise.sum() > 0
    assert job.warnings == []


def test_lead_out_carries_on_forward_at_the_cutting_feed(libset):
    from gcodeproducer.core.cam.lead_shape import LeadShape
    from gcodeproducer.core.cam.leads import rising_exit

    line = np.array([[0.0, 0.0, -2.0], [5.0, 0.0, -2.0]])
    out = rising_exit(line, False, LeadShape(3.0, 10.0, 10.0))
    assert np.allclose(out[[0, -1], :2], [[5.0, 0.0], [5.0 + 0.99 * 3.0, 0.0]]) and np.all(out[:, 1] == 0.0)
    assert out[-1, 2] == pytest.approx(-2.0 + 3.0 - np.sqrt(9.0 - (0.99 * 3.0) ** 2))  # straight on, by an arc
    square = np.array([[0.0, 0.0, -3.0], [4.0, 0.0, -3.0], [4.0, 4.0, -3.0], [0.0, 4.0, -3.0]])
    around = rising_exit(square, True, LeadShape(3.0, 10.0, 0.0))
    assert np.allclose(around[[0, -1], :2], [[0.0, 0.0], [0.99 * 3.0, 0.0]])  # on past the start, as it was cutting
    # In a program: each lead-out leaves in the direction of the last cutting move, at the cut feed (no slow-down).
    job, op = emitted(libset, 0)
    plan = job.motion_plan.segments
    checked = 0
    for i, s in enumerate(plan):
        if s.phase == "lead_out" and plan[i - 1].phase == "cut":
            cut = plan[i - 1].end[:2] - plan[i - 1].start[:2]
            out = s.end[:2] - s.start[:2]
            if np.linalg.norm(cut) > 1e-6 and np.linalg.norm(out) > 1e-6:
                assert np.dot(cut, out) / np.linalg.norm(cut) / np.linalg.norm(out) > 0.99
                data = job.layers[s.layer].plan.cutting
                assert s.rate > data.lead_feed and s.rate >= min(plan[i - 1].rate, data.feed) - 1e-6
                checked += 1
    assert checked


def test_lead_out_is_skipped_and_the_tool_retracts_straight_up_when_carrying_on_would_cut(libset):
    from tests.helpers import surface_job

    # A model-limited Pocket raster lines riding the slope: separate lines, each ending against a wall of the pocket.
    job, op = surface_job(libset, strategy="raster_x", follow_surface=True)
    generate(job, StageContext())
    ctx = StageContext()
    CAMEmit().run(job, CAMEmit.resolve({}), ctx)
    assert any("lead-outs skipped" in m for m in ctx.messages)
    segments = [s for s in job.motion_plan.segments if s.end is not None and s.start is not None]
    ends = 0
    for a, b in zip(segments, segments[1:]):
        if a.phase == "cut" and b.phase not in ("cut", "lead_out"):
            assert np.allclose(b.end[:2], b.start[:2]) and b.end[2] > b.start[2]  # straight up
            ends += 1
    assert ends


def test_the_arc_boxes_choose_an_arc_or_a_ramp_for_each_lead(libset):
    """Lead-in: a ramp unless Arc is checked, then an arc tangent to the path where the drop fits one of the
    lead's length. Lead-out: an arc unless Arc is unchecked, then a ramp at the Lead-out angle."""
    from gcodeproducer.core.cam.leads import path_ramp
    from gcodeproducer.core.cam.lead_shape import LeadShape

    assert (Operation().lead_in_arc, Operation().lead_out_arc) == (False, True)
    line = np.array([[0.0, 0.0, -2.0], [30.0, 0.0, -2.0]])
    ramp, _ = path_ramp(line, False, -1.0, 3.0, 10.0, LeadShape(3.0, 10.0, 10.0, (False, True)))
    assert len(ramp) == 2 and ramp[0, 0] == pytest.approx(1.0 / np.tan(np.radians(10.0)))  # straight, at the angle
    arc, kind = path_ramp(line, False, -1.0, 3.0, 10.0, LeadShape(3.0, 10.0, 10.0, (True, True)))
    span = np.sqrt(9.0 - 4.0)  # an arc of radius 3 coming down 1
    assert kind == "linear" and arc[0, 0] == pytest.approx(span) and arc[0, 2] == pytest.approx(-1.0)
    assert np.allclose(arc[:, 2], -2.0 + 3.0 - np.sqrt(9.0 - arc[:, 0] ** 2)) and len(arc) >= 12
    assert np.allclose(arc[-1], line[0]) and np.all(np.diff(arc[:, 2]) <= 1e-12)  # down onto the start, tangent
    deep, _ = path_ramp(line, False, 3.0, 3.0, 10.0, LeadShape(3.0, 10.0, 10.0, (True, True)))
    assert len(deep) == 2  # 5 mm does not fit in an arc of 3: the ramp
    square = np.array([[0.0, 0.0, -3.0], [4.0, 0.0, -3.0], [4.0, 4.0, -3.0], [0.0, 4.0, -3.0]])
    out = EntryExitPlanner(15.0, 0.5, 1.5, lead_out_angle=20.0, arcs=(False, False)).exit(square, True, 3.0)
    run = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(out[:, :2], axis=0), axis=1))]
    assert np.allclose(out[:, 2], -3.0 + np.tan(np.radians(20.0)) * run)  # a ramp at the Lead-out angle
    # In a program: with Arc off for the lead-out its moves climb at no more than the angle.
    job, op = emitted(libset, 0, lead_out_arc=False, lead_out_angle=10.0)
    sim = simulate(job.program)
    rows = [i for i, l in enumerate(job.program.lines) if l.cmd == "G1" and l.feature == "lead_out"]
    rise = sim.z[rows] - sim.pz[rows]
    xy = np.hypot(sim.x[rows] - sim.px[rows], sim.y[rows] - sim.py[rows])
    assert rows and np.all(rise <= np.tan(np.radians(10.0)) * xy + 0.002)
