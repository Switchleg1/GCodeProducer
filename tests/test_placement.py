import struct

import numpy as np
import pytest

from tests.helpers import write_boxes
from gcodeproducer.core import geometry
from gcodeproducer.core.jobs.placement import Placement, bed_rect, euler_matrix, fits, matrix_to_euler, overhang_faces


@pytest.fixture
def cube(cube_stl):
    return geometry.load_stl(cube_stl)


@pytest.mark.parametrize("a", [(10, 20, 30), (90, 0, 0), (0, 90, 45), (-30, -60, 170), (180, 0, 0)])
def test_euler_roundtrip(a):
    assert np.allclose(euler_matrix(*matrix_to_euler(euler_matrix(*a))), euler_matrix(*a))


def test_position_and_drop(cube):
    lo, hi = Placement(x=50, y=60).apply(cube).bounds
    assert np.allclose((lo + hi)[:2] / 2, [50, 60]) and lo[2] == pytest.approx(0)


def test_auto_xy_and_keep(cube):
    lo, hi = Placement().apply(cube, auto_xy=(110, 110)).bounds
    assert np.allclose((lo + hi)[:2] / 2, [110, 110])
    lo, hi = Placement().apply(cube).bounds  # no auto: keep original XY
    assert np.allclose((lo + hi)[:2] / 2, [10, 10])


def test_rotation_and_scale(cube):
    lo, hi = Placement(rz=45).apply(cube).bounds
    assert hi[0] - lo[0] == pytest.approx(20 * 2**0.5, abs=1e-6)
    lo, hi = Placement(scale=50).apply(cube).bounds
    assert np.allclose(hi - lo, 10)


def test_lay_flat(cube):
    p = Placement(rx=37, ry=12)
    assert (np.ptp(p.apply(cube).vertices[:, 2])) > 21
    p.lay_flat(cube)
    assert np.ptp(p.apply(cube).vertices[:, 2]) == pytest.approx(20, abs=1e-6)


def test_place_on_face_and_rotate_by(cube):
    p = Placement()
    p.place_on_face([1, 0, 0])  # the +X face goes down onto the bed
    assert np.allclose(p.rotation() @ [1, 0, 0], [0, 0, -1])
    p2 = Placement()
    p2.rotate_by("x", 90)
    p2.rotate_by("x", 90)
    assert (p2.rx, p2.ry, p2.rz) == pytest.approx((180, 0, 0))


def test_overhangs(tmp_path, cube):
    t = geometry.load_stl(write_boxes(tmp_path / "t.stl", [(10, 10, 0, 20, 20, 15), (0, 0, 15, 30, 30, 18)]))
    assert overhang_faces(t.vertices, t.triangles, 50).sum() == 2  # plate underside; the foot is on the bed
    assert overhang_faces(cube.vertices, cube.triangles, 50).sum() == 0
    # a cube tilted 20 deg rests on an edge: its old bottom (20 deg from down) needs support...
    m = Placement(rx=20).apply(cube)
    assert overhang_faces(m.vertices, m.triangles, 50).sum() == 2
    # ...tilted 45 deg every face is within a 50 deg overhang limit
    m = Placement(rx=45).apply(cube)
    assert overhang_faces(m.vertices, m.triangles, 50).sum() == 0


def test_fits(cube):
    rect = (0, 0, 220, 220, 250)
    assert fits(Placement(x=110, y=110).apply(cube), rect)
    assert not fits(Placement(x=5, y=110).apply(cube), rect)
    assert not fits(Placement(x=110, y=110, scale=2000).apply(cube), rect)


def test_bed_rect_origin_center(libset):
    from gcodeproducer.core.libraries.profile import Profile

    m = Profile("machine", "delta", workflow="fdm", values={"bed_x": 200, "bed_y": 200, "origin_center": True})
    assert bed_rect(m, "fdm")[:4] == (-100, -100, 100, 100)


def test_inside_out_stl_is_fixed(tmp_path, cube_stl):
    # rewrite the cube with every triangle reversed
    data = open(cube_stl, "rb").read()
    n = struct.unpack_from("<I", data, 80)[0]
    out = bytearray(data[:84])
    for i in range(n):
        v = struct.unpack_from("<12fH", data, 84 + i * 50)
        out += struct.pack("<12fH", *v[0:3], *v[9:12], *v[6:9], *v[3:6], v[12])
    f = tmp_path / "inv.stl"
    f.write_bytes(bytes(out))
    m = geometry.load_stl(str(f))
    assert geometry.signed_volume(m) == pytest.approx(8000, rel=1e-6)


