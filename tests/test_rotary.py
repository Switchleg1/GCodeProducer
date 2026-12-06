"""4-axis work: the turning axis, the model about it, the Contour that spirals round it, and its program."""

import math

import numpy as np
import pytest

from gcodeproducer.core.cam import CAMSetup, Depth, HoldingTab, Operation, Stock, ToolGroup
from gcodeproducer.core.cam.tabs import resolve_tabs
from gcodeproducer.core.cam.planning import generate
from gcodeproducer.core.cam.four_axis.axis import RotaryAxis
from gcodeproducer.core.cam.four_axis.drop import RotaryDrop
from gcodeproducer.core.cam.four_axis.surface import RotarySurface
from gcodeproducer.core.cam.four_axis.material import RotaryMaterial
from gcodeproducer.core.cam.four_axis.stock import RotaryStock
from gcodeproducer.core.cam.work_datum import safe_height
from gcodeproducer.core.gcode.gcode_constants import RAPID
from gcodeproducer.core.gcode.simulation import simulate
from gcodeproducer.core.gcode.toolpath import build_toolpath
from gcodeproducer.core.jobs.session import build_job
from gcodeproducer.stages.base import StageContext
from gcodeproducer.stages.cam.cam_emit import CAMEmit
from tests.helpers import box_tris, floor_ref, job_for, notched_bar, operation, revolved, stepped_part
from gcodeproducer.core.geometry import Mesh


def wavy(x):
    """Radius of the test part along its axis: 10 mm, 4 mm more and less in waves."""
    return 10 + 4 * np.sin(np.asarray(x, float) / 6)


def turned_job(libset, axis="a", shape="cylinder", machine=(), **fields):
    """A 60 mm wavy part along the turning axis in Auto stock, with one 4-axis Contour by the 3 mm end mill."""
    mesh = revolved([(x, float(wavy(x))) for x in np.linspace(0, 60, 121)], along=0 if axis == "a" else 1)
    tool = libset["tool"].get("3-mm-flat-endmill")
    given = {"kind": "contour", "strategy": "around", "stepdown": 2, "stepover": 40, "cut_direction": "climb"}
    op = operation(**{**given, **fields})
    setup = CAMSetup([ToolGroup(tool.id, [op])])
    setup.set_mode("cam4", axis)
    setup.stock.shape = shape
    setup.stock.auto(mesh, axis)
    router = libset.machines.get("generic-300-router")
    router.values.update(dict(machine))
    return build_job("cam", router, tools=[tool], mesh=mesh, cam_setup=setup), op


def program(job):
    """Plan and write the job: its program as text lines."""
    job.warnings = []
    generate(job, StageContext())
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    return list(job.program.iter_text())


def words(line):
    """The axis and feed words of a program line."""
    return {word[0]: float(word[1:]) for word in line.split(";")[0].split()[1:]}


def test_the_axis_runs_through_the_middle_of_the_stock_wherever_it_is_put():
    setup = CAMSetup(stock=Stock(x=5, y=20, top=-3, width=80, depth=30, height=40))
    assert RotaryAxis.of(setup) is None  # three-axis work
    setup.set_mode("cam4", "a")
    a = RotaryAxis.of(setup)
    assert (a.letter, a.along, a.centre, (a.low, a.high), a.half) == ("A", 0, (35.0, -23.0), (5.0, 85.0), (15.0, 20.0))
    assert a.swing == pytest.approx(25.0) and a.top == pytest.approx(2.0)  # a block's corners swing widest
    assert np.allclose(a.stock_radius([0, math.pi / 2, math.atan2(15, 20)]), [20, 15, 25])
    setup.set_rotary("b")
    b = RotaryAxis.of(setup)
    assert (b.letter, b.along, b.centre, (b.low, b.high), b.half) == ("B", 1, (45.0, -23.0), (20.0, 50.0), (40.0, 20.0))
    setup.stock.shape = "cylinder"  # a round bar: as thick as the smaller of the two sizes across
    assert RotaryAxis.of(setup).swing == pytest.approx(20.0) and RotaryAxis.of(setup).round
    setup.stock.height = 0
    assert RotaryAxis.of(setup) is None  # no stock to turn
    with pytest.raises(ValueError, match="Unknown turning axis"):
        setup.set_rotary("c")


def test_a_positive_angle_is_a_right_handed_turn_of_the_cutter_about_the_axis():
    """Turned to +90, the cutter (over the axis, pointing down) is over what lay towards -Y for A, +X for B."""
    block = Stock(x=0, y=-10, top=10, width=50, depth=20, height=20)
    a = RotaryAxis.of(CAMSetup(stock=block, rotary="a"))
    tip = a.tip(12.0, 7.0)
    assert np.allclose(tip, [12, 0, 7])
    assert np.allclose(a.on_part(tip, 90.0), [12, -7, 0]) and np.allclose(a.on_part(tip, 360.0), tip)
    b = RotaryAxis.of(CAMSetup(stock=Stock(x=-10, y=0, top=10, width=20, depth=50, height=20), rotary="b"))
    assert np.allclose(b.on_part(b.tip(12.0, 7.0), 90.0), [7, 12, 0])
    for axis in (a, b):  # and polar() reads the part the same way round
        along, angle, distance = axis.polar(axis.on_part(axis.tip([3.0, 4.0], [5.0, 6.0]), [30.0, 200.0]))
        assert (
            np.allclose(along, [3, 4]) and np.allclose(np.degrees(angle), [30, 200]) and np.allclose(distance, [5, 6])
        )


def test_two_sided_and_four_axis_exclude_each_other_and_the_axis_is_saved():
    setup = CAMSetup()
    setup.set_mode("cam2")
    setup.set_mode("cam4", "b")
    assert setup.rotary == "b" and not setup.two_sided
    setup.stock.shape = "cylinder"
    again = CAMSetup.from_dict(setup.to_dict())
    assert again.rotary == "b" and again.stock.shape == "cylinder"
    setup.set_mode("cam2")
    assert setup.rotary == ""
    with pytest.raises(ValueError, match="Unknown stock shape"):
        Stock(shape="hexagon")


def test_auto_stock_is_centred_on_the_model_for_four_axis_work():
    mesh = revolved([(0, 5.0), (30, 8.0)])
    mesh.vertices[:, 1:] += (40.0, -12.0)  # anywhere
    block, bar = Stock(margin=2), Stock(margin=2, shape="cylinder")
    block.auto(mesh, "a")
    bar.auto(mesh, "a")
    for stock in (block, bar):
        axis = RotaryAxis.of(CAMSetup(stock=stock, rotary="a"))
        assert axis.centre == pytest.approx((40.0, -12.0), abs=1e-6) and (axis.low, axis.high) == (-2.0, 32.0)
        assert axis.swing >= 10.0 - 1e-6  # the model (8 mm) and the margin fit inside
    assert (bar.depth, bar.height) == pytest.approx((20.0, 20.0), abs=1e-6)


def test_safe_z_is_above_everything_the_turning_stock_sweeps(libset):
    job, _ = turned_job(libset, shape="block")
    axis = RotaryAxis.of(job.cam_setup)
    assert axis.swing > axis.half[1] + 5  # the corners of the block
    assert safe_height(job) == pytest.approx(axis.top + job.m("safe_z"))


