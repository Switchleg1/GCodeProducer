import json

import numpy as np
import pytest

from gcodeproducer.core import geometry
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.pipeline import SlicePipeline
from gcodeproducer.core.libraries.process_preset import ProcessPreset
from gcodeproducer.core.jobs.layer import Layer
from gcodeproducer.core.jobs.session import build_job, load_mesh, slice_job


def _slice(libset, cube_stl, **skirt):
    pipe = SlicePipeline.default(wf.FDM)
    pipe.step("fdm_skirt_brim").params.update(skirt)
    job = build_job(
        wf.FDM,
        libset.machines.get("generic-220-fdm"),
        material=libset["material"].get("pla"),
        nozzle=libset["nozzle"].get("0-4-mm"),
        mesh=load_mesh(cube_stl),
    )
    return slice_job(job, pipe)


def _skirt_xy(prog, layer=0):
    import gcodeproducer.core.gcode.simulation as sim

    s = sim.simulate(prog)
    m = np.array([ln.layer == layer and ln.feature == "skirt" for ln in prog.lines]) & s.extruding
    return np.stack([s.x[m], s.y[m]], axis=1)


def test_convex_hull_and_outer():
    sq = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
    hole = np.array([[3, 3], [7, 3], [7, 7], [3, 7]], float)
    assert len(geometry.outer_contours([sq, hole])) == 1
    h = geometry.convex_hull(np.concatenate([sq, hole]))
    assert abs(geometry.area(h) - 100) < 1e-6


def test_brim_hugs_part(libset, cube_stl):
    res = _slice(libset, cube_stl, type="brim", brim_width=4.0)
    pts = _skirt_xy(res.program)
    assert len(pts)
    # cube is 20 mm centred on 110,110 -> brim lies within 4 mm (+ half line) of the part
    ext = np.abs(pts - 110).max()
    assert 10 < ext <= 10 + 4.0 + 0.5


def test_skirt_distance_and_height(libset, cube_stl):
    res = _slice(libset, cube_stl, type="skirt", skirt_distance=5.0, skirt_height=3)
    pts = _skirt_xy(res.program)
    assert np.abs(pts - 110).max() == pytest.approx(10 + 5.0 + 0.225, abs=0.05)
    assert len(_skirt_xy(res.program, 2)) and not len(_skirt_xy(res.program, 3))


def test_none_adds_nothing(libset, cube_stl):
    res = _slice(libset, cube_stl, type="none")
    assert not any(ln.feature == "skirt" for ln in res.program.lines)


def test_old_pipeline_upgraded_with_disabled_stage():
    old = {
        "workflow": "fdm",
        "steps": [{"stage": s} for s in ("fdm_slice", "fdm_perimeters", "fdm_infill", "fdm_emit")],
    }
    p = SlicePipeline.from_dict(old).ensure_defaults()
    ids = [s.stage for s in p.steps]
    assert ids == [
        "fdm_slice",
        "fdm_skirt_brim",
        "fdm_support",
        "fdm_perimeters",
        "fdm_top_bottom",
        "fdm_infill",
        "fdm_emit",
    ]
    assert p.step("fdm_support").enabled  # always runs; Model > Support decides
    skirt = p.step("fdm_skirt_brim")  # always on; added as type "none" (no new skirt)
    assert skirt.enabled and skirt.params["type"] == "none"
    assert p.step("fdm_slice").enabled


def test_process_import_export(tmp_path):
    pre = ProcessPreset("Mine", wf.FDM)
    pre.pipeline["steps"][0]["params"] = {"layer_height": 0.28}
    f = tmp_path / "mine.json"
    pre.export_file(str(f))
    back = ProcessPreset.import_file(str(f))
    assert back.name == "Mine" and back.slice_pipeline().step("fdm_slice").params["layer_height"] == 0.28
    # a bare pipeline file is accepted too
    g = tmp_path / "bare.json"
    g.write_text(json.dumps(SlicePipeline.default(wf.CAM).to_dict()))
    assert ProcessPreset.import_file(str(g)).workflow == wf.CAM


