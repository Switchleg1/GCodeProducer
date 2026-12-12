"""One model at a time: carriage clearance, ordering, and a single continuous FDM program."""

import numpy as np
import pytest

from gcodeproducer.core.fdm.model_support import ModelSupport
from gcodeproducer.core.fdm.plate_model import PlateModel
from gcodeproducer.core.gcode.simulation import simulate
from gcodeproducer.core.jobs.placement import Placement
from gcodeproducer.core.jobs.session import build_job, load_mesh, slice_job
from gcodeproducer.core.pipeline.slice_pipeline import SlicePipeline
from gcodeproducer.core.runtime.compute import run_slice


def _plate(libset, cube_stl, positions, **dimensions):
    """20 mm cubes on a plate, each at (centre X, centre Y, height), no skirt unless requested."""
    mesh = load_mesh(cube_stl)
    models = [
        PlateModel(cube_stl, mesh, Placement(x=x, y=y, scale_lock=False, scale_z=height * 5))
        for x, y, height in positions
    ]
    machine = libset.machines.get("generic-220-fdm")
    machine.values.update(carriage_left=10, carriage_right=10, carriage_front=10, carriage_back=10, gantry_clearance=25)
    machine.values.update(dimensions)
    job = build_job(
        "fdm",
        machine,
        plate_models=models,
        material=libset["material"].get("pla"),
        nozzle=libset["nozzle"].get("0-4-mm"),
    )
    pipe = SlicePipeline.default("fdm")
    pipe.step("fdm_slice").params.update(print_order="model", layer_height=0.4, first_layer_height=0.2)
    pipe.step("fdm_skirt_brim").params["type"] = "none"
    return job, pipe


def _numbers(prog):
    return [int(line.text.split(":")[1]) for line in prog.lines if line.text.startswith(";MODEL:")]


@pytest.mark.parametrize("relative", [True, False])
def test_model_print_has_one_start_and_end_and_lifts_before_crossing(libset, cube_stl, relative):
    job, pipe = _plate(libset, cube_stl, [(45, 60, 5), (110, 60, 2), (165, 60, 3)], relative_e=relative)
    pipe.step("fdm_skirt_brim").params["type"] = "brim"
    job.machine.values["max_travel_speed_z"] = 6.5
    job.material.values.update(temp_nozzle_first=210, temp_nozzle=200, fan_first_layers=1, fan_speed=100)
    original = [m.placement.to_dict() for m in job.plate_models]
    prog = slice_job(job, pipe).program
    assert _numbers(prog) == [1, 2, 3]  # list order, not shortest first
    assert [m.placement.to_dict() for m in job.plate_models] == original
    assert [line.cmd for line in prog.lines].count("G28") == [line.cmd for line in prog.lines].count("M84") == 1
    assert prog.num_layers == len(job.layers) == len(prog.layer_z)
    assert [l.index for l in job.layers] == list(range(len(job.layers)))
    assert sum(line.cmd == "M106" and line.params.get("S") == 255 for line in prog.lines) == 3
    assert sum(line.cmd == "M104" and line.params.get("S") == 200 for line in prog.lines) == 3
    sim = simulate(prog)
    extrude = sim.extruding & (sim.dist_xy > 0)
    layers = np.array([ln.layer for ln in prog.lines])
    firsts = [i for i, z in enumerate(prog.layer_z) if z == pytest.approx(0.2)]
    assert len(firsts) == 3
    for start, stop, x in zip(firsts, firsts[1:] + [prog.num_layers], (45, 110, 165)):
        printed = extrude & (layers >= start) & (layers < stop)
        assert np.all(np.abs(sim.x[printed] - x) < 17)
        assert np.all(sim.feed[printed & (layers == start)] == 20 * 60)  # first layer speed applies each time
        assert job.layers[start].paths[0].feature == "skirt"
    crossings = np.flatnonzero((np.abs(sim.x - sim.px) > 30) & (layers >= firsts[1]))
    assert len(crossings) == 2
    for i in crossings:
        assert sim.pz[i] == sim.z[i] and sim.z[i] >= 6  # over the tallest completed object, not just the last
        assert sim.de[i] == 0 and sim.motion_cmd[i] == "G0"
        descent = int(np.flatnonzero(sim.moved[i + 1 :])[0]) + i + 1
        assert sim.z[descent] < sim.z[i] and sim.dist_xy[descent] == 0
        lift = int(np.flatnonzero(sim.moved[:i])[-1])
        assert sim.feed[lift] == sim.feed[descent] == 6.5 * 60
        assert sim.feed[i] == 150 * 60
    assert np.all(sim.z[extrude] == np.asarray(prog.layer_z)[layers[extrude]])