def brute_drop(surface, row, column, radius, ball):
    """The cutter's height at a point (in rows and columns of the grid), one spoke of model at a time: what
    RotarySurface.drop_at must give, however it gets there."""
    rows, columns = surface.radius.shape
    best = 0.0
    for i in range(rows):
        wide2 = radius**2 - (max(abs(i - row) - 0.5, 0) * surface.step) ** 2
        if wide2 <= 0:
            continue
        wide = math.sqrt(wide2)
        for c in range(columns):
            lean = max(abs((c - column + columns / 2) % columns - columns / 2) - 0.5, 0) * surface.turn
            spoke = float(surface.radius[i, c])
            if lean >= math.pi / 2 or spoke <= 0:
                continue
            cos, sin = math.cos(lean), math.sin(lean)
            if ball:  # highest where the spoke meets the ball: its end, or where it is tangent
                reached = spoke if sin <= 1e-12 else min(spoke, wide * cos / sin)
                best = max(best, reached * cos - radius + math.sqrt(max(wide2 - (reached * sin) ** 2, 0)))
            else:  # highest where it leaves the flat end's side, or its end
                best = max(best, (spoke if sin <= 1e-12 else min(spoke, wide / sin)) * cos)
    return best


@pytest.mark.parametrize("ball", [False, True])
def test_the_cutter_height_over_the_model_is_the_highest_any_spoke_of_it_asks(ball):
    """Spokes passed over in blocks give the same height as every spoke taken one by one."""
    axis = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 12.0, (12.0, 12.0), True)
    surface = RotarySurface(axis, 0, 12, 0.5, 10**7)
    rng = np.random.default_rng(1)
    surface.radius[:] = rng.uniform(2, 10, surface.radius.shape).astype(np.float32)
    surface.radius[8:11] = 0  # a gap in the model
    surface.radius[14:16, 40:50] = 40.0  # a wall: long spokes lift a flat cutter where they leave its side
    row, column = rng.uniform(-2, surface.rows + 2, 200), rng.uniform(0, surface.columns, 200)
    found = surface.drop_at(surface.low + row * surface.step, column * surface.turn, 1.6, ball)
    wanted = [brute_drop(surface, r, c, 1.6, ball) for r, c in zip(row, column)]
    assert np.allclose(found, wanted, atol=1e-4)


def test_cutters_over_a_round_bar_and_a_square_one():
    """A flat cutter or a ball rests on a round bar at its radius. Over the flat of a square bar a flat cutter
    is at the flat; turned to a corner it stands on the corner."""
    bar = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 20.0, (8.0, 8.0), True)
    surface = RotarySurface(bar, -3, 23, 0.2, 10**7)
    stock = RotarySurface.of_stock(bar, surface)
    around = np.linspace(0, 2 * math.pi, 50)
    for ball in (False, True):
        assert np.allclose(stock.drop_at(10.0, around, 1.5, ball), 8.0, atol=1e-3)
        assert stock.drop_at(-2.0, around, 1.5, ball).max() < 1e-6  # nothing beyond the end
    square = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 20.0, (8.0, 8.0), False)
    block = RotarySurface.of_stock(square, surface)

    def tip(degrees):
        return float(block.drop_at(10.0, math.radians(degrees), 1.5)[0])

    for flat in (0, 90):  # never below the flat, and no more than a small share of a cell above it
        assert 8.0 - 1e-4 <= tip(flat) < 8.04
    assert tip(45) == pytest.approx(math.hypot(8, 8), abs=0.02)
    # Leaning 20 degrees off the flat, the cutter's edge is what touches: the flat as it rises under that edge.
    lean = math.radians(20)
    true = (8 + 1.5 * math.sin(lean)) / math.cos(lean)
    assert true - 1e-3 <= tip(20) < true + 0.15  # not below it; within a cell (0.2 mm) above


def test_the_model_is_read_as_its_distance_from_the_axis():
    mesh = revolved([(x, float(wavy(x))) for x in np.linspace(0, 60, 121)])
    axis = RotaryAxis("A", 0, (0.0, 0.0), -2.0, 62.0, (16.0, 16.0), True)
    surface = RotarySurface.of_mesh(mesh, axis, -2, 62, 0.1, 10**7)
    inside = (surface.positions() > 1) & (surface.positions() < 59)
    furthest = surface.radius.max(axis=1)[inside]
    assert np.abs(furthest - wavy(surface.positions()[inside])).max() < 0.08  # within a cell of slope
    assert surface.radius[surface.positions() < -0.2].max() == 0  # nothing before the model starts
    coarse = RotarySurface.of_mesh(mesh, axis, -2, 62, 0.01, 20_000)  # the cell limit coarsens the grid
    assert coarse.resolution > 0.3 and coarse.radius.size <= 30_000


@pytest.mark.parametrize("axis", ["a", "b"])
def test_a_four_axis_contour_spirals_round_the_model_without_cutting_into_it(libset, axis):
    job, op = turned_job(libset, axis)
    text = program(job)
    letter, along, across = ("A", "X", "Y") if axis == "a" else ("B", "Y", "X")
    assert any(line.startswith("(4-axis:") or "4-axis:" in line for line in text[:12])
    moves = [words(line) for line in text if line.startswith(("G0", "G1"))]
    feeds = [words(line) for line in text if line.startswith("G1")]
    assert all(letter in move or "Z" in move for move in feeds)
    assert not any(across in move for move in feeds)  # the cutter stays over the axis
    assert sum(letter in move for move in feeds) > 100
    assert min(move[along] for move in moves if along in move) == pytest.approx(0, abs=1e-3)
    assert max(move[along] for move in moves if along in move) == pytest.approx(60, abs=1e-3)
    assert len(job.material_results) == 2  # the stock as placed, and after the Contour
    assert not [w for w in job.warnings if w.startswith("Line")]  # no rapid into it, nothing above the flutes
    # On the part: every cutting move is drawn where the cutter is, wrapped round the axis.
    tp = build_toolpath(job.program)
    rotary = job.program.rotary
    names = np.asarray(tp.feature_names)[tp.feature]
    cutting = (tp.kind != RAPID) & ~np.isin(names, ["plunge", "lead_in", "lead_out"])  # (leads start above it)
    ends = tp.p1[cutting].astype(float)
    where, _, distance = rotary.polar(ends)
    assert distance.max() <= rotary.swing + 1e-3 and distance.min() > 6.0
    # The flat end of the cutter (1.5 mm radius, facing the axis) never enters the model.
    side = np.zeros(3)
    side[rotary.along] = 1.0
    deepest = 0.0
    for point in ends[::5]:
        outward = point - rotary.tip(point[rotary.along], 0.0)
        outward /= np.linalg.norm(outward)
        round_it = np.cross(side, outward)
        for t in np.linspace(0, 2 * math.pi, 16, endpoint=False):
            edge = point + 1.5 * (math.cos(t) * side + math.sin(t) * round_it)
            if 0 <= edge[rotary.along] <= 60:
                reach = float(rotary.polar(edge[None])[2][0])
                deepest = max(deepest, float(wavy(edge[rotary.along])) - reach)
    assert deepest < 0.02
    # And it is cut down to: on the crests the cutter touches the model, within a grid cell of slope.
    last = np.abs(where - 3 * math.pi * 6 / 6) < 0.2  # the crest at x = 3 pi
    assert last.any() and distance[last].min() - 14.0 < 0.1


