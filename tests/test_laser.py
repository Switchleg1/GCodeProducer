"""Laser work: the machine, the beam, Profile, Pocket and Contour passes, and the program."""

import math

import numpy as np
import pytest

import gcodeproducer.core.workflows as wf
from gcodeproducer.core.cam import CAMSetup, Reference, ToolGroup
from gcodeproducer.core.geometry.height_map import height_map_mesh
from gcodeproducer.core.geometry.height_map_options import HeightMapOptions
from gcodeproducer.core.jobs.session import build_job, slice_job
from gcodeproducer.core.laser.beam import LaserBeam
from gcodeproducer.core.laser.laser_constants import LASER_TOOL_ID
from gcodeproducer.core.libraries.profile import Profile
from tests.helpers import floor_ref, motion_words, operation, revolved, stepped_part

FLAT = "generic-400-laser"  # no Z axis
WITH_Z = "generic-400-laser-with-z-and-rotary"


def laser_job(libset, mesh, machine=FLAT, values=(), **fields):
    """(job, operation): one laser operation on ``mesh`` in Auto material, on a built-in laser machine (with
    ``values`` changed)."""
    given = dict(kind="profile", side="middle", stepdown=0.5, laser_power=80, laser_feed=1500, laser_passes=2)
    op = operation(**{**given, **fields})
    setup = CAMSetup([ToolGroup(LASER_TOOL_ID, [op])])
    setup.set_mode("laser")
    setup.stock.auto(mesh)
    profile = libset.machines.get(machine)
    profile.values.update(dict(values))
    return build_job("cam", profile, mesh=mesh, cam_setup=setup), op


def burnt(job, log=None):
    """Slice the job: its program as (word dicts of the motion lines, text lines)."""
    slice_job(job, log=log)
    text = list(job.program.iter_text())
    moves = [{"G": move[0], **move[1]} for move in map(motion_words, text) if move is not None]
    return moves, text


def test_a_laser_machine_is_a_machine_of_its_own_workflow_with_the_beam_and_air_settings(libset):
    assert wf.normalize("laser") == wf.LASER and wf.LASER not in wf.ALL and wf.LASER in wf.MACHINE_WORKFLOWS
    machine = libset.machines.get(FLAT)
    assert machine.workflow == wf.LASER and libset.machines.get(WITH_Z).get("work_z") == 50
    names = {p.name: p for p in machine.schema()}
    for name in ("work_x", "work_y", "work_z", "rapid_xy", "rapid_z", "max_feed", "rotary_max_rate", "air_assist"):
        assert name in names
    assert names["laser_diameter"].group == "Laser" and names["laser_focal_angle"].group == "Laser"
    assert "M5" in names["start_gcode"].default and "spindle" not in names["start_gcode"].default
    assert [m.id for m in libset.machines.all(wf.LASER)] == [FLAT, WITH_Z]
    assert FLAT not in [m.id for m in libset.machines.all(wf.CAM)]


def test_the_beam_widens_with_depth_only_without_a_z_axis(libset):
    flat, with_z = LaserBeam(libset.machines.get(FLAT)), LaserBeam(libset.machines.get(WITH_Z))
    assert not flat.has_z and with_z.has_z
    assert flat.diameter(0) == pytest.approx(0.2)
    assert flat.diameter(3) == pytest.approx(0.2 + 2 * 3 * math.tan(math.radians(5)))  # a 10 degree cone
    assert with_z.diameter(3) == pytest.approx(0.2)  # the head follows the depth: in focus
    assert flat.power(50) == 500 and flat.power(80, 0.5) == 400 and flat.power(100) == 1000
    assert flat.tool(1.0).get("diameter") == pytest.approx(flat.diameter(1.0))