def test_scale_per_axis_follows_the_models_own_axes_and_the_lock():
    import numpy as np

    from gcodeproducer.core.geometry.mesh import Mesh
    from gcodeproducer.core.jobs.placement import Placement

    corners = np.array([[x, y, z] for x in (0, 10) for y in (0, 20) for z in (0, 30)], float)
    mesh = Mesh(corners, np.array([[0, 1, 2], [1, 3, 2], [4, 6, 5], [5, 6, 7]]))

    def size(placement):
        lo, hi = placement.apply(mesh).bounds
        return np.round(hi - lo, 6).tolist()

    locked = Placement(scale=50.0, scale_y=300.0, scale_z=300.0)  # locked by default: one scale, the others unused
    assert locked.scale_lock and size(locked) == [5, 10, 15]
    free = Placement(scale=200.0, scale_y=50.0, scale_z=100.0, scale_lock=False)
    assert size(free) == [20, 10, 30]
    # Along the model's own axes: turned a quarter about Z, its (doubled) X now lies along the bed's Y.
    free.rotate_by("z", 90)
    assert size(free) == [10, 20, 30]
    # Setting one axis: all three while locked, only that one when not.
    p = Placement()
    p.set_scale("y", 150.0)
    assert (p.scale, p.scale_y, p.scale_z) == (150, 150, 150)
    p.lock_scale(False)
    p.set_scale("z", 40.0)
    assert (p.scale, p.scale_y, p.scale_z) == (150, 150, 40) and size(p) == [15, 30, 12]
    p.lock_scale(True)  # locking again gives Y and Z the scale of X
    assert (p.scale, p.scale_y, p.scale_z) == (150, 150, 150) and size(p) == [15, 30, 45]
    assert Placement.from_dict(free.to_dict()) == free
    assert Placement.from_dict({"scale": 80.0}).scales().tolist() == [0.8, 0.8, 0.8]  # saved before per-axis scale


def test_command_line_scale_is_one_number_or_numbers_by_axis(tmp_path, monkeypatch):
    from gcodeproducer import cli

    assert cli.scale_fields(["110"]) == {"scale": 110.0}
    by_axis = {"scale": 110.0, "scale_y": 90.0, "scale_z": 100.0, "scale_lock": False}
    assert cli.scale_fields(["X110.0", "Y90"]) == by_axis
    assert cli.scale_fields(["x110, y=90"]) == by_axis  # one quoted word, lower case, commas
    for wrong in (["110", "Y90"], ["X110", "X120"], ["Q5"], ["X0"], ["-5"]):
        with pytest.raises(ValueError, match="--scale"):
            cli.scale_fields(wrong)
    # Through the command itself: a 20 mm cube printed 22 mm by 18 mm.
    monkeypatch.setenv("GCODEPRODUCER_LIBRARY", str(tmp_path / "lib"))
    out = tmp_path / "cube.gcode"
    assert cli.main(["slice", "examples/cube20.stl", "--scale", "X110", "Y90", "-q", "-o", str(out)]) == 0
    xs, ys = [], []
    for line in out.read_text().splitlines():
        words = line.split(";")[0].split()
        if words[:1] == ["G1"] and any(w.startswith("E") for w in words):
            xs += [float(w[1:]) for w in words if w.startswith("X")]
            ys += [float(w[1:]) for w in words if w.startswith("Y")]
    # (The skirt stands off the same distance all round: the difference is the cube's, 22 - 18.)
    assert (max(xs) - min(xs)) - (max(ys) - min(ys)) == pytest.approx(4, abs=0.2)


