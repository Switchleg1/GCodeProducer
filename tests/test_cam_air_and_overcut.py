"""Global settings, air-cut removal from prior material, overcut into void, conflict/collision colouring."""
import json

import numpy as np
import pytest
from shapely.geometry import box, Point, Polygon

import gcodeproducer.core.settings.preferences as app_settings
from gcodeproducer.core.cam import Depth, Operation, Reference, generate
from gcodeproducer.core.cam.height_stock import HeightStock
from gcodeproducer.core.cam.planar_stock import PlanarStock
from gcodeproducer.core.cam.paths import overcut_region, part_section
from gcodeproducer.core.jobs.cut_condition import CutCondition
from gcodeproducer.core.jobs.job import Job
from gcodeproducer.core.jobs.layer import Layer
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.libraries.profile import Profile
from gcodeproducer.core.cam.stock import Stock
from gcodeproducer.stages.base import StageContext
from gcodeproducer.stages.cam.cam_emit import CAMEmit
from gcodeproducer.stages.cam.cam_emit import CAMEmit, mark_collisions
from tests.test_pocket_bounds import floor_ref, job_for, stepped_part
from tests.test_gui import win, app  # noqa: F401  (GUI fixtures)


class Log:
    def __init__(self):
        self.lines = []

    def __call__(self, text):
        self.lines.append(text)


def ctx_with_log():
    ctx = StageContext()
    log = Log()
    ctx.log = log
    return ctx, log


# ---------------------------------------------------------------- settings
def test_settings_roundtrip_and_validation(tmp_path):
    assert app_settings.load(tmp_path) == app_settings.DEFAULTS
    app_settings.save({"stock_resolution": 0.001, "skip_air_cuts": 0, "stock_max_cells": "abc", "junk": 1}, tmp_path)
    stored = json.loads((tmp_path / "settings.json").read_text())
    assert "junk" not in stored
    loaded = app_settings.load(tmp_path)
    assert loaded["stock_resolution"] == pytest.approx(0.02)       # clamped to schema minimum
    assert loaded["skip_air_cuts"] is False
    assert loaded["stock_max_cells"] == app_settings.DEFAULTS["stock_max_cells"]
    (tmp_path / "settings.json").write_text("{not json")
    assert app_settings.load(tmp_path) == app_settings.DEFAULTS   # corrupt file never blocks start-up


def test_height_stock_reports_coarsening_by_cell_limit():
    state = HeightStock(Stock(width=100, depth=100, height=5), .1, max_cells=10_000)
    assert state.coarsened and state.resolution >= 1.0 - 1e-9
    fine = HeightStock(Stock(width=10, depth=10, height=5), .1, max_cells=100_000)
    assert not fine.coarsened and fine.resolution == pytest.approx(.1)


# ---------------------------------------------------------------- air cutting
def test_top_within_finds_first_depth_with_material():
    history = PlanarStock(Stock(width=20, depth=20, height=10))
    probe = Point(10, 10).buffer(3)
    assert history.top_within(probe, 0, -10) == 0
    history.remove([Path("cut", np.array([[5., 10.], [15., 10.]]), width=6)], -4, 3)
    assert history.top_within(probe, 0, -10) == pytest.approx(-4)
    assert history.top_within(probe, 0, -3) is None            # entirely removed in that range
    assert history.top_within(Point(2, 2).buffer(.5), 0, -10) == 0   # untouched area


def test_second_operation_starts_below_cleared_material(libset):
    mesh = stepped_part()
    job, first = job_for(mesh, [floor_ref(mesh)], libset)
    first.end = Depth("top", -2)
    second = Operation(kind="pocket", name="deeper", geometry=[floor_ref(mesh)],
                       start=Depth("stock_top"), end=Depth("top", -4), stepdown=1)
    job.cam_setup.groups[0].operations.append(second)
    ctx, log = ctx_with_log()
    generate(job, ctx)
    later = [l for l in job.layers if l.cam_operation == "deeper"]
    assert later and max(l.z for l in later) <= -3 + 1e-9        # no passes in the already-cleared Z0..-2
    assert any("start lowered" in line for line in log.lines)
    job.preferences = {"skip_air_cuts": False}
    generate(job, StageContext())
    later = [l for l in job.layers if l.cam_operation == "deeper"]
    assert max(l.z for l in later) > -2                          # user explicitly keeps air passes