def test_laser_work_needs_a_laser_machine_and_a_laser_setup(libset):
    mesh = stepped_part()
    job, _ = laser_job(libset, mesh, geometry=[floor_ref(mesh)])
    with pytest.raises(ValueError, match="needs a laser machine"):
        build_job("cam", libset.machines.get("generic-300-router"), mesh=mesh, cam_setup=job.cam_setup)
    cutter = CAMSetup()
    with pytest.raises(ValueError, match="needs a laser setup"):
        build_job("cam", libset.machines.get(FLAT), mesh=mesh, cam_setup=cutter)
    job.cam_setup.set_mode("cam2")
    assert not job.cam_setup.laser  # laser work is never two-sided
    data = CAMSetup.from_dict({**job.cam_setup.to_dict(), "two_sided": False, "laser": True})
    assert data.laser


def test_a_profile_is_burnt_on_the_edge_pass_after_pass_with_power_feed_and_air(libset):
    mesh = stepped_part()
    job, op = laser_job(libset, mesh, geometry=[floor_ref(mesh)])
    logs = []
    moves, text = burnt(job, logs.append)
    assert not any("Z" in move for move in moves)  # no Z axis: never a Z word
    assert text.count("M8 ;air assist on") == 1 and text.count("M9 ;air assist off") == 1
    assert "M4 S0 ;laser on, no power" in text and text.index("M8 ;air assist on") < text.index(
        "M4 S0 ;laser on, no power"
    )
    assert sum(line.startswith(";Pass ") for line in text) == 2
    cuts = [move for move in moves if move["G"] == "G1"]
    rapids = [move for move in moves if move["G"] == "G0"]
    assert all(move["S"] == 0 for move in rapids if "S" in move) and len(rapids) >= 4  # two rings, two passes
    powers = {move["S"] for move in cuts if "S" in move}
    assert powers == {800.0}  # 80 % of S1000
    assert {move["F"] for move in cuts if "F" in move} == {1500.0}
    # On the edges themselves (side Middle): the rings of the floor at radius 10 and 20, each closed.
    radii = sorted({round(math.hypot(move["X"], move["Y"])) for move in cuts})
    assert radii == [10, 20]
    assert any("laser profile, 2 passes of 0.5 mm at 80 % and 1500 mm/min" in line for line in logs)
    assert job.tools[0].id == LASER_TOOL_ID
    op.laser.air = False
    _, text = burnt(job)
    assert "M8 ;air assist on" not in text


def test_without_a_z_axis_an_offset_profile_moves_out_with_the_beam_as_it_goes_deeper(libset):
    """Outside a 40 mm disc: the beam's edge on the edge, so its middle half its width out. Without Z the beam is
    wider at each pass's depth; with Z the head goes down instead and the path stays where it is."""
    mesh = stepped_part(boss=False)
    rim = Reference("stock_face", [1])

    def radii(machine):
        job, _ = laser_job(libset, mesh, machine, kind="profile", side="outside", geometry=[rim], stepdown=3.0)
        moves, text = burnt(job)
        passes, current = [], None
        for line in text:
            if line.startswith(";Pass "):
                current = []
                passes.append(current)
            move = motion_words(line)
            if current is not None and move is not None and move[0] == "G1":
                current.append(max(abs(move[1]["X"]), abs(move[1]["Y"])))
        return [max(p) for p in passes], [m["Z"] for m in moves if "Z" in m]

    flat, flat_z = radii(FLAT)
    wide = 0.2 + 2 * 3.0 * math.tan(math.radians(5))  # at the 3 mm where the second pass starts
    assert flat_z == [] and flat[1] - flat[0] == pytest.approx((wide - 0.2) / 2, abs=2e-3)
    focused, z = radii(WITH_Z)
    assert focused[1] == pytest.approx(focused[0], abs=1e-6) and z == [0.0, -3.0]  # the focus follows the depth


