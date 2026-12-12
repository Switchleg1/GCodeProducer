"""Process speeds capped by machine limits; temperatures capped; chamber control."""

import math

import pytest

import gcodeproducer.core.workflows as wf
from gcodeproducer.core.pipeline import SlicePipeline
from gcodeproducer.core.libraries.profile import Profile
from gcodeproducer.core.jobs.session import build_job, load_mesh, slice_job


def _run(libset, cube_stl, machine=None, material=None, nozzle=None, **speeds):
    machine = machine or libset.machines.get("generic-220-fdm")
    pipe = SlicePipeline.default(wf.FDM)
    pipe.step("fdm_emit").params.update(speeds)
    job = build_job(
        wf.FDM,
        machine,
        material=material or libset["material"].get("pla"),
        nozzle=nozzle or libset["nozzle"].get("0-4-mm"),
        mesh=load_mesh(cube_stl),
    )
    logs = []
    res = slice_job(job, pipe, log=logs.append)
    return res.program, "\n".join(logs)


def _feeds(prog, feature, layer_min=1):
    return {
        ln.params["F"]
        for ln in prog.lines
        if ln.feature == feature
        and ln.layer >= layer_min
        and ln.cmd == "G1"
        and "F" in ln.params
        and ("X" in ln.params or "Y" in ln.params)
    }


def _machine(**values):
    base = {"bed_x": 220, "bed_y": 220, "height": 250}
    return Profile("machine", "test", workflow="fdm", values={**base, **values})


def test_process_speeds_are_used(libset, cube_stl):
    """A feature's speed is its percentage of the Print speed; travel has a speed of its own."""
    prog, _ = _run(
        libset,
        cube_stl,
        print_speed=50,
        outer_wall_speed_percent=50,
        inner_wall_speed_percent=80,
        infill_speed_percent=140,
        travel_speed=120,
        first_layer_speed_percent=30,
    )
    assert _feeds(prog, "outer_perimeter") == {25 * 60}
    assert _feeds(prog, "inner_perimeter") == {40 * 60}
    assert _feeds(prog, "infill") == {70 * 60}
    assert {ln.params["F"] for ln in prog.lines if ln.cmd == "G0" and "F" in ln.params} == {120 * 60}
    first = {
        ln.params["F"]
        for ln in prog.lines
        if ln.layer == 0 and ln.cmd == "G1" and "F" in ln.params and "X" in ln.params and ln.feature != "skirt"
    }
    assert first == {15 * 60}
    # The Print speed moves every feature with it (and features without a setting print at it).
    faster, _ = _run(libset, cube_stl, print_speed=100, outer_wall_speed_percent=50, infill_speed_percent=140)
    assert _feeds(faster, "outer_perimeter") == {50 * 60} and _feeds(faster, "infill") == {140 * 60}


def test_the_default_percentages_give_the_speeds_each_feature_had_as_its_own_setting():
    from gcodeproducer.stages.fdm.fdm_emit import FDMEmit

    params = FDMEmit.resolve({})
    speeds = {f: FDMEmit.speed(params, f) for f in ("outer_perimeter", "inner_perimeter", "infill", "solid_infill")}
    assert speeds == {"outer_perimeter": 30, "inner_perimeter": 45, "infill": 60, "solid_infill": 40}
    more = {f: FDMEmit.speed(params, f) for f in ("top_infill", "support", "support_interface", "skirt", "gap_fill")}
    assert more == {"top_infill": 30, "support": 50, "support_interface": 35, "skirt": 30, "gap_fill": 30}
    assert FDMEmit.speed(params, "bridge") == 50  # no setting of its own: the Print speed
    groups = [p.group for p in FDMEmit.params if p.name in ("print_speed", "travel_speed", "acceleration")]
    assert groups == ["Speeds"] * 3 and [p.name for p in FDMEmit.params[:3]] == [
        "print_speed",
        "travel_speed",
        "acceleration",
    ]
    assert all(p.unit == "%" and p.share_of == "print_speed" for p in FDMEmit.params if p.name.endswith("_percent"))


def test_a_process_saved_with_speeds_in_mm_per_s_is_reported_not_misread():
    """Before 0.3.55 each feature had its own speed in mm/s. Those are not read as percentages: the process says
    which settings it left out, and they start at the default percentages."""
    from gcodeproducer.core.pipeline import SlicePipeline
    from gcodeproducer.stages.fdm.fdm_emit import FDMEmit

    pipe = SlicePipeline.default("fdm")
    assert pipe.left_out() == []
    pipe.step("fdm_emit").params.update(outer_wall_speed=25, infill_speed=70, print_speed=60)
    (note,) = pipe.left_out()
    assert "Speed & travel" in note and "outer_wall_speed, infill_speed" in note and "print_speed" not in note
    params = FDMEmit.resolve(pipe.step("fdm_emit").params)
    assert params["outer_wall_speed_percent"] == 60 and "outer_wall_speed" not in params and params["print_speed"] == 60


def test_machine_max_speed_caps(libset, cube_stl):
    prog, log = _run(
        libset,
        cube_stl,
        machine=_machine(max_print_speed=50, max_travel_speed=100),
        print_speed=40,
        infill_speed_percent=300,
        outer_wall_speed_percent=75,
        travel_speed=250,
    )
    assert _feeds(prog, "infill") == {50 * 60}  # capped
    assert _feeds(prog, "outer_perimeter") == {30 * 60}  # under the limit: unchanged
    assert {ln.params["F"] for ln in prog.lines if ln.cmd == "G0" and "F" in ln.params} == {100 * 60}
    assert "infill 120 \u2192 50 mm/s (machine max print speed)" in log
    assert "travel 250 \u2192 100 mm/s" in log


