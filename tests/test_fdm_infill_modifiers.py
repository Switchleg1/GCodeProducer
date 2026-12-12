"""Infill modifiers: volumes of a model printed solid, empty or at their own density."""

import numpy as np
import pytest

from gcodeproducer.core.fdm.infill_modifier import InfillModifier, vertical_height
from gcodeproducer.core.fdm.plate_model import PlateModel
from gcodeproducer.core.fdm.sequential import object_jobs
from gcodeproducer.core.fdm.support_block import SupportBlock
from gcodeproducer.core.jobs.model_frame import ModelFrame
from gcodeproducer.core.jobs.placement import Placement
from gcodeproducer.core.jobs.session import build_job, load_mesh, place_mesh, slice_job

BOX = (95.0, 95.0, 0.0, 105.0, 105.0, 8.0)  # the middle of a 20 mm cube at (100, 100), lower 8 mm


def _job(libset, cube_stl, modifiers):
    mesh = load_mesh(cube_stl)
    model = PlateModel(cube_stl, mesh, Placement(x=100, y=100), modifiers=modifiers)
    return build_job(
        "fdm",
        libset.machines.get("generic-220-fdm"),
        material=libset["material"].get("pla"),
        nozzle=libset["nozzle"].get("0-4-mm"),
        plate_models=[model],
    )


def _inside(job, z, feature, shrink=0.6):
    """How many lines of ``feature`` at the layer nearest ``z`` have their middle inside the box, and outside."""
    layer = min(job.layers, key=lambda layer: abs(layer.z - z))
    mids = np.array([p.points.mean(axis=0) for p in layer.paths if p.feature == feature]).reshape(-1, 2)
    x0, y0, _, x1, y1, _ = BOX
    inside = (
        (mids[:, 0] > x0 + shrink)
        & (mids[:, 0] < x1 - shrink)
        & (mids[:, 1] > y0 + shrink)
        & (mids[:, 1] < y1 - shrink)
    )
    outside = (mids[:, 0] < x0 - shrink) | (mids[:, 0] > x1 + shrink)
    return int(inside.sum()), int(outside.sum())


def test_a_solid_modifier_fills_its_volume_solid(libset, cube_stl):
    job = _job(libset, cube_stl, [InfillModifier(SupportBlock(*BOX), "rectangle", 100.0)])
    slice_job(job)
    assert _inside(job, 4.0, "solid_infill")[0] >= 15  # 10 mm of 0.4 mm lines
    assert _inside(job, 4.0, "infill")[0] == 0
    assert _inside(job, 4.0, "solid_infill")[1] == 0  # the rest of the layer stays sparse
    assert _inside(job, 12.0, "solid_infill") == (0, 0)  # above the volume


def test_an_empty_modifier_hollows_and_a_density_changes_the_spacing(libset, cube_stl):
    plain = _job(libset, cube_stl, [])
    slice_job(plain)
    empty = _job(libset, cube_stl, [InfillModifier(SupportBlock(*BOX), "circle", 0.0)])
    slice_job(empty)
    dense = _job(libset, cube_stl, [InfillModifier(SupportBlock(*BOX), "rectangle", 60.0)])
    slice_job(dense)
    before = _inside(plain, 4.0, "infill")[0]
    assert before > 0
    hollow, around = _inside(empty, 4.0, "infill", shrink=1.0)
    assert hollow == 0 and around > 0
    assert _inside(dense, 4.0, "infill")[0] > 2 * before
    assert _inside(dense, 12.0, "infill") == _inside(plain, 12.0, "infill")
    assert empty.program is not None and dense.program is not None


def test_a_modifier_is_saved_and_follows_its_model():
    modifier = InfillModifier(SupportBlock(*BOX), "circle", 35.0, "Peg")
    again = InfillModifier.from_dict(modifier.to_dict())
    assert again.to_dict() == modifier.to_dict()
    before = ModelFrame(np.eye(3), np.zeros(3))
    moved = ModelFrame(np.eye(3), np.array([20.0, -5.0, 0.0]))
    modifier.follow(before, moved)
    assert modifier.box.center == pytest.approx((120.0, 95.0))
    modifier.follow(before, before)  # back again: the box it was drawn as
    assert modifier.to_dict()["box"]["x0"] == BOX[0]
    with pytest.raises(ValueError):
        InfillModifier(SupportBlock(*BOX), "triangle")
    assert InfillModifier(SupportBlock(*BOX), density=140).solid


def test_each_model_keeps_its_modifiers(libset, cube_stl):
    mesh = load_mesh(cube_stl)
    peg = InfillModifier(SupportBlock(*BOX))
    models = [
        PlateModel(cube_stl, mesh, Placement(x=100, y=100), modifiers=[peg]),
        PlateModel(cube_stl, mesh, Placement(x=150, y=100)),
    ]
    job = build_job("fdm", libset.machines.get("generic-220-fdm"), plate_models=models)
    place_mesh(job)
    assert job.infill_modifiers == [peg]
    assert [part.infill_modifiers for part in object_jobs(job)] == [[peg], []]


def test_the_height_is_read_where_the_ray_passes_the_footprint():
    assert vertical_height((10, -50, 30), (0, 1, 0), 10, 0) == pytest.approx(30)
    assert vertical_height((0, -50, 50), (0, 0.7071, -0.7071), 0, 0) == pytest.approx(0, abs=1e-6)
    assert vertical_height((0, 0, 50), (0, 0, -1), 0, 0) is None
