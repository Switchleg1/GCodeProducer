"""4-axis work: the turning axis, the model about it, the Contour that spirals round it, and its program."""

import math

import numpy as np
import pytest

from gcodeproducer.core.cam import CAMSetup, Operation, Stock, ToolGroup
from gcodeproducer.core.cam.planning import generate
from gcodeproducer.core.cam.rotary_axis import RotaryAxis
from gcodeproducer.core.cam.rotary_surface import RotarySurface
from gcodeproducer.core.cam.work_datum import safe_height
from gcodeproducer.core.gcode.gcode_constants import RAPID
from gcodeproducer.core.gcode.toolpath import build_toolpath
from gcodeproducer.core.jobs.session import build_job
from gcodeproducer.stages.base import StageContext
from gcodeproducer.stages.cam.cam_emit import CAMEmit
from tests.helpers import revolved


def wavy(x):
    """Radius of the test part along its axis: 10 mm, 4 mm more and less in waves."""
    return 10 + 4 * np.sin(np.asarray(x, float) / 6)


def turned_job(libset, axis="a", shape="cylinder", machine=(), **fields):
    """A 60 mm wavy part along the turning axis in Auto stock, with one 4-axis Contour by the 3 mm end mill."""
    mesh = revolved([(x, float(wavy(x))) for x in np.linspace(0, 60, 121)], along=0 if axis == "a" else 1)
    tool = libset["tool"].get("3-mm-flat-endmill")
    op = Operation(**{"kind": "contour", "stepdown": 2, "stepover": 40, "cut_direction": "climb", **fields})
    setup = CAMSetup([ToolGroup(tool.id, [op])])
    setup.set_rotary(axis)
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
    setup.set_rotary("a")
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
    setup.set_two_sided(True)
    setup.set_rotary("b")
    assert setup.rotary == "b" and not setup.two_sided
    setup.stock.shape = "cylinder"
    again = CAMSetup.from_dict(setup.to_dict())
    assert again.rotary == "b" and again.stock.shape == "cylinder"
    setup.set_two_sided(True)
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


def brute_drop(surface, radius, ball):
    """The cutter's height over every node, one spoke of model at a time (what RotarySurface.drop must give)."""
    rows, columns = surface.radius.shape
    reach = int(math.ceil(radius / surface.step)) + 1
    out = np.zeros((rows, columns))
    for i in range(rows):
        for c in range(columns):
            best = 0.0
            for j in range(-reach, reach + 1):
                wide2 = radius**2 - (max(abs(j) - 0.5, 0) * surface.step) ** 2
                if not 0 <= i + j < rows or wide2 <= 0:
                    continue
                wide = math.sqrt(wide2)
                for k in range(-(columns // 4), columns // 4 + 1):
                    lean = max(abs(k) - 0.5, 0) * surface.turn
                    spoke, cos, sin = float(surface.radius[i + j, (c + k) % columns]), math.cos(lean), math.sin(lean)
                    if ball:  # highest where the spoke meets the ball: its end, or where it is tangent
                        reached = spoke if sin <= 0 else min(spoke, wide * cos / sin)
                        best = max(best, reached * cos - radius + math.sqrt(max(wide2 - (reached * sin) ** 2, 0)))
                    else:  # the part of the spoke under the flat end
                        best = max(best, (spoke if sin <= 0 else min(spoke, wide / sin)) * cos)
            out[i, c] = best
    return out


@pytest.mark.parametrize("ball", [False, True])
def test_the_cutter_height_over_the_model_is_the_highest_any_spoke_of_it_asks(ball):
    axis = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 12.0, (12.0, 12.0), True)
    surface = RotarySurface(axis, 0, 12, 0.5, 10**7)
    surface.radius[:] = np.random.default_rng(1).uniform(2, 10, surface.radius.shape).astype(np.float32)
    surface.radius[8:11] = 0  # a gap in the model
    assert np.allclose(surface.drop(1.6, ball), brute_drop(surface, 1.6, ball), atol=1e-4)


def test_cutters_over_a_round_bar_and_a_square_one():
    """A flat cutter or a ball rests on a round bar at its radius. Over the flat of a square bar a flat cutter
    is at the flat; turned to a corner it stands on the corner."""
    bar = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 20.0, (8.0, 8.0), True)
    surface = RotarySurface(bar, -3, 23, 0.2, 10**7)
    stock = RotarySurface.of_stock(bar, surface)
    middle = slice(40, 90)
    for ball in (False, True):
        assert np.allclose(stock.drop(1.5, ball)[middle], 8.0, atol=1e-3)
    assert stock.drop(1.5).max() <= 8.0 + 1e-4 and stock.drop(1.5)[0].max() == 0  # nothing beyond the end
    square = RotaryAxis("A", 0, (0.0, 0.0), 0.0, 20.0, (8.0, 8.0), False)
    tip = RotarySurface.of_stock(square, surface).drop(1.5)[60]
    column = lambda degrees: round(math.radians(degrees) / surface.turn) % surface.columns  # noqa: E731
    for flat in (0, 90):  # never below the flat, and no more than a small share of a cell above it
        assert 8.0 - 1e-4 <= tip[column(flat)] < 8.04
    assert tip[column(45)] == pytest.approx(math.hypot(8, 8), abs=0.02)
    # Leaning 20 degrees off the flat, the cutter's edge is what touches: the flat as it rises under that edge.
    lean = math.radians(20)
    true = (8 + 1.5 * math.sin(lean)) / math.cos(lean)
    assert true - 1e-3 <= tip[column(20)] < true + 0.15  # not below it; within a cell (0.2 mm) above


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
    assert job.material_results == [] and not [w for w in job.warnings if w.startswith("Line")]
    # On the part: every cutting move is drawn where the cutter is, wrapped round the axis.
    tp = build_toolpath(job.program)
    rotary = job.program.rotary
    cutting = tp.kind != RAPID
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
    job, op = turned_job(libset)
    program(job)
    axis = RotaryAxis.of(job.cam_setup, job.machine)
    step = job.layers[0].cam_cutting.stepdown
    lows = [layer.z - axis.centre[1] for layer in job.layers]
    assert lows[0] == pytest.approx(axis.swing - step, abs=1e-3)  # the first a depth of cut into the bar
    assert all(a - b == pytest.approx(step, abs=1e-3) for a, b in zip(lows, lows[1:-1]))
    assert lows[-1] == pytest.approx(6.15, abs=0.05)  # the trough, as far as a flat 3 mm cutter gets into it
    spans = [np.ptp(np.asarray(layer.paths[0].points)[:, 0]) for layer in job.layers]
    assert spans[0] == pytest.approx(60) and spans[-1] < 10  # the last only works the trough
    assert all(layer.cam_rotary == axis for layer in job.layers)
    # One unbroken line a pass: down onto the surface, a full-width turn, then a stepover a turn.
    path = job.layers[0].paths[0]
    regimes = [c.regime for c in path.cut_conditions]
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