def test_support_blocks_follow_the_model_and_come_back():
    import numpy as np
    import pytest

    from gcodeproducer.core.fdm.support_block import SupportBlock
    from gcodeproducer.core.geometry.mesh import Mesh
    from gcodeproducer.core.jobs.placement import Placement

    corners = np.array([[x, y, z] for x in (0, 10) for y in (0, 20) for z in (0, 30)], float)
    mesh = Mesh(corners, np.array([[0, 1, 2], [1, 3, 2], [4, 6, 5], [5, 6, 7]]))
    start = Placement(x=100.0, y=100.0)
    on_bed = SupportBlock(103, 105, 0, 105, 110, 12)  # under an overhang 12 mm up
    on_model = SupportBlock(96, 92, 5, 98, 95, 9)  # a gap inside the model
    home = start.frame(mesh)
    for block in (on_bed, on_model):
        block.follow(home, home)  # nothing moved: nothing changes
    assert (on_bed.x0, on_bed.z1, on_model.z0) == (103, 12, 5)

    def moved(placement):
        for block in (on_bed, on_model):
            block.follow(home, placement.frame(mesh))
        return on_bed, on_model

    a, b = moved(Placement(x=120.0, y=100.0, z=4.0))  # moved and lifted
    assert (a.x0, a.x1, a.z0, a.z1) == pytest.approx((123, 125, 0, 16))  # still down to the bed
    assert (b.x0, b.z0, b.z1) == pytest.approx((116, 9, 13))  # up with the model
    a, b = moved(Placement(x=100.0, y=100.0, scale=200.0, scale_y=50.0, scale_z=150.0, scale_lock=False))
    assert (a.x0, a.x1, a.y0, a.y1, a.z1) == pytest.approx((106, 110, 102.5, 105, 18))
    a, b = moved(Placement(x=100.0, y=100.0, rz=90.0))  # a quarter turn: X becomes Y
    assert (a.x0, a.x1, a.y0, a.y1) == pytest.approx((90, 95, 103, 105))
    a, b = moved(Placement(x=100.0, y=100.0, rx=90.0))  # tipped over: still a box round the same part of the model
    assert a.z0 == 0 and a.size[2] > 0.1 and b.z1 > b.z0 >= 0
    a, b = moved(Placement(x=100.0, y=100.0, rz=37.0))
    assert a.size[0] > 2 and a.size[1] > 5  # not a right angle: the box round the turned corners is larger
    a, b = moved(start)  # and home again, exactly
    assert (a.x0, a.y0, a.z0, a.x1, a.y1, a.z1) == pytest.approx((103, 105, 0, 105, 110, 12))
    assert (b.x0, b.y0, b.z0, b.x1, b.y1, b.z1) == pytest.approx((96, 92, 5, 98, 95, 9))
    again = SupportBlock.from_dict(a.to_dict())
    assert again == a and len(again.anchor) == 18
    a.translate(1, 0, 0)  # an edit: the box as it stands is the new starting point
    assert a.anchor is None and "anchor" not in a.to_dict()
    assert SupportBlock.from_dict({"x0": 0, "y0": 0, "z0": 0, "x1": 1, "y1": 1, "z1": 1}).anchor is None


def test_a_mesh_is_reduced_by_merging_vertices_and_stays_a_closed_solid(tmp_path):
    from gcodeproducer.core.geometry.kernel import signed_volume
    from gcodeproducer.core.geometry.mesh_reduction import cluster, to_count, within
    from tools import check_example_part

    mesh = geometry.load_stl(str(check_example_part.MODEL))  # 5,080 triangles: a relief on a base

    def closed(m):
        e = np.concatenate([m.triangles[:, [0, 1]], m.triangles[:, [1, 2]], m.triangles[:, [2, 0]]])
        seen = set(map(tuple, e.tolist()))
        return len(seen) == len(e) and all((b, a) in seen for a, b in seen)

    assert closed(mesh)
    assert within(mesh, 0.01).triangles.shape == mesh.triangles.shape  # nothing that close together: untouched
    assert to_count(mesh, 10_000) is mesh  # already few enough
    for most in (2_000, 600):
        small = to_count(mesh, most)
        assert 0.5 * most < len(small.triangles) <= most and closed(small)
        assert signed_volume(small) == pytest.approx(signed_volume(mesh), rel=0.1)  # coarse cells shave the corners
        assert np.allclose(small.bounds, mesh.bounds, atol=2.5)
    # No vertex goes further than the tolerance: every reduced vertex is within it of an original one's cell mates.
    coarse = within(mesh, 2.0)
    assert len(coarse.triangles) < len(mesh.triangles) and closed(coarse)
    distance = np.linalg.norm(coarse.vertices[:, None, :] - mesh.vertices[None, :, :], axis=2).min(axis=1)
    assert distance.max() <= 2.0 + 1e-9
    # A wall thinner than a cell closes up into a sheet and goes; what is left is still closed.
    thin = geometry.load_stl(write_boxes(tmp_path / "thin.stl", [(0, 0, 0, 10, 10, 0.2)]))
    assert len(cluster(thin, 5.0).triangles) == 0