def test_passes_step_down_from_the_stock_and_each_covers_only_where_it_still_cuts(libset):
    job, op = turned_job(libset, lead_in="none", lead_out="none")  # (straight down and up: the leads below)
    program(job)
    axis = RotaryAxis.of(job.cam_setup, job.machine)
    step = job.layers[0].plan.cutting.stepdown
    lows = [layer.z - axis.centre[1] for layer in job.layers]
    assert lows[0] == pytest.approx(axis.swing - step, abs=1e-3)  # the first a depth of cut into the bar
    assert all(a - b == pytest.approx(step, abs=1e-3) for a, b in zip(lows, lows[1:-1]))
    assert lows[-1] == pytest.approx(6.15, abs=0.05)  # the trough, as far as a flat 3 mm cutter gets into it
    spans = [np.ptp(np.asarray(layer.paths[0].points)[:, 0]) for layer in job.layers]
    assert spans[0] == pytest.approx(60) and spans[-1] < 10  # the last only works the trough
    assert all(layer.plan.rotary == axis for layer in job.layers)
    # One unbroken line a pass: down onto the surface, a full-width turn, then a stepover a turn.
    path = job.layers[0].paths[0]
    regimes = [c.regime for c in path.moves.conditions]
    assert len(regimes) == len(path.points) - 1 and regimes[0] == "slot" and regimes[-1] == "cut"
    turns = np.ptp(np.asarray(path.points)[:, 3]) / 360
    assert turns == pytest.approx(60 / (3 * 0.4) + 2, abs=0.01)  # 1.2 mm a turn, and a full turn at each end


def test_the_cutting_direction_decides_which_way_the_stock_turns(libset):
    """Advancing along +X with the uncut stock ahead: turning A positive puts it on the cutter's left
    (conventional, M3), negative on its right (climb). Meander has no meaning for one continuous turn."""
    for direction, sign in (("climb", -1), ("conventional", 1)):
        job, _ = turned_job(libset, cut_direction=direction)
        generate(job, StageContext())
        angles = np.asarray(job.layers[0].paths[0].points)[:, 3]
        assert np.all(np.diff(angles) * sign >= 0) and abs(angles[-1]) > 360
    job, _ = turned_job(libset, cut_direction="meander")
    with pytest.raises(ValueError, match="turns one way only"):
        generate(job, StageContext())


def test_contour_and_pocket_are_planned_for_turning_stock_and_need_stock(libset):
    job, op = turned_job(libset, kind="profile")
    with pytest.raises(ValueError, match="CAM 4D work has Pocket, Contour; switch the Profile operation off"):
        generate(job, StageContext())
    # (A Pocket is cut with a three-axis strategy, and needs a face to turn up, or an angle.)
    job, op = turned_job(libset, kind="pocket", strategy="raster_x")
    with pytest.raises(ValueError, match="pick a face of the model to turn up"):
        generate(job, StageContext())
    job, op = turned_job(libset)
    job.cam_setup.stock.height = 0
    with pytest.raises(ValueError, match="needs allocated stock"):
        generate(job, StageContext())


def test_a_model_that_reaches_the_axis_says_the_stock_is_cut_through(libset):
    job, _ = turned_job(libset)
    job.mesh = revolved([(0, 6.0), (20, 6.0), (20.01, 0.05), (30, 0.05), (30.01, 6.0), (50, 6.0)])
    job.cam_setup.stock.auto(job.mesh, "a")
    generate(job, StageContext())
    assert any("cut through" in warning for warning in job.warnings)


@pytest.mark.parametrize("mode", ["combined", "linear"])
def test_the_feed_written_gives_the_feed_asked_for_over_the_part(libset, mode):
    """A full turn at 15 mm radius is 94.25 mm of cut. At the 300 mm/min of a full-width cut it takes 0.314
    minutes: written as F for 360 units when the controller counts degrees as millimetres, and likewise in
    degrees a minute when it times a move that only turns by its angle."""
    job, _ = turned_job(
        libset, machine={"rotary_feed": mode, "rotary_max_rate": 0, "slotting_feed": 50}, lead_in="none"
    )
    text = program(job)
    first = next(words(line) for line in text if line.startswith("G1") and "A" in line)
    slot = job.layers[0].plan.cutting.feed * 0.5
    assert first == {"A": -360.0, "F": pytest.approx(360 / (2 * math.pi * 15 / slot), rel=1e-3)}
    # The spiral: 60 mm along X in 50 turns at 15 mm radius, at the cutting feed.
    spiral = next(words(line) for line in text if line.startswith("G1") and "X" in line and "A" in line)
    feed = job.layers[0].plan.cutting.feed
    minutes = math.hypot(60, 50 * 2 * math.pi * 15) / feed
    wanted = math.hypot(60, 50 * 360) / minutes if mode == "combined" else 60 / minutes
    assert spiral["F"] == pytest.approx(wanted, rel=2e-3)
    # The run time is the length over the part at those feeds, whichever way F is read.
    tp = build_toolpath(job.program)
    first_turn = tp.line == next(i for i, line in enumerate(text) if line.startswith("G1") and "A" in line)
    assert tp.feed[first_turn] == pytest.approx(slot, rel=1e-3)
    length = np.linalg.norm(tp.p1[first_turn] - tp.p0[first_turn], axis=1).sum()
    assert length == pytest.approx(2 * math.pi * 15, rel=2e-3)  # drawn as an arc, not a chord


def test_the_rotary_axis_is_not_asked_to_turn_faster_than_it_can(libset):
    """At 6 mm radius 600 mm/min over the surface needs 5,730 degrees a minute: a 3,600 limit slows the move."""
    rates = []
    for most in (0, 3600):
        job, _ = turned_job(libset, machine={"rotary_max_rate": most})
        program(job)
        tp = build_toolpath(job.program)
        sim = simulate(job.program)
        turned = tp.line_turn
        fastest = 0.0
        for i, line in enumerate(job.program.lines):
            if line.cmd == "G1" and i and abs(turned[i] - turned[i - 1]) > 1e-9:
                linear = math.dist((sim.px[i], sim.py[i], sim.pz[i]), (sim.x[i], sim.y[i], sim.z[i]))
                degrees = abs(turned[i] - turned[i - 1])
                minutes = math.hypot(linear, degrees) / sim.feed[i]  # the controller times all axes together
                fastest = max(fastest, degrees / minutes)
        rates.append((fastest, tp.stats["est_time_s"]))
        assert job.program.rotary.most == job.m("rotary_max_rate")
    assert rates[0][0] > 3700 and rates[1][0] <= 3600 * 1.001
    assert rates[1][1] > rates[0][1]


def test_the_program_says_where_the_axis_is_and_what_was_checked(libset):
    job, _ = turned_job(libset)
    log = []

    class Listening(StageContext):
        def log(self, message):
            log.append(message)

    generate(job, Listening())
    CAMEmit().run(job, CAMEmit.resolve({}), Listening())
    head = "\n".join(list(job.program.iter_text())[:12])
    assert "4-axis: A axis along X at Y0.000 Z0.000" in head and "swing radius 16.000" in head
    assert any("4-axis material: stock grid" in line for line in log)
    assert any("4-axis Contour about A" in line for line in log) and any("turns of A" in line for line in log)
    assert job.program.clone().rotary == job.program.rotary


def test_the_turning_stock_is_cut_down_to_what_the_program_leaves_and_never_below_it(libset):
    """Replayed, the wavy part's program leaves the stock just outside the model: never inside it (the
    program does not cut into the model, and the stock is never thinner than what is left), and on the crests
    within a cell and the stock grid's rounding of it."""
    job, _ = turned_job(libset)
    program(job)
    stock = RotaryMaterial(job, job.program, simulate(job.program), job.program.rotary)
    warnings, outputs = stock.run()
    grid = stock.stock.grid
    places = grid.positions()
    inside = (places > 1) & (places < 59)
    left = grid.radius[inside].min(axis=1)  # the least stock left round each place along
    true = wavy(places[inside])
    assert np.all(left >= true - 0.02)
    crest = np.abs(places[inside] - 3 * math.pi) < 0.3
    assert np.all(left[crest] - true[crest] < 0.25)
    assert grid.radius[~inside].max() <= 16.0 + 1e-3
    assert [o.label for o in outputs] == ["Initial material", "1.1 Contour"] and not warnings
    reach = np.hypot(outputs[1].positions[:, 1], outputs[1].positions[:, 2])
    assert reach.max() < 16.0 + 1e-3 and np.percentile(reach, 50) < 15.0  # drawn round the axis, cut down