@pytest.mark.parametrize("strategy, along", [("raster_x", "X"), ("raster_y", "Y")])
def test_a_pocket_is_burnt_in_lines_a_line_distance_apart_back_and_forth(libset, strategy, along):
    mesh = stepped_part()
    job, _ = laser_job(
        libset,
        mesh,
        kind="pocket",
        geometry=[floor_ref(mesh)],
        strategy=strategy,
        laser_line_distance=1.0,
        laser_passes=1,
    )
    moves, _ = burnt(job)
    across = "Y" if along == "X" else "X"
    lines = []
    for a, b in zip(moves, moves[1:]):
        straight = abs(a[across] - b[across]) < 1e-6 and abs(b[along] - a[along]) > 3.0  # (not the rings' chords)
        if a["G"] == "G0" and b["G"] == "G1" and straight:
            lines.append((a[across], b[along] - a[along]))
    places = sorted({round(place, 3) for place, _ in lines})
    assert len(places) > 30 and np.allclose(np.diff(places), 1.0, atol=1e-3)  # a line distance apart
    first = {}
    for place, run in lines:
        first.setdefault(round(place, 3), run)
    signs = [np.sign(first[place]) for place in places]
    assert all(a != b for a, b in zip(signs, signs[1:]))  # back and forth
    assert all(move["S"] == 800 for move in moves if move["G"] == "G1" and "S" in move)


def test_a_pocket_in_wall_contours_and_what_laser_work_refuses(libset):
    mesh = stepped_part()
    floor = [floor_ref(mesh)]
    job, op = laser_job(libset, mesh, kind="pocket", geometry=floor, strategy="wall_parallel", laser_line_distance=0.2)
    moves, _ = burnt(job)
    radii = np.array([math.hypot(m["X"], m["Y"]) for m in moves if m["G"] == "G1"])
    assert radii.min() > 10 and radii.max() < 20 and len(np.unique(np.round(radii, 1))) > 20  # rings between the walls
    # Every ring keeps its corners: all at one power, its moves were once made one chord across the work.
    points = [np.asarray(path.points) for layer in job.layers for path in layer.paths]
    steps = np.concatenate([np.linalg.norm(np.diff(p, axis=0), axis=1) for p in points])
    assert steps.max() < 3.0 and sum(len(p) for p in points) > 2000
    op.laser.line_distance = 1.0
    with pytest.raises(ValueError, match="at most the beam's width apart"):
        slice_job(job)
    op.strategy = "adaptive"
    with pytest.raises(
        ValueError,
        match="Laser 3D work cuts a Pocket by one of: Wall-parallel contours, Raster lines X, Raster lines Y; choose",
    ):
        slice_job(job)
    job, _ = laser_job(libset, mesh, kind="drill", geometry=floor)
    with pytest.raises(ValueError, match="Laser 3D work has Pocket, Profile, Contour; switch the Drill operation off"):
        slice_job(job)
    job, _ = laser_job(libset, mesh, geometry=floor, laser_power=0)
    with pytest.raises(ValueError, match="power must be above 0"):
        slice_job(job)


def ramp_solid():
    """A height map 40 x 20 mm, its top falling from Z0 at X40 to Z-4 at X0 (after Auto material: its top is
    Z0): black on the left is 4 mm deep."""
    mesh = height_map_mesh(np.tile(np.linspace(0.0, 1.0, 41), (21, 1)), HeightMapOptions(width=40, relief=4, base=1))
    mesh.vertices[:, 2] -= 5.0
    return mesh


def contour_job(libset, **fields):
    mesh = ramp_solid()
    given = dict(kind="contour", strategy="raster_x", geometry=[Reference("stock_face", [1])], laser_passes=0)
    job, op = laser_job(libset, mesh, **{**given, "laser_line_distance": 0.5, "laser_power": 100, **fields})
    job.cam_setup.stock.margin = 0.0
    job.cam_setup.stock.auto(mesh)
    return job, op


def test_a_contour_in_one_pass_burns_an_image_its_power_by_the_models_depth(libset):
    """One depth of cut as deep as the relief (4 mm): the power under each move is the share of it the model is
    below the top: none at X40 (the top), all of it at X0."""
    job, _ = contour_job(libset, stepdown=4.0)
    moves, text = burnt(job)
    assert sum(line.startswith(";Pass ") for line in text) == 1
    here, power, samples = None, 0.0, []
    for move in moves:
        if move["G"] == "G1":
            power = move.get("S", power)
            samples.append(((here + move["X"]) / 2, power))
        here = move["X"]
        if move["G"] == "G0":
            power = 0.0
    x, s = np.array(samples).T
    inside = (x > 2) & (x < 38)
    assert np.allclose(s[inside], 1000 * (1 - x[inside] / 40), atol=40)  # darker towards X0, by the depth
    assert s.max() > 900 and len(np.unique(s)) > 20  # many shades
    ys = sorted({round(move["Y"], 3) for move in moves})
    assert np.allclose(np.diff(ys), 0.5, atol=1e-3)  # lines a line distance apart