def test_flat_floor_selection_starts_at_material_surface(libset):
    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset)
    op.start = Depth("selection", extreme="max")                 # GUI default for new pockets
    ctx, log = ctx_with_log()
    generate(job, ctx)
    assert any("material surface" in line for line in log.lines)
    assert max(l.z for l in job.layers) > -4 and min(l.z for l in job.layers) == pytest.approx(-4)


def test_two_rims_start_at_highest_selected_edge(libset):
    mesh = stepped_part()
    refs = [Reference("edge", [2*48, 2*48+1]), Reference("edge", [4*48, 4*48+1])]   # Z-4 and Z0 rims
    job, op = job_for(mesh, refs, libset)
    op.start = Depth("selection", extreme="max")
    generate(job, StageContext())
    assert max(l.z for l in job.layers) <= 0 and min(l.z for l in job.layers) == pytest.approx(-4)


# ---------------------------------------------------------------- overcut
def test_overcut_grows_into_void_but_not_into_part():
    region = box(0, 0, 10, 10)
    part = box(10, 0, 20, 10)               # part body touching the pocket's east wall
    grown = overcut_region(region, 2, part)
    assert grown.area == pytest.approx(region.area + 3*20 + 2*2*2*np.pi/4, rel=.05)  # west/north/south + rounded corners
    assert grown.intersection(part).area < 1e-9
    assert grown.covers(Point(-1.5, 5))     # void side
    assert not grown.covers(Point(11, 5))   # part side
    limited = overcut_region(region, 2, part, limit=box(-1, -1, 11, 11))
    assert not limited.covers(Point(-1.5, 5))
    assert overcut_region(region, 0, part).equals(region)


def test_part_section_samples_each_depth_and_adds_clearance():
    mesh = stepped_part()
    boss = part_section(mesh, [-4], 0)      # just above the floor: the boss only
    assert boss.covers(Point(0, 7)) and not boss.covers(Point(0, 15))
    deep = part_section(mesh, [-4, -8], 0)  # union with the full plate section
    assert deep.covers(Point(0, 15))
    assert part_section(mesh, [-4], 1).covers(Point(0, 10.5))   # clearance ring around the boss


@pytest.mark.parametrize("limited", [False, True])
def test_clearing_overcut_only_outward_of_flange(libset, limited):
    mesh = stepped_part()
    ref = floor_ref(mesh)
    mesh.triangles = mesh.triangles[:, ::-1].copy()  # outward normals for a model-limited Pocket's shadow
    job, op = job_for(mesh, [ref], libset)
    op.kind, op.limit_by_model = "pocket", limited
    job.cam_setup.stock.margin = 6
    job.cam_setup.stock.auto(mesh)
    generate(job, StageContext())
    plain = max(np.linalg.norm(p.points, axis=1).max() for p in job.layers[-1].paths)
    inner_plain = min(np.linalg.norm(p.points, axis=1).min() for p in job.layers[-1].paths)
    op.overcut = 3
    ctx, log = ctx_with_log()
    generate(job, ctx)
    grown = max(np.linalg.norm(p.points, axis=1).max() for p in job.layers[-1].paths)
    inner_grown = min(np.linalg.norm(p.points, axis=1).min() for p in job.layers[-1].paths)
    assert grown > plain + 2.5                                   # tool centre moves out past the flange rim
    assert inner_grown == pytest.approx(inner_plain, abs=.03)    # boss (part) side untouched (seam points sit on chords)
    assert any("overcut" in line for line in log.lines)
    op.overcut = -1
    with pytest.raises(ValueError, match="overcut"):
        generate(job, StageContext())