def test_a_cutter_over_a_round_bar_cuts_it_down_from_outside_only():
    """A full turn at 6 mm above the axis of an 8 mm bar takes it down to 6 mm under the cutter's middle; a
    flat cutter standing still at 7 mm takes the spokes it covers from outside down to 7 / cos of their lean.
    Beside the cutter nothing is cut."""
    axis = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 20.0, (8.0, 8.0), True)
    stock = RotaryStock(axis, 0.1, 10**7)
    grid = stock.grid
    assert stock.cut((10, 0, 6), (10, 0, 6), (0.0, 360.0), (1.5, False))
    row = int(round(10 / grid.step))
    assert np.allclose(grid.radius[row], 6.0, atol=1e-3) and np.allclose(grid.radius[row + 20], 8.0)
    assert stock.reaches(9.9, 10.1) >= 6.0 - 1e-3 and stock.reaches(0, 20) == pytest.approx(8.0)  # (never less)
    stock.cut((4, 0, 9), (4, 0, 7), (90.0, 90.0), (1.5, False))  # a plunge
    under = grid.radius[int(round(4 / grid.step))]
    column = int(round(math.pi / 2 / grid.turn))
    assert under[column] == pytest.approx(7.0, abs=0.01) and under[column + grid.columns // 4] == 8.0
    lean = (np.abs(np.arange(-10, 11)) + 0.5) * grid.turn  # (measured from the far side of each cell)
    cut = under[column - 10 : column + 11]
    assert np.all(cut >= 7.0 - 1e-4) and np.all((cut == 8.0) | (cut <= 7.0 / np.cos(np.abs(lean)) + 1e-4))


def test_rapid_moves_into_the_stock_and_a_shank_in_it_are_reported(libset):
    """Flutes 0.5 mm long cutting 1 mm a pass (the cutter's Max depth/pass): the shank goes into fresh stock on
    every pass and is shown as Collision. With 20 mm flutes nothing is."""
    job, _ = turned_job(libset)
    job.tools[0].values["length"] = 20.0
    program(job)
    assert not job.holder_lines
    job, _ = turned_job(libset)
    job.tools[0].values["length"] = 0.5
    program(job)
    assert job.layers[0].plan.cutting.stepdown == 1.0
    found = [w for w in job.warnings if "the shank above the flutes" in w]
    assert len(found) == 1 and "These moves are shown as Collision" in found[0]
    assert len(job.holder_lines) > 20
    assert all(job.program.lines[i].feature == "collision" for i in job.holder_lines)
    # A rapid straight down into the bar.
    lines = job.program.lines
    first = next(i for i, line in enumerate(lines) if "clear of the material" in (line.comment or ""))
    lines[first].set("Z", 2.0)
    sim = simulate(job.program)
    warnings, _ = RotaryMaterial(job, job.program, sim, job.program.rotary).run()
    assert any(w.startswith(f"Line {first + 1}: rapid motion meets the turning stock") for w in warnings)


def test_the_corners_of_a_block_are_turned_through_at_the_rapid_feed(libset):
    """Cutting a square block round: where a pass finds the stock already below it the cutter is in air; those
    moves are Air in Preview and fed as fast as the axes allow, so the block costs less than cutting air."""
    job, _ = turned_job(libset, shape="block", machine={"rotary_max_rate": 0})
    program(job)
    air = [i for i, line in enumerate(job.program.lines) if line.feature == "air" and line.cmd == "G1"]
    cut = [i for i, line in enumerate(job.program.lines) if line.feature == "cut" and line.cmd == "G1"]
    assert len(air) > 100 and cut
    tp = build_toolpath(job.program)
    speed = {i: s for i, s in zip(tp.line, tp.feed)}
    assert np.median([speed[i] for i in air if i in speed]) == pytest.approx(job.m("rapid_xy"), rel=0.01)
    assert max(speed[i] for i in cut if i in speed) <= job.layers[0].plan.cutting.feed * 1.001
    # The stock is cut round all the same: the corners are gone after the passes.
    points = job.material_results[-1].positions
    reach = np.hypot(points[:, 1], points[:, 2])[(points[:, 0] > 1) & (points[:, 0] < 59)]  # (not past the model)
    assert reach.max() < 16.0


def end_anchor(mesh, along_axis, high=True):
    """A holding-tab anchor on the face at one end of a turned part (the triangle furthest along the axis)."""
    centres = mesh.vertices[mesh.triangles].mean(axis=1)[:, along_axis]
    triangle = int(np.argmax(centres) if high else np.argmin(centres))
    return HoldingTab(triangle, [1 / 3, 1 / 3, 1 / 3], width=4.0)


def test_a_holding_tab_in_four_axis_work_is_a_rod_on_the_axis_to_the_nearer_end(libset):
    """Clicked on the end of the part, a tab runs on the turning axis from half its width inside the part to the
    end of the stock: a rod as wide as the tab, centred on the axis."""
    job, _ = turned_job(libset)
    setup = job.cam_setup
    setup.tabs = [end_anchor(job.mesh, 0, high=True), end_anchor(job.mesh, 0, high=False)]
    (lo, hi), (lo2, hi2) = resolve_tabs(job.mesh, setup)
    axis = RotaryAxis.of(setup)
    assert (lo[0], hi[0]) == pytest.approx((60 - 2, axis.high))  # +X end: from 2 mm into the part to the stock end
    assert (lo2[0], hi2[0]) == pytest.approx((axis.low, 0 + 2))
    assert np.allclose([lo[1], hi[1], lo[2], hi[2]], [-2, 2, -2, 2])  # round the axis, 4 mm across
    setup.tabs[0].direction = "-x"  # to the other end: the whole length
    assert resolve_tabs(job.mesh, setup)[0][0][0] == pytest.approx(axis.low)
    setup.tabs[0].direction = "+y"
    with pytest.raises(ValueError, match="runs along the turning axis"):
        resolve_tabs(job.mesh, setup)
    setup.tabs[0].direction, setup.tabs[0].width = "auto", 40.0
    with pytest.raises(ValueError, match="less than the stock"):
        resolve_tabs(job.mesh, setup)


def test_holding_tabs_keep_the_part_joined_where_it_comes_down_to_the_axis(libset):
    """A part whose ends taper to points on the axis: without tabs the passes go down to the points (the stock
    is cut through). With a 4 mm rod at each end the cutter stays 2 mm from the axis along the rods, and the
    stock replayed keeps a rod joining the part to each end."""
    profile = [(0, 0.2), (20, 2.0), (25, 8.0), (35, 8.0), (40, 2.0), (60, 0.2)]

    def tapered(tabs):
        job, _ = turned_job(libset)
        job.mesh = revolved(profile)
        job.cam_setup.stock.auto(job.mesh, "a")
        job.cam_setup.tabs = [end_anchor(job.mesh, 0, True), end_anchor(job.mesh, 0, False)] if tabs else []
        program(job)
        return job

    job = tapered(False)
    assert any("cut through" in w for w in job.warnings)
    job = tapered(True)
    assert not any("cut through" in w for w in job.warnings)
    points = np.vstack([np.asarray(layer.paths[0].points)[1:] for layer in job.layers])
    on_rods = (points[:, 0] <= 0.5) | (points[:, 0] >= 59.5)  # the cutter's middle over a rod
    assert on_rods.sum() > 10 and points[on_rods, 2].min() >= 2.0 - 1e-6
    material = RotaryMaterial(job, job.program, simulate(job.program), job.program.rotary)
    material.run()
    places = material.stock.grid.positions()
    for end in (-1.0, 0.5, 59.5, 61.0):  # a rod of stock round the axis joins each end of the part to the stock
        row = int(np.argmin(np.abs(places - end)))
        assert material.stock.grid.radius[row].min() >= 2.0 - 1e-3


def test_the_stock_beyond_the_model_is_cut_down_to_the_rods_that_run_through_it(libset):
    """A bar 10 mm longer than the part at each end. Without tabs it is left whole beyond the part (it holds the
    part). With a rod at each end, the passes go on to the stock's ends and leave only the rods there."""
    profile = [(0, 8.0), (60, 8.0)]

    def bar(tabs):
        job, _ = turned_job(libset)
        job.mesh = revolved(profile)
        job.cam_setup.stock.margin = 10.0
        job.cam_setup.stock.auto(job.mesh, "a")
        job.cam_setup.tabs = [end_anchor(job.mesh, 0, True), end_anchor(job.mesh, 0, False)] if tabs else []
        program(job)
        material = RotaryMaterial(job, job.program, simulate(job.program), job.program.rotary)
        material.run()
        grid = material.stock.grid
        return job, grid, grid.positions()

    job, grid, places = bar(False)
    beyond = (places < -2) | (places > 62)
    assert grid.radius[beyond].min() >= 18.0 - 1e-3  # the bar as it was (radius 18 with the 10 mm margin)
    job, grid, places = bar(True)
    axis = job.program.rotary
    xs = [float(np.asarray(layer.paths[0].points)[:, 0].min()) for layer in job.layers]
    assert min(xs) == pytest.approx(axis.low + 1.5)  # the cutter's edge at the stock's end
    beyond = ((places > -8) & (places < -2)) | ((places > 62) & (places < 68))
    left = grid.radius[beyond]
    assert left.min() >= 2.0 - 1e-3 and left.max() < 2.6  # the rods, and the ridges a flat cutter leaves on them
    assert grid.radius[(places > 5) & (places < 55)].min() >= 8.0 - 0.02  # the part itself untouched


def test_beside_the_end_faces_every_pass_turns_once_round_close_to_the_face(libset):
    """A 20 mm bar part with flat ends in a 10 mm longer stock, held by rods: the spiral rides up onto an end
    face as soon as its cutter reaches it, and steps a stepover a turn, so it turns once round at each face
    with its edge just clear of it. The stock left beside the faces is then no higher than the rods (and the
    ridges between turns), up to within a few cells of each face."""
    job, _ = turned_job(libset, stepover=80)
    job.mesh = revolved([(0, 8.0), (60, 8.0)])
    job.cam_setup.stock.margin = 10.0
    job.cam_setup.stock.auto(job.mesh, "a")
    job.cam_setup.tabs = [end_anchor(job.mesh, 0, True), end_anchor(job.mesh, 0, False)]
    program(job)
    material = RotaryMaterial(job, job.program, simulate(job.program), job.program.rotary)
    material.run()
    grid = material.stock.grid
    places = grid.positions()
    near = ((places > -1.2) & (places < -0.3)) | ((places > 60.3) & (places < 61.2))  # up to 0.3 mm of the faces
    assert grid.radius[near].max() < 4.0  # cut down to the rods (2 mm) and the cutter's corners
    lines = [np.asarray(layer.paths[0].points) for layer in job.layers]
    beside = [p for p in lines if np.any(np.abs(p[:, 0] - (0 - 1.5 - 1.5 * 0.075)) < 0.08)]
    assert beside  # the turn beside the face at X0


@pytest.mark.parametrize("direction", ["meander", "climb"])
def test_raster_along_the_axis_cuts_lines_and_turns_between_them(libset, direction):
    """Raster along X: the cutter runs along the axis at one angle, following the model, and the stock turns a
    stepover between lines. Meander joins them at their ends; cut one way the cutter goes back above all the
    material of the pass (not at Safe Z). Either way the part is cut down to the model and not into it."""
    job, _ = turned_job(libset, strategy="along", cut_direction=direction, stepover=60)
    text = program(job)
    feeds = [words(line) for line in text if line.startswith("G1")]
    along_only = [move for move in feeds if "X" in move and "A" not in move]
    assert len(along_only) > 0.5 * len([move for move in feeds if "X" in move])  # mostly lines at one angle
    rapids = [words(line) for line in text if line.startswith("G0") and "Z" in line]
    safe = safe_height(job)
    if direction == "meander":
        assert all(len(layer.paths) == 1 for layer in job.layers)
    else:
        assert all(len(layer.paths) > 30 for layer in job.layers)
        assert sum(move["Z"] < safe - 1e-6 for move in rapids) > 30  # lifts between lines, below Safe Z
    assert not [w for w in job.warnings if w.startswith("Line")]  # no rapid into the stock, no holder contact
    material = RotaryMaterial(job, job.program, simulate(job.program), job.program.rotary)
    material.run()
    grid = material.stock.grid
    places = grid.positions()
    inside = (places > 1) & (places < 59)
    left = grid.radius[inside].min(axis=1)
    assert np.all(left >= wavy(places[inside]) - 0.02)  # never into the model
    crest = np.abs(places[inside] - 3 * math.pi) < 0.3
    assert np.all(left[crest] - wavy(places[inside])[crest] < 0.3)


def test_four_axis_strategies_are_refused_in_three_axis_work(libset):
    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset, kind="contour", strategy="along")
    with pytest.raises(
        ValueError, match="CAM 3D work cuts a Contour by one of: Wall-parallel contours, Raster lines X"
    ):
        generate(job, StageContext())


