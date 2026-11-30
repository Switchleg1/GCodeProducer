"""The relief part of examples/ plans to the recorded figures (tools/check_example_part.py)."""

import json

import numpy as np
import pytest

from tools import check_example_part


def test_the_example_model_is_the_one_the_script_makes(tmp_path):
    made = tmp_path / "relief-part.stl"
    check_example_part.write_model(made)
    assert made.read_bytes() == check_example_part.MODEL.read_bytes()


@pytest.mark.timeout(1200)  # a 159,000-line program planned and replayed: two minutes alone, more beside other work
def test_the_relief_part_plans_as_recorded():
    expected = json.loads(check_example_part.EXPECTED.read_text(encoding="utf8"))
    assert check_example_part.run() == expected
    assert expected["complete"]
    # The model is really there to stop at: its top faces look up, its top is left standing, nothing is cut into it.
    assert expected["model_faces_looking_up"] > 0 and expected["highest_material_mm"] == 0.0
    assert expected["material_cut_below_the_model_mm"] == 0.0


def test_the_example_model_is_a_closed_solid_with_its_top_up():
    from gcodeproducer.core.cam.model_shadow import ModelShadow
    from gcodeproducer.core.jobs.session import load_mesh

    mesh = load_mesh(str(check_example_part.MODEL))
    edges = np.concatenate([mesh.triangles[:, [0, 1]], mesh.triangles[:, [1, 2]], mesh.triangles[:, [2, 0]]])
    seen = set(map(tuple, edges.tolist()))
    assert len(seen) == len(edges) and all((b, a) in seen for a, b in seen)  # closed, wound one way throughout
    shadow = ModelShadow(mesh)
    assert shadow.high.max() == 0.0  # faces looking up reach the top (inside-out, they would all be the bottom)
    assert 0 < shadow.at(-2.0).area < shadow.at(-6.0).area < shadow.at(-8.0).area == pytest.approx(1200, rel=1e-4)