def test_a_contour_with_a_small_depth_of_cut_burns_the_relief_in_passes(libset):
    """1 mm at a time down a 4 mm ramp: four passes. Pass k burns at full power where the model is below its
    level (X under 40 - 10 k), not at all where the pass before already reached the model, a share between."""
    job, _ = contour_job(libset, stepdown=1.0)
    logs = []
    moves, text = burnt(job, logs.append)
    assert sum(line.startswith(";Pass ") for line in text) == 4
    assert any("laser Contour, 4 passes of 1 mm" in line for line in logs)
    reach = []
    for layer in job.layers:
        xs = np.concatenate([np.asarray(path.points)[:, 0] for path in layer.paths])
        full = [
            np.asarray(path.points)[1:, 0].max()
            for path in layer.paths
            if path.moves.power is not None and (path.moves.power > 0.999).any()
        ]
        reach.append((xs.max(), layer.plan.laser.number, max(full) if full else None))
    for furthest, number, _ in reach:
        assert furthest == pytest.approx(40 - 10 * (number - 1), abs=1.0)  # only where the model is below it
    job.cam_setup.groups[0].operations[0].laser.passes = 2  # at most two passes
    _, text = burnt(job)
    assert sum(line.startswith(";Pass ") for line in text) == 2


def test_a_contour_covers_the_selected_area_or_only_the_model_when_asked(libset):
    """The material goes 5 mm beyond the model all round and its top is selected. Unchecked (the default): the
    lines cross all of it, at full power where no model is under the beam. Only over the model: off there."""
    job, op = contour_job(libset, stepdown=4.0)
    job.cam_setup.stock.margin = 5.0
    job.cam_setup.stock.auto(job.mesh)
    assert not op.laser.model_only
    moves, _ = burnt(job)
    burning = [move for move in moves if move["G"] == "G1"]
    assert min(m["X"] for m in burning) < -4.5 and max(m["X"] for m in burning) > 44.5
    assert min(m["Y"] for m in burning) < -4.5 and max(m["Y"] for m in burning) > 24.5
    here, power, beyond = None, 0.0, []
    for move in moves:
        if move["G"] == "G1":
            power = move.get("S", power)
            if min(here, move["X"]) < -4 or max(here, move["X"]) > 44:  # a move over the margin at an end
                beyond.append(power)
        here = move["X"]
    assert beyond and set(beyond) == {1000.0}
    op.laser.model_only = True
    moves, _ = burnt(job)
    burning = [move for move in moves if move["G"] == "G1"]
    # (To within the surface grid, two line distances: the material goes 5 mm beyond the model all round.)
    assert min(m["X"] for m in burning) > -1.5 and max(m["X"] for m in burning) < 41.5
    assert min(m["Y"] for m in burning) > -1.5 and max(m["Y"] for m in burning) < 21.5


def test_a_program_beyond_the_work_area_is_warned_about_and_feed_is_limited(libset):
    mesh = stepped_part()  # about the origin: X and Y from -20
    job, op = laser_job(libset, mesh, geometry=[floor_ref(mesh)], laser_feed=9000)
    logs = []
    moves, _ = burnt(job, logs.append)
    assert len(job.warnings) == 2 and "beyond the machine's work area (X0 to X400)" in job.warnings[0]
    assert {move["F"] for move in moves if move["G"] == "G1" and "F" in move} == {6000.0}  # the machine's Max feed
    assert any("limited to the machine's Max feed" in line for line in logs)
    mesh.vertices[:, :2] += 100.0
    job, _ = laser_job(libset, mesh, geometry=[floor_ref(mesh)])
    burnt(job)
    assert job.warnings == []


def test_the_laser_machine_can_be_made_in_the_library(libset):
    machine = Profile("machine", "My laser", {"work_z": 30}, workflow="laser")
    assert machine.workflow == wf.LASER and machine.get("laser_on") == "M4" and machine.get("air_off") == "M9"