def grooved_bar():
    """A bar of 8 mm radius, 40 mm long, with two 2 mm thick fins standing out 12 mm from the axis, 4 mm apart:
    a groove with upright walls between them, top and bottom (so that Auto stock is centred on the bar)."""
    bar = revolved([(0, 8.0), (40, 8.0)], sides=120)
    fins = [box_tris(0, y, -12, 40, y + 2, 12) for y in (2.0, -4.0)]
    fin = np.array([t[1:] for tris in fins for t in tris], float).reshape(-1, 3)
    triangles = np.vstack([bar.triangles, len(bar.vertices) + np.arange(len(fin)).reshape(-1, 3)])
    return Mesh(np.vstack([bar.vertices, fin]), triangles)


def test_a_flat_cutter_beside_upright_walls_never_goes_into_them(libset):
    """Every point of the 3 mm flat cutter's end, at every point of the passes, turned onto the part, lies outside
    the bar and its fins. A flat end beside a wall is held up where the wall leaves its side, not where a ball
    would touch it: taking the ball's point let it into the fins (here by up to 0.01 mm, more on taller walls)."""
    job, _ = turned_job(libset, stepover=50)
    job.mesh = grooved_bar()
    job.cam_setup.stock.auto(job.mesh, "a")
    generate(job, StageContext())
    axis = RotaryAxis.of(job.cam_setup)
    round_ = np.linspace(0, 2 * math.pi, 24, endpoint=False)
    disc = np.r_[np.c_[1.49 * np.cos(round_), 1.49 * np.sin(round_), np.zeros(24)], [[0.0, 0.0, 0.0]]]
    # At the points of the passes and between them, as the machine goes from one to the next (falling off a
    # fin top into the groove, a straight move from the top to the floor once cut the fin's edge).
    share = np.linspace(0, 1, 8, endpoint=False)
    points = np.vstack(
        [
            (p[1:-1, None] + share[None, :, None] * np.diff(p[1:], axis=0)[:, None]).reshape(-1, 4)
            for layer in job.layers
            for path in layer.paths
            for p in [np.asarray(path.points)]
        ]
    )
    end = (points[:, None, :3] + disc[None]).reshape(-1, 3)
    on = axis.on_part(end, np.repeat(points[:, 3], len(disc)))
    x, y, z = on[:, 0], on[:, 1], on[:, 2]
    # (At the points: the surface tolerance the passes are thinned to, 0.005 mm. Between them, as the cutter
    # rides round the corner of a fin, the chord of two points of the spiral 0.34 degrees apart: 0.02 mm.)
    at_point = np.repeat(np.arange(len(points)) % 8 == 0, len(disc))
    margin = np.where(at_point, 0.006, 0.02)
    bar = np.hypot(y, z) < 8 - margin
    fin = (np.abs(y) > 2 + margin) & (np.abs(y) < 4 - margin) & (np.abs(z) < 12 - margin)
    assert not ((bar | fin) & (x > margin) & (x < 40 - margin)).any()