# ---------------------------------------------------------------- highlighting
def test_conflict_segments_become_conflict_feature():
    tool = Profile("tool", "t", values={"feed": 500})
    path = Path("cut", np.array([[0., 0.], [1., 0.], [2., 0.]]),
                cut_conditions=[CutCondition(.5, "cut", "climb"), CutCondition(.5, "cut", "conventional", conflict=True)])
    job = Job("cam", Profile("machine", "m", workflow="cam"), tools=[tool], layers=[Layer(0, -1, 1, paths=[path])])
    job.preferences = {"cam_feed_smoothing": 0}   # keep one line per segment
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    features = [ln.feature for ln in job.program.lines if ln.cmd == "G1" and "X" in ln.params]
    assert features == ["cut", "conflict"]
    job.preferences = {"highlight_conflicts": False, "cam_feed_smoothing": 0}
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    features = [ln.feature for ln in job.program.lines if ln.cmd == "G1" and "X" in ln.params]
    assert features == ["cut", "cut"]


def test_mark_collisions_maps_line_findings_only():
    from gcodeproducer.core.gcode.builder import GCodeBuilder
    b = GCodeBuilder()
    b.set_feature("rapid"); b.command("G0 X1"); b.command("G0 X2")
    prog = b.program()
    n = mark_collisions(prog, ["Line 2: rapid motion contacts CURRENT remaining material.",
                               "Safe Z is at or below the material surface", "Line 99: nothing"])
    assert n == 1 and prog.lines[1].feature == "collision" and prog.lines[0].feature == "rapid"


def test_emitter_recolours_flagged_rapid_as_collision(libset):
    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset)
    generate(job, StageContext())
    machine = job.machine
    machine.values["safe_z"] = 1.0        # above the model but low enough that nothing else breaks
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    collisions = [ln for ln in job.program.lines if ln.feature == "collision"]
    flagged_lines = [w for w in job.warnings if w.startswith("Line ")]
    assert len(collisions) == len({int(w.split()[1][:-1]) for w in flagged_lines})


def test_flute_length_is_checked_against_the_current_material_surface(libset):
    """The first operation cuts 3 mm into fresh stock with 2.5 mm flutes: refused. The second works
    only 1 mm below the floor the first one left: allowed, though it ends 4 mm below the top."""
    mesh = stepped_part()
    job, first = job_for(mesh, [floor_ref(mesh)], libset)
    first.end = Depth("top", -3)
    tool = job.tools[0]
    tool.values["length"] = 2.5
    with pytest.raises(ValueError, match="flute length is 2.5 mm"):
        generate(job, StageContext())
    tool.values["length"] = 3
    second = Operation(kind="pocket", name="finish", geometry=[floor_ref(mesh)],
                       start=Depth("stock_top"), end=Depth("top", -4), stepdown=1)
    job.cam_setup.groups[0].operations.append(second)
    generate(job, StageContext())                        # the second: only 1 mm below Z-3
    assert job.layers


def test_stickout_is_checked_against_the_depth_below_the_top_of_the_stock(libset):
    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset)
    op.end = Depth("top", -3)
    tool = job.tools[0]
    tool.values.update(length=20, stickout=2.5)
    with pytest.raises(ValueError, match="sticks out of the chuck only 2.5 mm"):
        generate(job, StageContext())
    tool.values["stickout"] = 0                           # not set: not checked
    generate(job, StageContext())
    tool.values["stickout"] = 3.5
    generate(job, StageContext())
    assert job.layers


def test_tool_library_flags_a_missing_or_too_short_stickout():
    from gcodeproducer.core.cam.value_overrides import tool_overrides
    assert "Not set" in tool_overrides({"length": 20}, None)["stickout"]
    assert "Shorter than the flute" in tool_overrides({"length": 20, "stickout": 15}, None)["stickout"]
    assert "stickout" not in tool_overrides({"length": 20, "stickout": 30}, None)