@pytest.mark.parametrize("travel, limit", [(120, 4.5), (5, 12)])
def test_z_travels_never_inherit_the_previous_feed(libset, cube_stl, travel, limit):
    """Layer changes, both halves of Z-hop and the default end lift use the capped vertical speed only."""
    from gcodeproducer.core.gcode.simulation import simulate

    machine = _machine(max_travel_speed_z=limit, retract_speed=35)
    material = Profile("material", "Hops", values={"zhop": 0.6})
    prog, _ = _run(libset, cube_stl, machine=machine, material=material, travel_speed=travel)
    sim = simulate(prog)
    vertical = [i for i, line in enumerate(prog.lines) if sim.motion[i] and "Z" in line.params]
    assert any(sim.z[i] < sim.pz[i] for i in vertical)  # down after a hop
    assert sim.z[vertical[-1]] - sim.pz[vertical[-1]] == pytest.approx(10)
    assert set(sim.feed[vertical]) == {60 * min(travel, limit)}
    assert {sim.feed[i] for i, line in enumerate(prog.lines) if line.cmd == "G0" and sim.dist_xy[i]} == {60 * travel}
    assert set(sim.feed[sim.retracting]) == {35 * 60}
    assert _feeds(prog, "outer_perimeter") == {30 * 60}


def test_volumetric_flow_caps(libset, cube_stl):
    nozzle = Profile("nozzle", "slow", values={"diameter": 0.4, "line_width": 0.45, "max_flow": 5.0})
    prog, log = _run(libset, cube_stl, nozzle=nozzle, infill_speed_percent=200, outer_wall_speed_percent=40)
    (f,) = _feeds(prog, "infill")
    # 0.45 x 0.2 bead (rounded sides) ~ 0.0814 mm2 -> 5 mm3/s / 0.0814 ~ 61 mm/s
    bead = (0.45 - 0.2) * 0.2 + math.pi * 0.1**2
    assert f / 60 == pytest.approx(5.0 / bead, rel=0.02)
    assert _feeds(prog, "outer_perimeter") == {20 * 60}
    assert "max flow 5 mm\u00b3/s" in log
    # a machine flow limit lower than the nozzle's wins
    prog, _ = _run(libset, cube_stl, machine=_machine(max_flow=3.0), nozzle=nozzle, infill_speed_percent=200)
    (f,) = _feeds(prog, "infill")
    assert f / 60 == pytest.approx(3.0 / bead, rel=0.02)


def test_acceleration_capped(libset, cube_stl):
    prog, _ = _run(libset, cube_stl, machine=_machine(max_acceleration=2000), acceleration=8000)
    assert "M204 S2000" in prog.to_text()
    prog, _ = _run(libset, cube_stl, acceleration=0)
    assert "M204" not in prog.to_text()


def test_temperatures_capped_and_layer_switch(libset, cube_stl):
    hot = Profile(
        "material", "hot", values={"temp_nozzle": 300, "temp_nozzle_first": 310, "temp_bed": 120, "temp_bed_first": 125}
    )
    prog, log = _run(libset, cube_stl, machine=_machine(max_nozzle_temp=280, max_bed_temp=100), material=hot)
    text = prog.to_text()
    assert "M104 S280" in text and "M109 S280" in text and "M190 S100" in text
    assert "S310" not in text and "S300" not in text and "S125" not in text
    assert "temperature capped: nozzle 300 \u2192 280" in log
    # after layer 1 the normal temperatures are set (here: first-layer temps differ)
    pla = libset["material"].get("pla")  # 210 first layer -> 205
    prog, _ = _run(libset, cube_stl, material=pla)
    layer1 = [ln.text for ln in prog.lines if ln.layer == 1 and ln.cmd == "M104"]
    assert layer1 and "S205" in layer1[0]


def test_chamber(libset, cube_stl):
    abs_ = libset["material"].get("abs")
    assert abs_.get("temp_chamber") == 45
    # no heated chamber: ignored with a note
    prog, log = _run(libset, cube_stl, material=abs_)
    assert "M141" not in prog.to_text() and "no heated chamber" in log
    # heated chamber: set at the start (capped), off at the end; wait only if asked
    m = _machine(heated_chamber=True, max_chamber_temp=40)
    prog, log = _run(libset, cube_stl, machine=m, material=abs_)
    text = prog.to_text()
    assert text.index("M141 S40") < text.index("M190")  # chamber first
    end = text[text.rindex(";LAYER:") :]
    assert "M191" not in text and "M141 S0" in end  # chamber off in the end G-code
    m = _machine(heated_chamber=True, max_chamber_temp=60, wait_for_chamber=True)
    prog, _ = _run(libset, cube_stl, machine=m, material=abs_)
    assert "M141 S45" in prog.to_text() and "M191 S45" in prog.to_text()


def test_old_machine_profile_with_speeds_still_loads(tmp_path):
    from gcodeproducer.core.libraries.library_set import LibrarySet
    import json

    d = tmp_path / "machines"
    d.mkdir()
    (d / "old.json").write_text(
        json.dumps(
            {
                "kind": "machine",
                "id": "old",
                "name": "Old",
                "workflow": "fdm",
                "values": {"bed_x": 200, "print_speed": 60, "travel_speed": 150, "acceleration": 2000, "z_speed": 10},
            }
        )
    )
    ls = LibrarySet(tmp_path).load()
    m = ls.machines.get("old")
    r = m.resolved()
    assert r["bed_x"] == 200 and r["max_print_speed"] == 200 and "print_speed" not in r
