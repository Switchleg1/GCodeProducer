"""The relief part of examples/ plans to the recorded figures (tools/check_example_part.py)."""

import json

from tools import check_example_part


def test_the_example_model_is_the_one_the_script_makes(tmp_path):
    made = tmp_path / "relief-part.stl"
    check_example_part.write_model(made)
    assert made.read_bytes() == check_example_part.MODEL.read_bytes()


def test_the_relief_part_plans_as_recorded():
    expected = json.loads(check_example_part.EXPECTED.read_text(encoding="utf8"))
    assert check_example_part.run() == expected
    assert expected["complete"] and expected["deepest_cut_mm"] <= 1.0