@pytest.mark.parametrize("limited", [False, True])
@pytest.mark.parametrize("limit", [0.0, -1.0, 1.0])
@pytest.mark.parametrize("clearance", [0.0, 0.5])
def test_material_limit_places_cutter_edge_relative_to_blank_edge(libset, limited, limit, clearance):
    mesh = stepped_part()
    ref = floor_ref(mesh)
    mesh.triangles = mesh.triangles[:, ::-1].copy()
    job, op = job_for(mesh, [ref], libset)
    op.kind, op.limit_by_model = "pocket", limited
    job.cam_setup.stock.margin = 2
    job.cam_setup.stock.auto(mesh)
    lo, hi = job.cam_setup.stock.bounds
    centre = (lo[:2] + hi[:2]) / 2
    half = (hi[0] - lo[0]) / 2
    op.overcut, op.material_limit, op.stock = 10, limit, clearance
    generate(job, StageContext())
    radius = float(job.tools[0].get("diameter")) / 2
    reach = max(np.abs(p.points - centre).max() for p in job.layers[-1].paths)   # Chebyshev: square blank
    assert reach + radius == pytest.approx(half + limit, abs=.02)   # cutter edge at blank edge + limit
    inner = min(np.linalg.norm(p.points - centre, axis=1).min() for p in job.layers[-1].paths)
    assert inner >= 10 + radius + clearance - .03                   # boss wall still keeps the roughing clearance


def test_material_limit_default_comes_from_global_settings(win):
    win.preferences["default_material_limit"] = -1.5
    win.preferences["default_overcut"] = 2.0
    ed = win.cam_editor
    ed.defaults = win.preferences
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    ed.set_tools(win.libset["tool"].all())
    ed.add_tool()
    form = ed.operation_form
    assert form.labelForField(ed.overcut).text() == "Overcut (mm)"
    for kind in ("pocket", "profile", "contour", "drill"):
        ed.kind.setCurrentIndex(ed.kind.findData(kind))
        ed.add_operation()
        clearing = kind == "pocket"
        assert ed.operation().overcut == (2.0 if clearing else 0.0)
        assert form.isRowVisible(ed.overcut) == clearing
        if clearing:
            assert ed.operation().material_limit == ed.material_limit.value() == -1.5


def test_messages_migration_and_validation(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"warning_dialog": False}))
    prefs = app_settings.load(tmp_path)
    assert prefs["messages"]["cam_warnings"] is False and prefs["messages"]["slice_failed"] is True
    assert set(app_settings.validated({"messages": {"junk": False}})["messages"]) == set(app_settings.MESSAGES)


def test_chuck_may_enter_the_part_where_it_clears_the_material(libset):
    """With a chuck diameter the chuck goes below the top of the stock: fine in a pocket wider than
    the chuck (or with enough stickout), refused where it would meet the pocket's rim, and never
    further than its own stickout below the top (the spindle body)."""
    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset)
    op.end = Depth("top", -3)
    tool = job.tools[0]
    tool.values.update(length=20, stickout=2.)
    emit = lambda: CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    with pytest.raises(ValueError, match="chuck would hit the stock"):        # no chuck size: stock top is the limit
        generate(job, StageContext())
    job.machine.values.update(chuck_diameter=1000., chuck_stickout=20.)       # far wider than the pocket
    generate(job, StageContext())
    with pytest.raises(ValueError, match="the chuck .* would hit the material near X"):
        emit()
    # (Any chuck wider than the cutter meets the pocket's wall on the passes along it.)
    job.machine.values.update(chuck_diameter=2.8)                             # slimmer than the 3 mm cutter
    generate(job, StageContext()); emit()
    assert job.program.lines
    job.machine.values.update(chuck_diameter=1000.)
    tool.values["stickout"] = 3.5                                             # the chuck stays above the stock
    generate(job, StageContext()); emit()
    tool.values["stickout"] = 2.
    job.machine.values.update(chuck_diameter=2.8, chuck_stickout=.5)          # spindle body 2.5 mm above the tip
    with pytest.raises(ValueError, match="spindle body would hit the stock"):
        generate(job, StageContext())