def turning_job(libset, strategy="along", machine=WITH_Z, **fields):
    """Laser 4D: a 40 mm bar of 10 mm radius with a 2 mm deep, 10 mm long groove round its middle, in a round
    bar of material turning about A."""
    mesh = revolved([(0, 10.0), (15, 10.0), (15.01, 8.0), (25, 8.0), (25.01, 10.0), (40, 10.0)], sides=90)
    mesh.vertices[:, 2] -= 10.0  # its top at Z0, where placing a model for CAM puts it
    given = dict(kind="contour", strategy=strategy, stepdown=1.0, laser_passes=0, laser_line_distance=1.0)
    op = operation(**{**given, "laser_power": 100, "laser_feed": 1200, **fields})
    setup = CAMSetup([ToolGroup(LASER_TOOL_ID, [op])])
    setup.set_mode("laser4", "a")
    setup.stock.shape = "cylinder"
    setup.stock.margin = 0.0
    setup.stock.auto(mesh, "a")
    return build_job("cam", libset.machines.get(machine), mesh=mesh, cam_setup=setup), op


@pytest.mark.parametrize("strategy", ["along", "around"])
def test_laser_4d_burns_round_turning_material_where_the_model_is_below_its_surface(libset, strategy):
    """The groove is 2 mm deep: two passes of 1 mm, each burning only along the groove (X15 to X25), all round."""
    job, _ = turning_job(libset, strategy)
    assert job.cam_setup.laser and job.cam_setup.rotary == "a"
    logs = []
    slice_job(job, log=logs.append)
    text = list(job.program.iter_text())
    assert any(line.startswith(";Laser 4D: A axis along X") for line in text)
    assert sum(line.startswith(";Pass ") for line in text) == 2 and job.program.rotary.letter == "A"
    x = a = power = 0.0
    burning, turned = [], []
    for command, words in filter(None, map(motion_words, text)):
        before = x
        x, a = words.get("X", x), words.get("A", a)
        power = words.get("S", power) if command == "G1" else 0.0
        if command == "G1" and power > 0:
            burning.append(((before + x) / 2, power))
            turned.append(a)
    places = np.array([place for place, _ in burning])
    assert places.min() > 14.0 and places.max() < 26.0  # only the groove
    assert {power for _, power in burning} == {1000.0} or min(p for _, p in burning) > 400
    if strategy == "around":  # a full turn for each line along the groove, always the same way
        assert np.all(np.diff(turned) >= -1e-6) and np.ptp(turned) >= 360 * 8  # (never wound back)
    else:
        assert np.ptp(np.mod(turned, 360)) > 300  # lines all the way round
    focus = [float(word[1:]) for line in text if line.startswith("G0") for word in line.split() if word[0] == "Z"]
    assert {round(z, 3) for z in focus} == {0.0, -1.0}  # the head on the bar's surface, then a depth of cut down
    assert any("laser Contour about A, 2 passes of 1 mm" in line for line in logs)


def test_laser_4d_without_a_z_axis_writes_no_z_and_refuses_what_it_does_not_have(libset):
    job, op = turning_job(libset, machine=FLAT)
    slice_job(job)
    assert not any(" Z" in line for line in job.program.iter_text() if line.startswith(("G0", "G1")))
    op.strategy = "raster_x"
    with pytest.raises(ValueError, match="Laser 4D work cuts a Contour by one of: Raster around A, Raster along X"):
        slice_job(job)
    job, _ = turning_job(libset, kind="pocket", strategy="raster_x", laser_passes=1)
    with pytest.raises(ValueError, match="Laser 4D work has Contour; switch the Pocket operation off"):
        slice_job(job)