@pytest.mark.parametrize("ball", [False, True])
def test_the_drop_from_the_triangles_is_where_the_cutter_first_meets_one(ball):
    """Against single triangles at random, upright cutters over and beside the axis: the height found is the
    highest the cutter can rest on any point of the triangle (a fine sampling of it, which can only be lower)."""
    rng = np.random.default_rng(5)
    radius = 1.5
    for _ in range(150):
        corners = rng.uniform(-2, 2, (3, 3))
        corners[:, 2] = rng.uniform(5, 12, 3)
        a, x, z = (corners[:, k][None] for k in range(3))
        heights = [
            RotaryDrop._edge(a[:, i], x[:, i], z[:, i], a[:, j], x[:, j], z[:, j], radius, ball)[0]
            for i, j in ((0, 1), (1, 2), (2, 0))
        ]
        d2 = a * a + x * x
        corner = np.where(
            d2 <= radius**2, z + (np.sqrt(np.maximum(radius**2 - d2, 0)) - radius if ball else 0), -np.inf
        )
        found = max(float(corner.max()), max(heights), float(RotaryDrop._face(a, x, z, radius, ball)[0]))
        u, v = np.meshgrid(np.linspace(0, 1, 300), np.linspace(0, 1, 300))
        inside = u + v <= 1
        points = (
            corners[0] + u[inside][:, None] * (corners[1] - corners[0]) + v[inside][:, None] * (corners[2] - corners[0])
        )
        flat = points[:, 0] ** 2 + points[:, 1] ** 2
        under = flat <= radius**2
        if not under.any():
            continue
        rest = points[under, 2] + (np.sqrt(radius**2 - flat[under]) - radius if ball else 0)
        assert rest.max() - 1e-9 <= found <= rest.max() + 0.02


def test_the_cutter_gets_down_into_a_groove_the_distance_model_held_shut(libset):
    """The groove between the fins: every direction that passes over it and meets a fin further out counted as
    solid all the way in, holding a cutter in the groove up. Worked out from the triangles, the 3 mm cutter over
    the middle of the 4 mm groove goes down to its floor."""
    job, _ = turned_job(libset, stepover=50)
    job.mesh = grooved_bar()
    job.cam_setup.stock.auto(job.mesh, "a")
    generate(job, StageContext())
    axis = RotaryAxis.of(job.cam_setup)
    points = np.vstack([np.asarray(path.points)[1:] for layer in job.layers for path in layer.paths])
    middle = (np.abs(np.mod(points[:, 3] + 180, 360) - 180) < 4.0) & (points[:, 0] > 5) & (points[:, 0] < 35)
    assert middle.any() and (points[middle, 2] - axis.centre[1]).min() == pytest.approx(8.0, abs=0.01)


def test_reaching_into_crevices_moves_y_there_and_back_and_never_into_the_part(libset):
    """With Reach into crevices the spiral moves the cutter to the side where over the axis it stays off the
    model (beside the fins), sliding in from where it fits, and back over the axis elsewhere: Y words in the
    program, never further to the side than allowed, the cutter's end never inside the part, and in the groove
    its edge gets nearer the walls at the floor than it did square on."""

    def grooved(reach):
        job, _ = turned_job(libset, stepover=50, reach_sides=reach, reach_max=4.0)
        job.mesh = grooved_bar()
        job.cam_setup.stock.auto(job.mesh, "a")
        text = program(job)
        axis = RotaryAxis.of(job.cam_setup)
        points = np.vstack([np.asarray(path.points)[1:] for layer in job.layers for path in layer.paths])
        tips = axis.on_part(points[:, :3], points[:, 3])
        floor = (tips[:, 2] > 0) & (tips[:, 2] < 8.3) & (np.abs(tips[:, 1]) < 2)
        return job, text, axis, points, float(np.abs(tips[floor, 1]).max())

    _, _, _, _, square_on = grooved(False)
    job, text, axis, points, reached = grooved(True)
    sideways = [abs(words(line)["Y"]) for line in text if line.startswith("G1") and "Y" in words(line)]
    assert sideways and max(sideways) <= 4.0 + 1e-6
    over = np.abs(points[:, 1] - axis.centre[0]) < 1e-9
    assert over.any() and np.count_nonzero(np.diff(over.astype(int)) == 1) >= 2  # out to the side and back, often
    assert reached > square_on + 0.05
    round_ = np.linspace(0, 2 * math.pi, 24, endpoint=False)
    disc = np.r_[np.c_[1.49 * np.cos(round_), 1.49 * np.sin(round_), np.zeros(24)], [[0.0, 0.0, 0.0]]]
    end = (points[:, None, :3] + disc[None]).reshape(-1, 3)
    on = axis.on_part(end, np.repeat(points[:, 3], len(disc)))
    x, y, z = on[:, 0], on[:, 1], on[:, 2]
    bar = np.hypot(y, z) < 8 - 0.006
    fin = (np.abs(y) > 2 + 0.006) & (np.abs(y) < 4 - 0.006) & (np.abs(z) < 12 - 0.006)
    assert not ((bar | fin) & (x > 0.006) & (x < 40 - 0.006)).any()
    assert not [w for w in job.warnings if w.startswith("Line")]


@pytest.mark.parametrize("strategy, direction", [("around", "climb"), ("along", "meander"), ("along", "climb")])
def test_a_contour_after_another_takes_what_that_one_left_not_the_stock_again(libset, strategy, direction):
    job, rough = turned_job(libset, stock=1.0, strategy=strategy, cut_direction=direction)
    # Held by rods at both ends: the passes run on past the end faces and turn once round beside each.
    job.cam_setup.stock.margin = 6.0
    job.cam_setup.stock.auto(job.mesh, "a")
    job.cam_setup.tabs = [end_anchor(job.mesh, 0, True), end_anchor(job.mesh, 0, False)]
    finish = Operation(
        kind="contour", stepdown=0.5, stepover=40, cut_direction=direction, strategy=strategy, name="Finish"
    )
    job.cam_setup.groups[0].operations.append(finish)
    program(job)
    axis = RotaryAxis.of(job.cam_setup, job.machine)
    finishing = [layer for layer in job.layers if layer.plan.name == "Finish"]
    roughing = [layer for layer in job.layers if layer.plan.name != "Finish"]
    # From the top of the stock it would take (16 - 6.15) / 0.5 = 20 passes; 1 mm left (and a little more
    # between the roughing passes) takes a few.
    assert 2 <= len(finishing) <= 6, len(finishing)
    # Each a depth of cut below the last: the first never above what the roughing left.
    first = np.asarray(finishing[0].paths[0].points)
    above = np.hypot(first[:, 1] - axis.centre[0], first[:, 2] - axis.centre[1])
    assert above.max() < 14 + 1 + 0.6
    # Never into the model: the tip, wherever a move takes it on the part (a stretch starting past a full turn
    # beside an end face once began a whole turn out, and cut through in one move).
    tp = build_toolpath(job.program)
    rotary = job.program.rotary
    where, _, distance = rotary.polar(tp.p1[tp.kind != RAPID].astype(float))
    inside = (where >= 0) & (where <= 60)
    assert np.all(distance[inside] >= wavy(where[inside]) - 0.05)
    # The last one is down to the model, as far as the cutter gets.
    assert finishing[-1].z - axis.centre[1] == pytest.approx(roughing[-1].z - axis.centre[1] - 1, abs=0.1)
    assert not job.warnings