def test_disabled_skirt_stage_becomes_type_none():
    from gcodeproducer.stages.fdm.fdm_skirt_brim import FDMSkirtBrim

    assert not FDMSkirtBrim.optional  # no 'Enabled' switch: Type = None turns it off
    old = {
        "workflow": "fdm",
        "steps": [{"stage": "fdm_skirt_brim", "enabled": False, "params": {"type": "brim", "brim_width": 7}}],
    }
    step = SlicePipeline.from_dict(old).step("fdm_skirt_brim")
    assert step.enabled and step.params["type"] == "none" and step.params["brim_width"] == 7


def test_brim_round_a_toothed_outline_is_nested_loops_that_never_cross():
    """A gear's teeth are closer together than the brim is wide: each brim loop is the true offset
    of the whole outline (simple, nested, a line width apart, the innermost touching the part),
    not rings that cross each other where corners moved along their bisectors."""
    import math
    from types import SimpleNamespace
    from shapely.geometry import LinearRing, Polygon
    from gcodeproducer.stages.fdm.fdm_skirt_brim import FDMSkirtBrim

    t = np.linspace(0, 2 * math.pi, 1200, endpoint=False)
    r = 60 + 2.5 * np.sign(np.sin(70 * t))
    gear = np.column_stack((150 + r * np.cos(t), 150 + r * np.sin(t)))
    hole = np.column_stack((150 + 10 * np.cos(t[::10]), 150 + 10 * np.sin(t[::10])))
    layer = Layer(0, 0.2, 0.2, outline=[gear, hole], contours=[gear, hole])
    job = SimpleNamespace(layers=[layer], line_width=0.6)
    FDMSkirtBrim().run(
        job,
        dict(
            type="brim", line_width=0.6, brim_width=5.0, brim_gap=0.0, skirt_distance=3.0, skirt_loops=1, skirt_height=1
        ),
        None,
    )
    loops = [np.asarray(p.points, float) for p in layer.paths]
    assert len(loops) == 9 and all(p.feature == "skirt" and p.closed for p in layer.paths)
    part = Polygon(gear)
    previous = None
    for k, loop in enumerate(reversed(loops)):  # innermost first
        ring = LinearRing(loop)
        assert ring.is_simple  # never crosses itself
        assert Polygon(loop).contains(part.buffer(-1e-6))  # round the whole part, outside it
        from shapely import distance, points

        gaps = distance(part.exterior, points(loop))
        assert gaps.min() == pytest.approx(0.3 + 0.6 * k, abs=0.03) and gaps.max() == pytest.approx(
            0.3 + 0.6 * k, abs=0.03
        )
        if previous is not None:
            assert Polygon(loop).contains(Polygon(previous))  # nested
        previous = loop
    assert not any(Polygon(loop).within(Polygon(hole)) for loop in loops)  # holes are not brimmed


def _supported(libset, tmp_path, boxes, placement=None, **adhesion):
    """Slice ``boxes`` with build-plate support and the given skirt / brim settings: the job."""
    from gcodeproducer.core.fdm.model_support import ModelSupport
    from tests.helpers import write_boxes

    pipe = SlicePipeline.default(wf.FDM)
    pipe.step("fdm_skirt_brim").params.update(adhesion)
    job = build_job(
        wf.FDM,
        libset.machines.get("generic-220-fdm"),
        material=libset["material"].get("pla"),
        nozzle=libset["nozzle"].get("0-4-mm"),
        mesh=load_mesh(str(write_boxes(tmp_path / "part.stl", boxes))),
        placement=placement,
        support=ModelSupport(mode="buildplate"),
    )
    job.summary = slice_job(job, pipe)
    return job