def test_preview_draws_each_move_at_the_bottom_of_what_it_burns_coloured_by_its_power(libset):
    """On a machine without Z the program has no Z, yet Preview shows the passes at their depths: a move at full
    power at the pass's depth, a weaker one on the model where that is above it (half a depth of cut up: 50 %),
    and each carries its share of the power for Color by: Laser power."""
    from gcodeproducer.core.gcode.toolpath import build_toolpath

    job, _ = contour_job(libset, stepdown=1.0, laser_passes=2)
    slice_job(job)
    program = job.program
    assert not any(" Z" in line for line in program.iter_text() if line.startswith(("G0", "G1")))
    tp = build_toolpath(program)
    burning = np.flatnonzero(np.isfinite(tp.engagement))
    share, z, x = tp.engagement[burning], tp.p1[burning, 2], (tp.p0[burning, 0] + tp.p1[burning, 0]) / 2
    layer = tp.layer[burning]
    assert set(np.unique(layer)) == {0, 1} and 0.0 <= share.min() < 0.1 and share.max() == pytest.approx(1.0)
    for number in (0, 1):
        level = -(number + 1) * 1.0
        mine = layer == number
        full = mine & (share > 0.999)
        assert full.any() and np.allclose(z[full], level, atol=1e-6)  # at the depth of the pass
        part = mine & (share > 0.05) & (share < 0.95) & (x > 2) & (x < 38)
        assert part.any()
        model = -4.0 * (1 - x[part] / 40)  # the ramp: 4 mm deep at X0, the top at X40
        assert np.allclose(z[part], model, atol=0.15)  # on the model where it is above the pass
        assert np.allclose(share[part], (level + 1.0 - z[part]) / 1.0, atol=1e-6)  # 0.5 mm of a 1 mm pass: 50 %
    assert np.allclose(tp.p0[burning, 2], z)  # each move level, at its own height
    job, _ = laser_job(libset, stepped_part(), kind="pocket", geometry=[floor_ref(stepped_part())], strategy="raster_x")
    slice_job(job)
    tp = build_toolpath(job.program)
    burning = np.isfinite(tp.engagement)
    assert set(np.round(tp.p1[burning, 2], 3)) == {-0.5, -1.0} and np.all(tp.engagement[burning] == 1.0)


def test_the_material_is_shown_burnt_away_pass_by_pass(libset):
    """Preview's material for laser work: the blank, then after the operation the floor burnt down to where the
    passes ended (two of 0.5 mm: 1 mm), untouched beside it; and the material at the playback position after
    the first pass only is 0.5 mm down."""
    mesh = stepped_part()
    job, _ = laser_job(
        libset, mesh, kind="pocket", geometry=[floor_ref(mesh)], strategy="raster_x", laser_line_distance=0.2
    )
    slice_job(job)
    labels = [result.label for result in job.material_results]
    assert labels == ["Initial material", "1.1 Pocket"] and job.material_live is not None
    before, after = job.material_results[0].heights, job.material_results[1].heights
    assert np.all(before == 0.0) and after.min() == pytest.approx(-1.0)
    stock = job.cam_setup.stock
    ny, nx = after.shape
    x = stock.x + (np.arange(nx) + 0.5) * stock.width / nx
    y = stock.y + (np.arange(ny) + 0.5) * stock.depth / ny
    radius = np.hypot(*np.meshgrid(x, y))
    floor = (radius > 11) & (radius < 19)  # the ring between the walls
    assert np.allclose(after[floor], -1.0) and np.all(after[radius < 9] == 0.0) and np.all(after[radius > 21] == 0.0)
    assert len(job.material_results[1].positions) > 0
    live = job.material_live
    first_pass = max(i for i, line in enumerate(job.program.lines) if line.layer == 0)
    live.seek(first_pass, None, None)
    assert live.surface() is not None and live._state.heights.min() == pytest.approx(-0.5)
    job, _ = turning_job(libset)  # turning material: as placed and after each operation, not at the playback
    slice_job(job)
    assert [o.label for o in job.material_results][0] == "Initial material" and job.material_live is None