@pytest.mark.parametrize(
    "positions, dimensions, expected",
    [
        ([(50, 50, 2), (85, 50, 2)], {"carriage_left": 18}, [2, 1]),
        ([(50, 50, 2), (85, 50, 2)], {"carriage_right": 18}, [1, 2]),
        ([(50, 50, 2), (50, 85, 2)], {"carriage_front": 18}, [2, 1]),
        ([(50, 50, 2), (50, 85, 2)], {"carriage_back": 18}, [1, 2]),
        ([(50, 50, 5), (120, 50, 2)], {"gantry_clearance": 4}, [2, 1]),
        ([(50, 50, 2), (85, 50, 2), (120, 50, 2)], {"carriage_left": 18}, [3, 2, 1]),
        ([(50, 50, 2), (78, 78, 2)], {"carriage_shape": "round", "carriage_radius": 10}, [1, 2]),
    ],
)
def test_automatic_order_uses_the_nozzle_offsets_and_respects_gantry_and_round_corners(
    libset, cube_stl, positions, dimensions, expected
):
    job, pipe = _plate(libset, cube_stl, positions, **dimensions)
    original = list(job.plate_models)
    output = run_slice(job, pipe)
    assert _numbers(output.program) == expected
    assert list(output.model_order) == expected
    assert job.plate_models == original
    assert not output.warnings


@pytest.mark.parametrize(
    "positions, dimensions, reason",
    [
        ([(50, 50, 2), (78, 78, 2)], {}, "carriage"),
        ([(50, 50, 2), (78, 78, 2)], {"carriage_shape": "round", "carriage_radius": 12}, "carriage"),
        ([(50, 50, 4), (120, 50, 4)], {"gantry_clearance": 4}, "gantry"),
        ([(50, 50, 2), (85, 50, 5)], {"carriage_left": 18, "gantry_clearance": 4}, "gantry"),
        ([(50, 50, 2), (120, 50, 2)], {"gantry_clearance": 0}, "measure"),
        ([(50, 50, 2), (120, 50, 2)], {"carriage_right": 0}, "measure"),
        ([(50, 50, 5), (120, 50, 5)], {"height": 5}, "build height"),
    ],
)
def test_no_clear_order_reports_why_and_does_not_emit(libset, cube_stl, positions, dimensions, reason):
    job, pipe = _plate(libset, cube_stl, positions, **dimensions)
    with pytest.raises(ValueError, match=reason):
        slice_job(job, pipe)
    assert job.program is None


def test_check_includes_the_actual_brims_and_support_belongs_to_the_right_object(libset, cube_stl):
    job, pipe = _plate(libset, cube_stl, [(50, 50, 2), (85, 50, 2)])
    pipe.step("fdm_skirt_brim").params.update(type="brim", brim_width=4.0)
    result = run_slice(job, pipe)
    assert result.program is None and "carriage" in result.clearance_error and "brim" in result.clearance_error

    job, pipe = _plate(libset, cube_stl, [(50, 50, 2), (130, 50, 3)])
    job.plate_models[1].placement.z = 2.0
    job.plate_models[1].support = ModelSupport(mode="buildplate")
    prog = slice_job(job, pipe).program
    assert _numbers(prog) == [1, 2]
    support = [p for layer in job.layers for p in layer.paths if p.feature.startswith("support")]
    assert support and all(p.points[:, 0].min() > 110 for p in support)


def test_skirts_can_change_the_order_even_when_the_placed_models_clear(libset, cube_stl):
    job, pipe = _plate(libset, cube_stl, [(50, 50, 2), (85, 50, 2)], carriage_left=12, carriage_right=4)
    pipe.step("fdm_skirt_brim").params.update(type="skirt", skirt_distance=3.0)
    output = run_slice(job, pipe)
    assert output.model_order == (2, 1) and _numbers(output.program) == [2, 1]


def test_print_by_model_has_no_effect_with_one_instance(libset, cube_stl):
    job, pipe = _plate(libset, cube_stl, [(45, 60, 2)], gantry_clearance=0)
    single = slice_job(job, pipe).program.to_text()
    pipe.step("fdm_slice").params["print_order"] = "layer"
    assert slice_job(job, pipe).program.to_text() == single
