"""Retraction: the machine's own, scaled by the material and the nozzle; and the built-in FDM profiles."""

import re

import pytest

from gcodeproducer.core.fdm.retraction import retraction
from gcodeproducer.core.gcode.variables import job_variables
from gcodeproducer.core.jobs.session import build_job, load_mesh, slice_job
from gcodeproducer.core.libraries.profile import Profile


def job(libset, cube_stl, machine="generic-220-fdm", material="pla", nozzle="0-4-mm"):
    return build_job(
        "fdm",
        libset.machines.get(machine),
        material=libset["material"].get(material),
        nozzle=libset["nozzle"].get(nozzle),
        mesh=load_mesh(cube_stl),
        model_path=cube_stl,
    )


def test_the_two_base_machines_differ_only_in_how_they_retract(libset):
    direct = libset.machines.get("generic-220-fdm").resolved()
    bowden = libset.machines.get("generic-220-fdm-bowden").resolved()
    assert (direct["retract_length"], direct["retract_speed"]) == (0.3, 20)  # short and slow
    assert (bowden["retract_length"], bowden["retract_speed"]) == (1.5, 45)  # longer and fast
    different = {key for key in direct if direct[key] != bowden[key]}
    assert different == {"retract_length", "retract_speed"}
    assert libset.machines.get("generic-220-fdm").name == "Generic 220 FDM direct drive"


@pytest.mark.parametrize(
    "machine, material, nozzle, length, speed",
    [
        ("generic-220-fdm", "pla", "0-4-mm", 0.3, 20),  # the machine's own
        ("generic-220-fdm-bowden", "pla", "0-4-mm", 1.5, 45),
        ("generic-220-fdm", "tpu-95a", "0-4-mm", 0.6, 12),  # soft: twice as far, slower
        ("generic-220-fdm-bowden", "tpe-85a", "0-4-mm", 3.75, 22.5),
        ("generic-220-fdm", "pla", "1-0-mm", 0.48, 20),  # a wide nozzle: more
        ("generic-220-fdm", "pla", "0-2-mm", 0.18, 20),  # a fine one: less
        ("generic-220-fdm-bowden", "tpu-95a", "1-0-mm", 1.5 * 2.0 * 1.6, 27),  # all three together
        ("generic-220-fdm", "petg", "0-6-mm", 0.3 * 1.25 * 1.2, 20),
    ],
)
def test_retraction_is_the_machines_scaled_by_material_and_nozzle(
    libset, cube_stl, machine, material, nozzle, length, speed
):
    made = job(libset, cube_stl, machine, material, nozzle)
    assert retraction(made) == pytest.approx((length, speed))
    variables = job_variables(made)
    assert (variables["retract_length"], variables["retract_speed"]) == pytest.approx((length, speed))


def test_the_program_retracts_by_the_scaled_length_at_the_scaled_speed(libset, cube_stl):
    def retracts(machine, material):
        made = job(libset, cube_stl, machine, material)
        text = slice_job(made).program.to_text()
        found = {(float(e), float(f)) for f, e in re.findall(r"^G1 F([0-9.]+) E-([0-9.]+) ;retract", text, re.M)}
        assert found, "the cube should retract at least once"
        return found

    assert retracts("generic-220-fdm", "pla") == {(0.3, 1200.0)}
    assert retracts("generic-220-fdm-bowden", "pla") == {(1.5, 2700.0)}
    assert retracts("generic-220-fdm-bowden", "tpu-95a") == {(3.0, 1620.0)}


def test_a_modifier_of_zero_switches_retraction_off_and_old_values_are_not_read(libset, cube_stl):
    material = Profile("material", "No retract", values={"retract_length_modifier": 0})
    made = build_job(
        "fdm", libset.machines.get("generic-220-fdm"), material=material, nozzle=libset["nozzle"].get("0-4-mm")
    )
    assert retraction(made)[0] == 0
    # A material saved before 0.3.7 carried its own length: it is ignored, the machine's is used.
    old = Profile("material", "Old PETG", values={"retract_length": 4.5, "retract_speed": 60})
    made = build_job("fdm", libset.machines.get("generic-220-fdm"), material=old, nozzle=libset["nozzle"].get("0-4-mm"))
    assert retraction(made) == pytest.approx((0.3, 20))
    # A machine saved before 0.3.7 has no retraction of its own: 1 mm at 35 mm/s, as materials used to default to.
    bare = Profile("machine", "Older printer", workflow="fdm")
    assert retraction(build_job("fdm", bare, material=libset["material"].get("pla"))) == pytest.approx((1.0, 35))


def test_built_in_materials_and_nozzles(libset):
    materials = {m.name: m.resolved() for m in libset["material"].all()}
    assert {"PLA", "PETG", "ABS", "ASA", "Nylon (PA)", "PC", "HIPS", "PVA", "TPU 95A", "TPE 85A"} <= set(materials)
    assert materials["TPU 95A"]["type"] == "TPU" and materials["TPE 85A"]["type"] == "TPE"
    # Soft filament retracts further and slower than rigid; enclosure plastics ask for a chamber.
    assert materials["TPE 85A"]["retract_length_modifier"] > materials["TPU 95A"]["retract_length_modifier"] > 100
    assert materials["TPE 85A"]["retract_speed_modifier"] < materials["TPU 95A"]["retract_speed_modifier"] < 100
    assert materials["ASA"]["temp_chamber"] > 0 and materials["PLA"]["temp_chamber"] == 0
    assert materials["PC"]["temp_nozzle"] > materials["Nylon (PA)"]["temp_nozzle"] > materials["PLA"]["temp_nozzle"]
    nozzles = [n.resolved() for n in sorted(libset["nozzle"].all(), key=lambda n: n.resolved()["diameter"])]
    assert [n["diameter"] for n in nozzles] == [0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]
    for key in ("max_flow", "retract_length_modifier", "line_width", "max_layer_height"):
        values = [n[key] for n in nozzles]
        assert values == sorted(values) and len(set(values)) == len(values)  # each grows with the bore
    assert [n["max_flow"] for n in nozzles if n["diameter"] in (0.4, 0.6)] == [12, 20]  # as they always were
    assert all(n["min_layer_height"] < n["max_layer_height"] < n["diameter"] for n in nozzles)