def test_a_laser_machines_work_is_below_z0_like_cam_work_so_no_plate_is_drawn_over_it(libset):
    """The views draw an opaque plate at Z0 unless the work volume's height is negative (CAM work, below Z0).
    A laser machine without a Z axis has no height at all: it once counted as a plate, which hid the model in
    Prepare and the paths in Preview under the top of the material."""
    from gcodeproducer.core.jobs.placement import bed_rect, fits

    flat, with_z = libset.machines.get(FLAT), libset.machines.get(WITH_Z)
    assert bed_rect(flat, "cam")[4] < 0 and bed_rect(with_z, "cam")[4] == -50
    mesh = stepped_part()  # 10 mm thick, below Z0
    mesh.vertices[:, :2] += 100.0
    assert fits(mesh, bed_rect(flat, "cam"))  # no Z axis: only X and Y are limits
    mesh.vertices[:, 0] += 400.0
    assert not fits(mesh, bed_rect(flat, "cam"))


@pytest.mark.parametrize("strategy", ["raster_x", "wall_parallel"])
def test_a_pocket_stops_at_the_model_its_power_from_the_depth_under_each_move(libset, strategy):
    """A Pocket of the whole top of the material over the ramp (4 mm deep at X0, the top at X40), 1 mm a pass:
    as a CAM Pocket limited by the model, each pass burns only where the model is below the pass above it (X
    under 40 - 10 (k - 1)), at full power where it is below its own level, and never over the model's top."""
    job, _ = contour_job(
        libset, kind="pocket", strategy=strategy, stepdown=1.0, laser_passes=6, laser_line_distance=0.2
    )
    logs = []
    slice_job(job, log=logs.append)
    assert len(job.layers) == 4  # the model is 4 mm deep: the fifth and sixth pass have nothing to burn
    for layer in job.layers:
        number = layer.plan.laser.number
        points = np.vstack([np.asarray(path.points) for path in layer.paths])
        assert points[:, 0].max() == pytest.approx(40 - 10 * (number - 1), abs=1.0)
        full = [np.asarray(p.points)[:-1, 0][p.moves.power > 0.999] for p in layer.paths]  # where full moves start
        full = np.concatenate(
            [np.minimum(f, np.asarray(p.points)[1:, 0][p.moves.power > 0.999]) for f, p in zip(full, layer.paths)]
        )
        if number < 4:  # (the last pass reaches the model's lowest point only at X0)
            assert len(full) and full.max() <= 40 - 10 * number + 1.0
        shares = np.concatenate([path.moves.power for path in layer.paths])
        assert shares.min() < 0.5 and shares.max() > 0.9  # a share where the model is within the pass
    # No move leaves the path it was planned on: wall contours turn corners, which stay corners (moves of the
    # same power were once made one across them: a chord through the finished work).
    longest = max(
        float(np.linalg.norm(np.diff(np.asarray(p.points), axis=0), axis=1).max())
        for layer in job.layers
        for p in layer.paths
    )
    assert longest <= 40.0 + 1e-6
    for layer in job.layers:
        for path in layer.paths:
            points = np.asarray(path.points)
            middle = (points[1:] + points[:-1]) / 2
            bottom = layer.z + (1 - path.moves.power) * layer.height
            model = -4.0 * (1 - np.clip(middle[:, 0], 0, 40) / 40)
            assert np.all(bottom >= model - 0.3)  # never below the model under it
    heights = job.material_results[-1].heights
    stock = job.cam_setup.stock
    x = stock.x + (np.arange(heights.shape[1]) + 0.5) * stock.width / heights.shape[1]
    middle = heights[heights.shape[0] // 2]
    inside = (x > 3) & (x < 37)
    assert np.allclose(middle[inside], -4.0 * (1 - x[inside] / 40), atol=0.35)  # burnt down to the model


def test_a_contour_can_be_burnt_in_a_spiral_from_the_centre(libset):
    """Spiral from the centre: turns a line distance apart from the middle of the area outwards, then a pass
    round its edge, the power from the model under each move as for lines (never below the model)."""
    job, _ = contour_job(libset, strategy="spiral", stepdown=4.0, laser_line_distance=1.0)
    logs = []
    slice_job(job, log=logs.append)
    assert any("Spiral from the centre, 1 mm apart" in line for line in logs)
    (layer,) = job.layers
    first = np.asarray(layer.paths[0].points)
    centre = np.array([20.0, 10.0])
    reach = np.linalg.norm(first - centre, axis=1)
    assert reach[0] < 1.5 and reach.max() > 8.0  # from the middle outwards
    angle = np.unwrap(np.arctan2(*(first - centre).T[::-1]))
    turns = (angle[-1] - angle[0]) / (2 * math.pi)
    assert abs(turns) > 5 and (reach[-1] - reach[0]) / abs(turns) == pytest.approx(1.0, rel=0.15)  # 1 mm a turn
    for path in layer.paths:
        points = np.asarray(path.points)
        assert np.linalg.norm(np.diff(points, axis=0), axis=1).max() < 41.0  # (the edge pass has the long ones)
        middle = (points[1:] + points[:-1]) / 2
        on_model = (middle[:, 0] > 1) & (middle[:, 0] < 39) & (middle[:, 1] > 1) & (middle[:, 1] < 19)
        wanted = 1 - middle[on_model, 0] / 40  # the share of the 4 mm the model is down
        assert np.allclose(path.moves.power[on_model], wanted, atol=0.1)  # (to the 1 mm surface grid on the slope)


def test_a_fine_spiral_is_laid_out_in_coarser_steps_and_not_joined_along_the_edge(libset):
    """Turns 0.1 mm apart: the spiral's own points stay 0.5 mm apart (stepped as finely as its turns it was "too
    many surface samples" over a large area), its power still worked out every 0.1 mm. Each stretch inside the
    area is a path of its own: joined along the edge, the beam would burn the edge again at every turn."""
    from gcodeproducer.core.cam.planner.planning_context import PlanningContext
    from gcodeproducer.core.cam.planner.selection import Selection
    from gcodeproducer.core.cam.topology import cached_topology
    from gcodeproducer.core.laser.operations.contour import LaserContour
    from gcodeproducer.stages.base import StageContext

    job, op = contour_job(libset, strategy="spiral", stepdown=4.0, laser_line_distance=0.1)
    topo = cached_topology(job.mesh, [])
    planning = PlanningContext(job, StageContext(), topo, None, [], False)
    contour = LaserContour(op, Selection.resolve(op, topo, job.cam_setup, False), planning, LaserBeam(job.machine))
    spiral = contour.lines[0]
    steps = np.linalg.norm(np.diff(spiral, axis=0), axis=1)
    assert np.median(steps) == pytest.approx(0.5, abs=0.05) and len(contour.lines) > 50  # many stretches, apart
    paths = contour.paths(0.0, -4.0)
    moves = np.concatenate([np.linalg.norm(np.diff(np.asarray(p.points), axis=0), axis=1) for p in paths[:20]])
    assert np.median(moves) < 0.2  # the power is worked out every line distance along it
    edge = [p for p in paths[:-1] if np.all(np.abs(np.asarray(p.points)[:, 1] - 20.0) < 0.05) and len(p.points) > 30]
    assert not edge  # no stretch runs along the far edge of the area (only the last pass round it does)


def test_laser_4d_shows_the_turning_stock_burnt_away_after_each_operation(libset):
    """As CAM 4D: Preview's operation output is the turning stock as placed and after the Contour, the groove
    burnt down into it (lines 0.25 mm apart: a floor) and the ends of the bar left round; no playback material."""
    job, _ = turning_job(libset, strategy="around", laser_line_distance=0.25)
    slice_job(job)
    outputs = job.material_results
    assert [o.label for o in outputs][0] == "Initial material" and len(outputs) == 2 and job.material_live is None
    axis = job.program.rotary

    def reach(positions, low, high):
        """How far the stock reaches from the axis between ``low`` and ``high`` along it (the median point)."""
        points = np.asarray(positions)
        along = points[:, axis.along]
        keep = (along > low) & (along < high)
        side = np.hypot(points[keep, axis.side] - axis.centre[0], points[keep, 2] - axis.centre[1])
        return float(np.median(side))

    placed, burnt_away = outputs[0].positions, outputs[1].positions
    assert reach(placed, 17, 23) == pytest.approx(10.0, abs=0.3)
    assert reach(burnt_away, 17, 23) < 8.6  # the groove: down to the model at radius 8
    assert reach(burnt_away, 3, 12) > 9.5  # the bar beside it, where the model is at the surface