def test_after_a_tool_change_the_first_rapid_states_every_axis(libset):
    job, _ = turned_job(libset, stock=1.0)
    second = libset["tool"].get("6-mm-flat-endmill")
    job.tools.append(second)
    job.cam_setup.groups.append(
        ToolGroup(second.id, [Operation(kind="contour", strategy="around", stepdown=1, stepover=40)])
    )
    text = program(job)
    change = max(i for i, line in enumerate(text) if " M6" in line)
    first = next(line for line in text[change:] if line.startswith("G0 X"))
    assert all(f" {name}" in first for name in "XYZA"), first  # the machine may not be where it was


def test_finishing_only_where_a_larger_cutter_left_more_never_cuts_into_the_part(libset):
    """Roughed with a 6 mm cutter (held out of the trough) between rods, finished with the 3 mm one: the deeper
    passes work the trough alone, starting past the turn beside the end face, and each begins at the angle
    its spiral does (a stretch once began a whole turn out and cut into the part in one move)."""
    job, _ = turned_job(libset, stock=0.5)
    job.cam_setup.stock.margin = 6.0
    job.cam_setup.stock.auto(job.mesh, "a")
    job.cam_setup.tabs = [end_anchor(job.mesh, 0, True), end_anchor(job.mesh, 0, False)]
    big = libset["tool"].get("6-mm-flat-endmill")
    job.tools.insert(0, big)
    job.cam_setup.groups[0].tool_id = big.id
    small = libset["tool"].get("3-mm-flat-endmill")
    finish = Operation(
        kind="contour", strategy="around", stepdown=0.5, stepover=40, cut_direction="climb", name="Finish"
    )
    job.cam_setup.groups.append(ToolGroup(small.id, [finish]))
    program(job)
    finishing = [layer for layer in job.layers if layer.plan.name == "Finish"]
    # The deeper passes only beside the faces, where the larger cutter could not get as close.
    assert any(len(layer.paths) == 2 for layer in finishing)
    # Moving along the axis it turns as the spiral does, 360 degrees a stepover (1.2 mm), never faster: a
    # stretch goes on from the turn it starts with into its spiral, not a whole turn round in one move.
    for layer in finishing:
        for path in layer.paths:
            points = np.asarray(path.points)
            along, turns = np.abs(np.diff(points[:, 0])), np.abs(np.diff(points[:, 3]))
            moving = along > 1e-4
            assert np.all(turns[moving] <= 360 / 1.2 * along[moving] + 1.0)
    tp = build_toolpath(job.program)
    rotary = job.program.rotary
    where, _, distance = rotary.polar(tp.p1[tp.kind != RAPID].astype(float))
    inside = (where >= 0) & (where <= 60)
    assert np.all(distance[inside] >= wavy(where[inside]) - 0.05)


def test_outer_passes_on_a_block_are_lines_at_its_corners_not_turns_through_air(libset):
    """The wavy part in a square block: the first passes find material only at the block's corners. Turning
    the stock round for them is mostly air at the rotary's top speed; they are cut in lines along the axis at
    the corners, and the passes further in, where material goes all round, are the spiral."""
    job, _ = turned_job(libset, shape="block", machine={"rotary_max_rate": 3600})
    program(job)
    axis = RotaryAxis.of(job.cam_setup, job.machine)
    lined = [layer for layer in job.layers if len(layer.paths) > 1]
    assert lined and lined == job.layers[: len(lined)] and len(lined) < len(job.layers)
    for layer in lined:
        level = layer.z - axis.centre[1]
        for path in layer.paths:
            points = np.asarray(path.points)
            assert np.ptp(points[1:, 3]) < 1e-6  # held at one angle
            # Only where the block stands above the pass (or a line either side of there).
            near = np.radians(points[1, 3]) + np.linspace(-0.25, 0.25, 11)
            assert axis.stock_radius(near).max() > level
    assert not [w for w in job.warnings if w.startswith("Line")]
    lines = build_toolpath(job.program).stats["est_time_s"]
    job.cam_setup.groups[0].operations[
        0
    ].four_axis.edges_first = False  # Machine edges first off: every pass the spiral
    program(job)
    assert all(len(layer.paths) == 1 for layer in job.layers)
    assert lines < build_toolpath(job.program).stats["est_time_s"]


def lead_moves(path, phase):
    """The points of a pass's moves of ``phase`` (with the point each starts from), as (along, angle in
    radians, height above the axis) of the program's (X, Y, Z, degrees) about the A axis at Y0 Z0."""
    points = np.asarray(path.points)
    moves = [i for i, p in enumerate(path.moves.phases) if p == phase]
    if not moves:
        return np.empty((0, 3))
    rows = points[moves[0] : moves[-1] + 2]
    return np.column_stack([rows[:, 0], np.radians(rows[:, 3]), np.hypot(rows[:, 1], rows[:, 2])])


def test_passes_lead_in_by_a_ramp_along_their_path_and_out_by_an_arc_and_lines_from_the_other_way(libset):
    """Every pass comes down onto its path along it, not straight down: by a straight ramp at the Lead-in angle
    (a spiral on round the turn it starts with), and leaves along what it cut by an arc off it, of the cutter's
    diameter. A line along the axis (Machine edges first, on a block) leads in along its own start from the
    other way. The same shapes as three-axis leads (LeadShape)."""
    job, op = turned_job(libset, shape="block", machine={"rotary_max_rate": 3600}, lead_angle=10)
    program(job)
    slope = math.tan(math.radians(10)) * 1.01
    spirals = [path for layer in job.layers if len(layer.paths) == 1 for path in layer.paths]
    lines = [path for layer in job.layers if len(layer.paths) > 1 for path in layer.paths]
    # (A pass that starts above the material needs no lead-in: a line beside a corner, in air.)
    spirals = [path for path in spirals if "lead_in" in path.moves.phases]
    lines = [path for path in lines if "lead_in" in path.moves.phases]
    assert len(spirals) > 3 and len(lines) > 10
    for path in spirals + lines:
        assert path.moves.phases[0] == "plunge" and "lead_out" in path.moves.phases
        lead = lead_moves(path, "lead_in")
        assert np.all(np.diff(lead[:, 2]) <= 1e-6)  # only ever down
        assert lead[0, 2] > lead[-1, 2]
        out = lead_moves(path, "lead_out")
        assert np.all(np.diff(out[:, 2]) >= -1e-6) and out[-1, 2] > out[0, 2] + 0.1  # only ever up
    for path in spirals:
        lead = lead_moves(path, "lead_in")
        assert np.ptp(lead[:, 0]) < 1e-6  # on round the turn at the start
        run = np.abs(np.diff(lead[:, 1])) * (lead[1:, 2] + lead[:-1, 2]) / 2
        assert np.all(-np.diff(lead[:, 2]) <= slope * run + 1e-3)  # a ramp, never steeper than the angle
        out = lead_moves(path, "lead_out")
        along = np.r_[0.0, np.cumsum(np.abs(np.diff(out[:, 1])))] * out[0, 2]  # round the turn it follows
        arc = 3.0 - np.sqrt(np.maximum(9.0 - np.minimum(along, 3.0) ** 2, 0.0))  # of the 3 mm cutter's diameter
        assert np.all(out[:, 2] - out[0, 2] >= arc - 0.05) and out[-1, 2] - out[0, 2] > 2.0
    for path in lines:
        lead = lead_moves(path, "lead_in")
        cut = np.asarray(path.points)
        start = max(i for i, p in enumerate(path.moves.phases) if p == "lead_in") + 1  # the line's own first point
        assert np.ptp(lead[:, 1]) < 1e-9  # along the line, at its angle
        heading = np.sign(cut[start + 1, 0] - cut[start, 0])
        assert np.all(np.sign(np.diff(lead[:, 0])) == -heading)  # coming the other way


