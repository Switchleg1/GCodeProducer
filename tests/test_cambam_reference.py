import math
from io import StringIO
from xml.etree import ElementTree

import pytest
from shapely.geometry import LineString, box

from tools.check_cambam_pocket import level_moves, read_pocket, replay
from tools.hsm_contact_replay import distance_percentile, sampled_contact
from tools.hsm_replay_overlay import write_overlay


HEADER = "G21\nG90\nG0 X2 Y2 Z3\nG1 Z-0.5\n"


def test_replay_counts_already_swept_returns_in_order():
    report, residual, rows = replay(box(0, 0, 10, 10), 1.0, -0.5, HEADER + "G1 X8\nG1 X2\nG1 Y8\n", 0.0025)
    assert report["stroke_count"] == 3
    assert report["already_swept_distance_mm"] == 6.0
    assert report["outside_pocket_sweep_mm2"] == 0.0
    assert rows[0]["new_sweep_mm2"] > 12.0
    assert rows[1]["new_sweep_mm2"] == 0.0
    assert rows[2]["new_sweep_mm2"] > 0.0
    assert 0 < residual.area < report["reachable_mm2"]


def test_overlay_labels_source_lines_and_distinguishes_return_from_new_sweep():
    out = StringIO()
    write_overlay(
        out, box(0, 0, 10, 10), box(6, 6, 8, 8), [(12, [(2, 3), (5, 3)], False), (13, [(5, 3), (2, 3)], True)]
    )
    root = ElementTree.fromstring(out.getvalue())
    strokes = root.findall("{*}polyline")
    assert [(p.get("data-line"), p.get("data-role")) for p in strokes] == [("12", "new"), ("13", "prior")]
    assert strokes[0].get("points").startswith("2.000000,-3.000000")
    assert any(p.get("data-role") == "residual" for p in root.findall("{*}path"))
    assert {"12", "13"} <= {label.text for label in root.findall("{*}text")}


def test_replay_tracks_outside_sweep_separately():
    report, _, rows = replay(box(0, 0, 10, 10), 1.0, -0.5, HEADER + "G1 X11\n", 0.0025)
    assert report["outside_pocket_sweep_mm2"] > 0.0
    assert rows[0]["new_sweep_mm2"] > rows[0]["new_pocket_sweep_mm2"]


def test_arc_direction_length_and_target_plane_only():
    text = HEADER + "G3 X3 Y3 I0 J1\nG2 X2 Y2 I-1 J0\nG0 Z3\n"
    arcs = list(level_moves(text, -0.5, 0.0025))
    assert [arc[0] for arc in arcs] == [5, 6]
    assert [arc[3] for arc in arcs] == pytest.approx([math.pi / 2, math.pi / 2])
    assert arcs[0][2][0] == arcs[1][2][-1] == (2.0, 2.0)
    assert len(arcs[0][2]) == len(arcs[1][2])
    for a, b in zip(arcs[0][2], reversed(arcs[1][2])):
        assert a == pytest.approx(b)


@pytest.mark.parametrize("block", ["G91", "G0 X3", "G1 Z-1", "G2 X3 R1", "G2 X3 I0 J1", "G1 X3 X4"])
def test_fails_on_unsupported_geometry(block):
    with pytest.raises(ValueError):
        list(level_moves(HEADER + block, -0.5, 0.0025))


@pytest.mark.parametrize("side, subtract", [(-3.0, 0.0), (0.5, 30.0)])
def test_sampled_contact_matches_a_precleared_straight_approach(side, subtract):
    # At the next pose the previous radius-one disc hides the circle behind
    # cos(theta) = -advance/2. For side cutting also clip at sin(theta) = .5.
    advance = 0.02
    prior = LineString([(-4, 0), (0, 0)]).buffer(1.0, quad_segs=256)
    stock = box(-3, side, 3, 3).difference(prior)
    samples = list(sampled_contact([(0, 0), (advance, 0), (2 * advance, 0)], stock, 1.0, advance, 256))
    angle = math.degrees(math.acos(-advance / 2))
    expected = 2 * angle if side < 0 else angle - subtract
    assert [a for a, _ in samples] == pytest.approx([expected, expected], abs=0.04)
    assert sum(mm for _, mm in samples) == pytest.approx(2 * advance)


def test_replay_tags_projected_ramp_without_counting_it_as_coverage():
    ramp = "G21\nG90\nG0 X2 Y2 Z1\nG1 X5 Z-0.5\n"
    text = ramp + "G1 X12\nG1 X16\nG1 X5\nG1 X2\n"
    pocket = box(0, 0, 20, 7)
    report, _, rows = replay(pocket, 1.0, -0.5, text, 0.0025, 0.5)
    baseline, _, _ = replay(pocket, 1.0, -0.5, text, 0.0025)
    assert [r["contact_entry_uncertain"] for r in rows] == [True, False, False, True]
    assert report["reachable_residual_mm2"] == baseline["reachable_residual_mm2"]
    assert 0 < report["entry_uncertain_samples"] < report["contact_samples"]
    assert report["sampled_peak_outside_entry_shadow_deg"] < report["sampled_peak_contact_deg"]


def test_contact_quantile_uses_distance_not_sample_count():
    assert distance_percentile([(10, 10.0), (180, 0.2), (180, 0.2)], 0.95) == 10


def test_reads_one_native_outline_but_rejects_explicit_stock(tmp_path):
    text = """<CADFile xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <objects><pline id="7" Closed="true"><mat m="Identity"/>
    <pts><p>0,0,0</p><p>10,0,0</p><p>10,10,0</p></pts></pline></objects>
    <machineops><mop xsi:type="MOPTrochopock" Enabled="true">
    <WorkPlane>XY</WorkPlane><primitive><prim>7</prim></primitive>
    <ToolDiameter>3.175</ToolDiameter><StockSurface>0</StockSurface>
    <TargetDepth>-0.5</TargetDepth><RoughingClearance>0</RoughingClearance>
    </mop></machineops><Stock><PMin>0,0</PMin><PMax>0,0</PMax></Stock></CADFile>"""
    src = tmp_path / "pocket.cb"
    src.write_text(text)
    pocket, radius, depth = read_pocket(src)
    assert (pocket.area, radius, depth) == (50.0, 1.5875, -0.5)
    src.write_text(text.replace("<PMax>0,0", "<PMax>10,10"))
    with pytest.raises(ValueError, match="explicit stock"):
        read_pocket(src)