def _beads(layer, prefix):
    """The area the layer's paths of features starting with ``prefix`` lay down, each as wide as its line."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union

    shapes = []
    for path in layer.paths:
        if path.feature.startswith(prefix):
            points = np.asarray(path.points, float)[:, :2]
            points = np.vstack([points, points[:1]]) if path.closed else points
            shapes.append(LineString(points).buffer(path.width / 2, cap_style="flat"))
    return unary_union(shapes), shapes


T_ON_A_PILLAR = [(10, 10, 0, 20, 20, 15), (0, 0, 15, 30, 30, 18)]  # support all round the pillar, out to the plate
SHELF_ON_A_WALL = [(0, 0, 0, 10, 30, 20), (10, 0, 15, 30, 30, 18)]  # support on one side of the wall only


@pytest.mark.parametrize("kind", ["skirt", "brim", "both"])
def test_skirt_and_brim_go_round_the_support_not_through_it(libset, tmp_path, kind):
    """Support is printed out to the plate's edge, well beyond the pillar the skirt and brim used to be laid
    round: neither is now laid where support is printed, on any layer the skirt is printed on."""
    job = _supported(libset, tmp_path, T_ON_A_PILLAR, type=kind, skirt_height=3, skirt_distance=3.0, brim_width=4.0)
    for layer in job.layers[: 1 if kind == "brim" else 3]:  # (a brim is on the first layer only)
        support, _ = _beads(layer, "support")
        adhesion, _ = _beads(layer, "skirt")
        assert support.area > 100 and adhesion.area > 10
        assert adhesion.intersection(support).area < 0.01
        # (round the support: outside it everywhere)
        assert adhesion.bounds[0] < support.bounds[0] and adhesion.bounds[2] > support.bounds[2]
    assert [step.stage for step in job.summary.steps][1:3] == ["fdm_support", "fdm_skirt_brim"]


def test_a_brim_beside_one_sided_support_hugs_the_free_walls_and_lays_no_line_in_the_gap(libset, tmp_path):
    """Support stands 0.8 mm from one side of a wall: the brim goes round wall and support as one shape. It still
    touches the wall where it is free, lays nothing on the support, and no two of its lines share the gap between
    wall and support (they would overlap there)."""
    from shapely.geometry import box

    job = _supported(libset, tmp_path, SHELF_ON_A_WALL, type="brim", brim_width=3.0, brim_gap=0.0)
    first = job.layers[0]
    support, _ = _beads(first, "support")
    brim, lines = _beads(first, "skirt")
    assert brim.intersection(support).area < 0.01
    lo = np.asarray(job.mesh.bounds[0], float)
    wall = box(lo[0], lo[1], lo[0] + 10, lo[1] + 30)
    assert brim.distance(wall) < 0.02  # hugs the wall (brim gap 0)
    gap = box(lo[0] + 10, lo[1] + 2, support.bounds[0], lo[1] + 28)  # between the wall and the support
    assert gap.area > 10 and brim.intersection(gap).area < 0.01
    # its own loops do not overlap one another (each is laid beside the last)
    assert sum(line.area for line in lines) - brim.area < 0.02 * brim.area


def test_a_lifted_model_on_support_gets_its_brim_round_the_support(libset, tmp_path):
    """A model lifted off the bed with support under it has something on the bed to hold down: the support.
    Before, the stage said "no brim (the model does not touch the bed)"."""
    from gcodeproducer.core.jobs.placement import Placement

    job = _supported(libset, tmp_path, [(0, 0, 0, 20, 20, 5)], Placement(z=3.0), type="brim", brim_width=2.0)
    first = job.layers[0]
    support, _ = _beads(first, "support")
    brim, _ = _beads(first, "skirt")
    assert support.area > 50 and brim.area > 10 and brim.intersection(support).area < 0.01
    assert brim.bounds[0] < support.bounds[0] and brim.bounds[3] > support.bounds[3]


def test_a_stage_runs_after_the_stages_it_names_wherever_the_process_lists_it():
    """Saved processes list Skirt / brim before Support; it runs after it all the same (SliceStage.after). The
    other stages keep the order they are listed in."""
    listed = [step.stage for step in SlicePipeline.default(wf.FDM).steps]
    assert listed.index("fdm_skirt_brim") < listed.index("fdm_support")
    ran = [step.stage for step in SlicePipeline.run_order(SlicePipeline.default(wf.FDM).steps)]
    assert ran == [
        "fdm_slice",
        "fdm_support",
        "fdm_skirt_brim",
        "fdm_perimeters",
        "fdm_top_bottom",
        "fdm_infill",
        "fdm_emit",
    ]
    pipe = SlicePipeline.default(wf.FDM)
    pipe.steps = [step for step in pipe.steps if step.stage != "fdm_support"]  # without it: as listed
    assert [s.stage for s in SlicePipeline.run_order(pipe.steps)] == [s.stage for s in pipe.steps]
