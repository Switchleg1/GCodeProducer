"""Builders shared by several test modules: meshes written to disk, CAM jobs on simple parts, checks."""

from gcodeproducer.core.cam import CAMSetup
from gcodeproducer.core.cam import Depth
from gcodeproducer.core.cam import Operation
from gcodeproducer.core.cam import Reference
from gcodeproducer.core.cam import ToolGroup
from gcodeproducer.core.cam.topology import Topology
from gcodeproducer.core.cam.four_axis.settings import FourAxisSettings
from gcodeproducer.core.laser.settings import LaserSettings
from gcodeproducer.core.geometry import Mesh
from gcodeproducer.core.jobs.session import build_job
import numpy as np
import struct
import copy
from gcodeproducer.core.libraries.profile import Profile


def write_boxes(path, boxes):
    """Binary STL of several (disjoint) axis-aligned boxes (x0, y0, z0, x1, y1, z1)."""
    tris = []
    for x0, y0, z0, x1, y1, z1 in boxes:
        v = [
            (x0, y0, z0),
            (x1, y0, z0),
            (x1, y1, z0),
            (x0, y1, z0),
            (x0, y0, z1),
            (x1, y0, z1),
            (x1, y1, z1),
            (x0, y1, z1),
        ]
        quads = [
            ((0, 3, 2, 1), (0, 0, -1)),
            ((4, 5, 6, 7), (0, 0, 1)),
            ((0, 1, 5, 4), (0, -1, 0)),
            ((1, 2, 6, 5), (1, 0, 0)),
            ((2, 3, 7, 6), (0, 1, 0)),
            ((3, 0, 4, 7), (-1, 0, 0)),
        ]
        for (a, b, c, d), n in quads:
            tris.append((n, v[a], v[b], v[c]))
            tris.append((n, v[a], v[c], v[d]))
    with open(path, "wb") as f:
        f.write(b"\0" * 80)
        f.write(struct.pack("<I", len(tris)))
        for n, a, b, c in tris:
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
    return str(path)


def frame_tris(x0, y0, x1, y1, hx0, hy0, hx1, hy1, z0, z1):
    """Triangles (normal, a, b, c) of a closed plate with a rectangular through-hole."""
    o = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # outer, CCW
    h = [(hx0, hy0), (hx1, hy0), (hx1, hy1), (hx0, hy1)]  # hole, CCW
    tris = []
    for k in range(4):
        a, b, c, d = o[k], o[(k + 1) % 4], h[(k + 1) % 4], h[k]
        # top ring (+Z) and bottom ring (-Z)
        tris.append(((0, 0, 1), (*a, z1), (*b, z1), (*c, z1)))
        tris.append(((0, 0, 1), (*a, z1), (*c, z1), (*d, z1)))
        tris.append(((0, 0, -1), (*a, z0), (*c, z0), (*b, z0)))
        tris.append(((0, 0, -1), (*a, z0), (*d, z0), (*c, z0)))
        # outer wall (outward) and hole wall (facing into the hole)
        tris.append(((0, 0, 0), (*a, z0), (*b, z0), (*b, z1)))
        tris.append(((0, 0, 0), (*a, z0), (*b, z1), (*a, z1)))
        tris.append(((0, 0, 0), (*d, z0), (*d, z1), (*c, z1)))
        tris.append(((0, 0, 0), (*d, z0), (*c, z1), (*c, z0)))
    return tris


def write_tris(path, tris):
    with open(path, "wb") as f:
        f.write(b"\0" * 80)
        f.write(struct.pack("<I", len(tris)))
        for n, a, b, c in tris:
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
    return str(path)