def test_only_contour_is_planned_for_turning_stock_and_it_needs_stock(libset):
    job, op = turned_job(libset, kind="pocket")
    with pytest.raises(ValueError, match="4-axis work has Contour only so far"):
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
    job, _ = turned_job(libset, machine={"rotary_feed": mode, "rotary_max_rate": 0, "slotting_feed": 50})
    text = program(job)
    first = next(words(line) for line in text if line.startswith("G1") and "A" in line)
    slot = job.layers[0].cam_cutting.feed * 0.5
    assert first == {"A": -360.0, "F": pytest.approx(360 / (2 * math.pi * 15 / slot), rel=1e-3)}
    # The spiral: 60 mm along X in 50 turns at 15 mm radius, at the cutting feed.
    spiral = next(words(line) for line in text if line.startswith("G1") and "X" in line and "A" in line)
    feed = job.layers[0].cam_cutting.feed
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
        text = program(job)
        tp = build_toolpath(job.program)
        axis = job.program.rotary
        turning = [words(line) for line in text if line.startswith("G1") and "A" in line]
        rates.append((max(move["F"] for move in turning), tp.stats["est_time_s"]))
        assert axis.most == job.m("rotary_max_rate")
    assert rates[0][0] > 3700 and rates[1][0] <= 3600 * 1.001  # (F is close to degrees a minute on such moves)
    assert rates[1][1] > rates[0][1]


def test_the_program_says_where_the_axis_is_and_leaves_the_checks_it_cannot_make(libset):
    job, _ = turned_job(libset)
    log = []

    class Listening(StageContext):
        def log(self, message):
            log.append(message)

    generate(job, Listening())
    CAMEmit().run(job, CAMEmit.resolve({}), Listening())
    head = "\n".join(list(job.program.iter_text())[:12])
    assert "4-axis: A axis along X at Y0.000 Z0.000" in head and "swing radius 16.000" in head
    assert any("not checked against the material" in line for line in log)
    assert any("4-axis Contour about A" in line for line in log) and any("turns of A" in line for line in log)
    assert job.program.clone().rotary == job.program.rotary