def notched_job(libset, contour=False, shape="block", **fields):
    """The notched bar (helpers.notched_bar) in turning stock about A: a Pocket of its notch, the floor picked
    (``fields``: the Pocket's), after a Contour leaving 0.5 mm when ``contour``."""
    mesh, floor = notched_bar()
    tool = libset["tool"].get("3-mm-flat-endmill")
    pocket = dict(kind="pocket", geometry=[floor], start=Depth("stock_top"), end=Depth("selection", extreme="min"))
    ops = [Operation(kind="contour", strategy="around", stepdown=2, stepover=40, stock=0.5)] if contour else []
    ops.append(operation(**{**pocket, "stepdown": 1, "name": "Notch", **fields}))
    setup = CAMSetup([ToolGroup(tool.id, ops)])
    setup.set_mode("cam4", "a")
    setup.stock.shape = shape
    setup.stock.auto(mesh, "a")
    router = libset.machines.get("generic-300-router")
    return build_job("cam", router, tools=[tool], mesh=mesh, cam_setup=setup)


@pytest.mark.parametrize("contour", [False, True])
def test_a_four_axis_pocket_holds_the_stock_with_the_picked_face_up(libset, contour):
    """The notch's floor faces +Y: A is turned to 270 degrees (that face up) and held while X, Y and Z cut it as a
    three-axis Pocket down to the floor (6 mm above the axis), starting at the top of what is there (after a
    Contour, the bar's side and the 0.5 mm it left); the turning stock is then cut down to the floor."""
    job = notched_job(libset, contour)
    text = program(job)
    pocket = [layer for layer in job.layers if layer.plan.name == "Notch"]
    assert pocket and all(layer.plan.held.degrees == pytest.approx(270.0) for layer in pocket)
    assert pocket[-1].z == pytest.approx(6.0, abs=1e-6)
    assert pocket[0].z < (10.5 + 1.0 if contour else 16.2)  # never a pass above what is there
    start = next(i for i, line in enumerate(text) if "Operation: Notch" in line)
    moves = [words(line) for line in text[start:] if line.startswith(("G0", "G1"))]
    turned = [move["A"] for move in moves if "A" in move]
    assert turned and all((angle - 270.0) % 360.0 == pytest.approx(0.0, abs=1e-6) for angle in turned)
    assert len({move["A"] for move in moves if "A" in move}) == 1  # held at one angle all through
    cut = [move for move in moves[1:] if "Y" in move or "X" in move]
    assert all(21.5 - 1e-6 <= move.get("X", 30) <= 38.5 + 1e-6 for move in cut if move.get("Z", 99) < 10)
    material = RotaryMaterial(job, job.program, simulate(job.program), job.program.rotary)
    warnings, _ = material.run()
    assert not warnings and not [w for w in job.warnings if w.startswith("Line")]
    grid = material.stock.grid
    places = grid.positions()
    column = int(round(math.radians(270.0) / grid.turn)) % grid.columns
    floor = grid.radius[np.abs(places - 30) < 5, column]
    assert floor.max() == pytest.approx(6.0, abs=0.1)  # the notch is cut down to its floor
    beside = grid.radius[np.abs(places - 10) < 3, column]
    assert beside.min() > 9.9  # and nowhere beside it


def test_a_four_axis_pocket_holds_the_angle_entered_when_not_turned_to_the_face(libset):
    job = notched_job(libset, index_to_face=False, index_angle=270.0, end=Depth("absolute", 7.0))
    program(job)
    pocket = [layer for layer in job.layers if layer.plan.name == "Notch"]
    assert pocket and pocket[0].plan.held.degrees == pytest.approx(270.0)


def test_four_axis_leads_take_the_arc_boxes_too():
    """A line along the axis, 1 mm to come down: by a ramp at 10 degrees (5.7 mm long) unless Arc is asked for
    the lead-in, then by an arc of the lead's length (3 mm) tangent to the line; out by a ramp when Arc is off."""
    from gcodeproducer.core.cam.four_axis.operations.leads import RotaryLeads

    line = np.column_stack([np.linspace(0, 40, 81), np.zeros(81), np.full(81, 10.0), np.zeros(81)])
    ramp = RotaryLeads(3.0, (10, 10), 0.1).lead_in(line, 11.0)
    assert ramp[0, 0] == pytest.approx(1.0 / math.tan(math.radians(10)), abs=0.01)
    assert np.allclose(ramp[:, 2], 10.0 + ramp[:, 0] * math.tan(math.radians(10)), atol=1e-6)
    arc = RotaryLeads(3.0, (10, 10), 0.1, (True, True)).lead_in(line, 11.0)
    assert arc[0, 0] == pytest.approx(math.sqrt(9 - 4), abs=1e-6)
    assert np.allclose(arc[:, 2], 10.0 + 3.0 - np.sqrt(9.0 - arc[:, 0] ** 2), atol=1e-6)
    out = RotaryLeads(3.0, (10, 20), 0.1, (False, False)).lead_out(line)
    assert np.allclose(out[:, 2], 10.0 + (40.0 - out[:, 0]) * math.tan(math.radians(20)), atol=1e-6)


def test_a_four_axis_pocket_keeps_the_rods_on_the_axis(libset):
    """A Pocket held at one angle and asked to go down past the axis keeps a holding tab's rod as a three-axis
    Pocket keeps a tab: no move of its cutter comes into the box round the rod below the rod's top."""
    from gcodeproducer.core.cam.four_axis.axis import RotaryAxis
    from gcodeproducer.core.cam.tabs import contact, resolve_tabs
    from gcodeproducer.core.gcode.simulation import simulate

    job = notched_job(libset)
    setup = job.cam_setup
    axis = RotaryAxis.of(setup, job.machine)
    floor = setup.groups[0].operations[0].geometry[0].indices[0]
    setup.tabs = [HoldingTab(floor, [1 / 3, 1 / 3, 1 / 3], width=6.0, direction="+x")]
    setup.groups[0].operations[0].end = Depth("absolute", axis.centre[1] - 4.0)  # below the axis
    rods = resolve_tabs(job.mesh, setup)
    ((lo, hi),) = rods
    assert 20 < lo[0] < 40 and hi[2] == pytest.approx(axis.centre[1] + 3.0)  # (the rod reaches into the notch)
    program(job)
    sim, lines = simulate(job.program), job.program.lines
    cutting = [
        i for i, line in enumerate(lines) if sim.motion_cmd[i] == "G1" and "Notch" in (line.op or "") and sim.moved[i]
    ]
    assert cutting and min(sim.z[i] for i in cutting) < hi[2] - 1.0  # it does go below the rod's top beside it
    radius = 1.5 - 0.01  # (the 3 mm cutter, less G-code rounding)
    into = [
        i
        for i in cutting
        if contact(rods, np.array([sim.px[i], sim.py[i], sim.pz[i]]), np.array([sim.x[i], sim.y[i], sim.z[i]]), radius)
    ]
    assert not into, [lines[i].text for i in into[:5]]