def box_tris(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    out = []
    for a, b, c, d in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        out += [((0, 0, 0), v[a], v[b], v[c]), ((0, 0, 0), v[a], v[c], v[d])]
    return out


def ring_tris(cx, cy, r_out, r_in, z0, z1, n=64):
    """Closed annulus (disc with a round through-hole) as triangles."""
    import math

    out = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        o0 = (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0))
        o1 = (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1))
        i0 = (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0))
        i1 = (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))
        out += [
            ((0, 0, 1), (*o0, z1), (*o1, z1), (*i1, z1)),
            ((0, 0, 1), (*o0, z1), (*i1, z1), (*i0, z1)),
            ((0, 0, -1), (*o0, z0), (*i1, z0), (*o1, z0)),
            ((0, 0, -1), (*o0, z0), (*i0, z0), (*i1, z0)),
            ((0, 0, 0), (*o0, z0), (*o1, z0), (*o1, z1)),
            ((0, 0, 0), (*o0, z0), (*o1, z1), (*o0, z1)),
            ((0, 0, 0), (*i0, z0), (*i1, z1), (*i1, z0)),
            ((0, 0, 0), (*i0, z0), (*i0, z1), (*i1, z1)),
        ]
    return out


#: settings that moved from the process' Support section to the model (Model > Support)
MODEL_SUPPORT_KEYS = {
    "placement": "mode",
    "overhang_angle": "overhang_angle",
    "edge_margin": "extend",
    "fill_holes": "fill_holes",
}


def revolved(profile, sides=180, along=0):
    """A solid of revolution about the X axis (``along`` 0) or the Y axis (1) through the origin: ``profile`` is
    [(position along the axis, radius)], closed at both ends.
    """
    vertices, triangles = [], []
    for x, r in profile:
        for k in range(sides):
            a = 2 * np.pi * k / sides
            vertices.append((x, r * np.sin(a), r * np.cos(a)))
    rings = len(profile)
    for i in range(rings - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            triangles += [(a, a + sides, b), (b, a + sides, b + sides)]
    vertices += [(profile[0][0], 0, 0), (profile[-1][0], 0, 0)]
    for k in range(sides):
        last = (rings - 1) * sides
        triangles += [(len(vertices) - 2, k, (k + 1) % sides), (len(vertices) - 1, last + (k + 1) % sides, last + k)]
    vertices = np.array(vertices, float)
    if along == 1:
        vertices = vertices[:, [1, 0, 2]]
    return Mesh(vertices, np.array(triangles))


def model_support(params: dict, enabled: bool = True):
    """Split ``params`` into (ModelSupport, remaining process settings for the support step)."""
    from gcodeproducer.core.fdm.model_support import ModelSupport

    ms = ModelSupport(mode="buildplate")
    proc = {}
    for k, v in params.items():
        if k in MODEL_SUPPORT_KEYS:
            setattr(ms, MODEL_SUPPORT_KEYS[k], v)
        else:
            proc[k] = v
    if not enabled:
        ms.mode = "none"
    return ms, proc


def stepped_part(boss=True):
    angle = np.arange(48) * 2 * np.pi / 48
    # Rings: bore bottom, outer bottom, outer floor, boss/floor joint,
    # boss top, bore top. No boss case is a simple bored plate.
    specs = [(3, -10), (20, -10), (20, -4)]
    specs += [(10, -4), (10, 0), (3, 0)] if boss else [(3, -4)]
    vertices = np.concatenate(
        [np.column_stack((r * np.cos(angle), r * np.sin(angle), np.full(48, z))) for r, z in specs]
    )
    faces = []

    def connect(a, b):
        for i in range(48):
            j = (i + 1) % 48
            faces.extend(((a * 48 + i, b * 48 + i, b * 48 + j), (a * 48 + i, b * 48 + j, a * 48 + j)))

    for a, b in ((0, 1), (1, 2), (2, 3)):
        connect(a, b)
    if boss:
        for a, b in ((3, 4), (4, 5), (5, 0)):
            connect(a, b)
    else:
        connect(3, 0)
    return Mesh(vertices, np.asarray(faces))


def floor_ref(mesh):
    triangles = mesh.vertices[mesh.triangles]
    i = np.flatnonzero(np.all(np.isclose(triangles[:, :, 2], -4), axis=1))[0]
    return Reference("face", [int(i)])


# The two fixed-rate end mills the library shipped with until 0.3.8. Tests written against their rates and
# depths (feed 600 / 1000, Max depth/pass 1 / 2 mm, T1 and T2) get them from here.
FIXED_TOOLS = (
    {
        "kind": "tool",
        "name": "6 mm flat endmill",
        "values": {
            "tool_number": 1,
            "type": "endmill",
            "diameter": 6.0,
            "flutes": 2,
            "length": 20.0,
            "stickout": 30.0,
            "feed": 1000,
            "plunge_feed": 300,
            "spindle_rpm": 18000,
            "max_doc": 2.0,
        },
    },
    {
        "kind": "tool",
        "name": "3 mm flat endmill",
        "values": {
            "tool_number": 2,
            "type": "endmill",
            "diameter": 3.0,
            "flutes": 2,
            "length": 12.0,
            "stickout": 20.0,
            "feed": 600,
            "plunge_feed": 200,
            "spindle_rpm": 20000,
            "max_doc": 1.0,
        },
    },
)


def add_fixed_tools(libset):
    """Add FIXED_TOOLS to a library set (ids ``6-mm-flat-endmill`` and ``3-mm-flat-endmill``)."""
    for spec in FIXED_TOOLS:
        libset["tool"].add(Profile(**copy.deepcopy(spec)))
    return libset


def job_for(mesh, refs, libset, **fields):
    """(job, operation) on ``mesh`` with the 3 mm end mill: a Pocket from the stock top down to the selection,
    unless ``fields`` (Operation's own) say otherwise."""
    tool = libset["tool"].get("3-mm-flat-endmill")
    given = dict(kind="pocket", geometry=refs, start=Depth("stock_top"), end=Depth("selection", extreme="min"))
    op = Operation(**{**given, "stepdown": 1, **fields})
    machine = libset.machines.get("generic-300-router")
    job = build_job("cam", machine, tools=[tool], mesh=mesh, cam_setup=CAMSetup([ToolGroup(tool.id, [op])]))
    job.cam_setup.stock.auto(mesh)
    return job, op


def circle(radius, n=120):
    angles = np.arange(n) * 2 * np.pi / n
    return radius * np.column_stack((np.cos(angles), np.sin(angles)))


RADIUS = 1.5  # the library's 3 mm endmill


MODEL_POCKET = "pocket+model"  # in these tests: a Pocket with 'Limit by the model surface' on


def wedge_pocket():
    """40 x 30 x 20 block (top Z0) with a pocket whose floor falls from Z-2 (x=10) to Z-10 (x=30)."""
    v = [
        (0, 0, -20),
        (40, 0, -20),
        (40, 30, -20),
        (0, 30, -20),
        (0, 0, 0),
        (40, 0, 0),
        (40, 30, 0),
        (0, 30, 0),
        (10, 8, 0),
        (30, 8, 0),
        (30, 22, 0),
        (10, 22, 0),
        (10, 8, -2),
        (30, 8, -10),
        (30, 22, -10),
        (10, 22, -2),
    ]
    f = [(0, 2, 1), (0, 3, 2), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    for i in range(4):
        a, b, c, d = 4 + i, 4 + (i + 1) % 4, 8 + (i + 1) % 4, 8 + i
        f += [(a, b, c), (a, c, d)]
    f += [
        (8, 13, 12),
        (8, 9, 13),
        (9, 10, 14),
        (9, 14, 13),
        (10, 11, 15),
        (10, 15, 14),
        (11, 8, 12),
        (11, 12, 15),
        (12, 13, 14),
        (12, 14, 15),
    ]
    return Mesh(np.asarray(v, float), np.asarray(f))


def floor_z(x):
    return -2 - 0.4 * (np.asarray(x, float) - 10)


def sloped_floor_edges(mesh):
    """The four floor edges: two of them slope, which used to be rejected."""
    topo = Topology(mesh)
    refs = [
        Reference("edge", sorted(int(i) for i in chain[:2]))
        for chain in topo.feature_chains
        if set(int(i) for i in chain) <= {12, 13, 14, 15}
    ]
    assert len(refs) == 4
    return refs


def surface_job(libset, kind=MODEL_POCKET, limit_by_model=None, refs=None, **fields):
    """A job on the wedge pocket. kind: an Operation kind, or MODEL_POCKET for a Pocket limited by the model
    surface (the default); a plain "pocket" is not limited unless limit_by_model says so."""
    mesh = wedge_pocket()
    given = dict(
        kind="pocket" if kind == MODEL_POCKET else kind,
        limit_by_model=kind == MODEL_POCKET if limit_by_model is None else limit_by_model,
        start=Depth("selection", extreme="max"),
    )
    if kind == "contour":
        given["strategy"] = "raster_x"  # the raster these tests were written against
    return job_for(mesh, refs or sloped_floor_edges(mesh), libset, **{**given, **fields})


def assert_program_clear(program, tolerance=0.02):
    """Every emitted position (rapids, plunges, leads and cuts) respects the walls and the sloped floor."""
    from gcodeproducer.core.gcode.simulation import simulate

    state = simulate(program)
    x, y, z = np.asarray(state.x), np.asarray(state.y), np.asarray(state.z)
    below = z < -1e-6
    assert below.any()
    inside = (
        (x > 10 + RADIUS - tolerance)
        & (x < 30 - RADIUS + tolerance)
        & (y > 8 + RADIUS - tolerance)
        & (y < 22 - RADIUS + tolerance)
    )
    assert np.all(inside[below])
    assert np.all(z[below] >= floor_z(np.maximum(x[below] - RADIUS, 10)) - tolerance)


def notched_bar():
    """A 60 mm bar, 20 x 20 mm across, along X about Y0 Z0, with a notch 20 mm long (X20 to X40) and 4 mm deep cut
    across its +Y side: (the mesh, the notch's floor as a picked face). The floor faces +Y."""
    profile = [(0, -10), (60, -10), (60, 6), (60, 10), (40, 10), (40, 6), (20, 6), (20, 10), (0, 10), (0, 6)]
    vertices = [(x, y, z) for z in (-10.0, 10.0) for x, y in profile]
    count = len(profile)
    triangles = []
    for k in range(count):  # the sides, each a quad, facing out
        a, b = k, (k + 1) % count
        triangles += [(a, b, count + b), (a, count + b, count + a)]
    for a, b, c, d in ((0, 1, 2, 9), (9, 6, 7, 8), (5, 2, 3, 4)):  # the ends: three rectangles each
        triangles += [(a, c, b), (a, d, c), (count + a, count + b, count + c), (count + a, count + c, count + d)]
    mesh = Mesh(np.asarray(vertices, float), np.asarray(triangles, np.int64))
    floor = next(
        i for i, t in enumerate(mesh.vertices[mesh.triangles]) if np.allclose(t[:, 1], 6) and t[:, 0].min() >= 20
    )
    return mesh, Reference("face", [int(floor)])


def operation(**fields):
    """An Operation from flat keyword fields: ``laser_<name>`` go to its LaserSettings, the 4-axis names
    (index_to_face, index_angle, edges_first, reach_sides, reach_max) to its FourAxisSettings."""
    laser = {key[6:]: fields.pop(key) for key in list(fields) if key.startswith("laser_")}
    four = {key: fields.pop(key) for key in list(fields) if key in FourAxisSettings.__dataclass_fields__}
    return Operation(**fields, laser=LaserSettings(**laser), four_axis=FourAxisSettings(**four))


def motion_words(line):
    """A G-code text line's move: (G0 or G1, {letter: value} of its words); None for any other line."""
    code = line.split(";")[0].split()
    if not code or code[0] not in ("G0", "G1"):
        return None
    return code[0], {word[0]: float(word[1:]) for word in code[1:]}
