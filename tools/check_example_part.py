"""A real-part check anyone can repeat: the relief of ``examples/relief-part`` roughed and finished.

The model is made here (a rounded hill, a ridge and a boss on a 40 x 30 mm
base: curved walls, a saddle and a narrow channel) and saved as
``examples/relief-part/relief-part.stl``. The check plans it with the built-in
machine and 3 mm end mill, in a library of its own, so nothing depends on
one user's settings or a network path:

1. Pocket, limited by the model surface, Adaptive clearing at a 25 % limit,
   following the surface between depths;
2. Contour, wall-parallel, over the same area.

It prints the figures in ``examples/relief-part/expected.json`` and, with
``--check``, compares them (planning is deterministic). Geometry only: the
machine time is an estimate, and nothing here qualifies a path for a machine.

    python tools/check_example_part.py            # run and print
    python tools/check_example_part.py --check    # compare with expected.json
    python tools/check_example_part.py --write    # make the model and expected.json again
"""

import argparse
import json
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gcodeproducer.core.libraries.defaults as defaults  # noqa: E402
from gcodeproducer.core.cam import CAMSetup, Depth, Operation, Reference, ToolGroup  # noqa: E402
from gcodeproducer.core.cam.model_shadow import ModelShadow  # noqa: E402
from gcodeproducer.core.gcode.toolpath import build_toolpath  # noqa: E402
from gcodeproducer.core.jobs.session import build_job, load_mesh, slice_job  # noqa: E402
from gcodeproducer.core.libraries.library_set import LibrarySet  # noqa: E402
from tools.audit_linear_air import audit  # noqa: E402

FOLDER = ROOT / "examples" / "relief-part"
MODEL = FOLDER / "relief-part.stl"
EXPECTED = FOLDER / "expected.json"
SIZE = (40.0, 30.0)  # mm
BASE = 4.0  # mm of base under the relief
CELLS = (40, 30)


def relief(x, y):
    """Height of the relief above its base at (x, y), mm."""
    hill = 7.0 * np.exp(-(((x - 13.0) / 7.0) ** 2 + ((y - 15.0) / 6.0) ** 2))
    ridge = 4.5 * np.exp(-(((y - 9.0 - 0.25 * (x - 20.0)) / 2.2) ** 2)) * (1 / (1 + np.exp(-(x - 22.0))))
    boss = 6.0 / (1 + np.exp(4.0 * (np.hypot(x - 30.0, y - 22.0) - 4.0)))
    return np.maximum.reduce([hill, ridge, boss])


def write_model(path):
    """A closed solid: the relief on a rectangular base, top at Z0 downwards as the CAM datum expects."""
    nx, ny = CELLS
    xs, ys = np.linspace(0, SIZE[0], nx + 1), np.linspace(0, SIZE[1], ny + 1)
    gx, gy = np.meshgrid(xs, ys)
    top = BASE + relief(gx, gy)
    lift = -float(top.max())  # highest point at Z0: the CAM datum
    triangles = []

    def quad(a, b, c, d):
        triangles.extend(((a, b, c), (a, c, d)))

    for j in range(ny):
        for i in range(nx):
            p = [(xs[i + di], ys[j + dj], top[j + dj, i + di] + lift) for dj, di in ((0, 0), (0, 1), (1, 1), (1, 0))]
            quad(*p)
            quad(*[(q[0], q[1], lift) for q in reversed(p)])
    for j in range(ny):
        for i, side in ((0, -1), (nx, 1)):
            a, b = (xs[i], ys[j], top[j, i] + lift), (xs[i], ys[j + 1], top[j + 1, i] + lift)
            a0, b0 = (a[0], a[1], lift), (b[0], b[1], lift)
            quad(*((a, a0, b0, b) if side > 0 else (b, b0, a0, a)))  # every face looks out of the solid
    for i in range(nx):
        for j, side in ((0, -1), (ny, 1)):
            a, b = (xs[i], ys[j], top[j, i] + lift), (xs[i + 1], ys[j], top[j, i + 1] + lift)
            a0, b0 = (a[0], a[1], lift), (b[0], b[1], lift)
            quad(*((b, b0, a0, a) if side > 0 else (a, a0, b0, b)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as out:
        out.write(b"GCodeProducer example: relief part".ljust(80, b" "))
        out.write(struct.pack("<I", len(triangles)))
        for a, b, c in triangles:
            normal = np.cross(np.subtract(b, a), np.subtract(c, a))
            size = float(np.linalg.norm(normal)) or 1.0
            out.write(struct.pack("<12fH", *(normal / size), *a, *b, *c, 0))


def model_height(x, y):
    """Height of the model's own (faceted) top surface at points inside its outline."""
    nx, ny = CELLS
    xs, ys = np.linspace(0, SIZE[0], nx + 1), np.linspace(0, SIZE[1], ny + 1)
    top = BASE + relief(*np.meshgrid(xs, ys))
    top = top - top.max()
    u, v = np.clip(x / SIZE[0] * nx, 0, nx - 1e-9), np.clip(y / SIZE[1] * ny, 0, ny - 1e-9)
    i, j = u.astype(int), v.astype(int)
    u, v = u - i, v - j
    z00, z10, z11, z01 = top[j, i], top[j, i + 1], top[j + 1, i + 1], top[j + 1, i]
    # Each cell is two triangles, split along the diagonal from its first corner (see write_model).
    return np.where(u >= v, z00 + u * (z10 - z00) + v * (z11 - z10), z00 + u * (z11 - z01) + v * (z01 - z00))


def cut_below_model(stock, output):
    """Deepest the final material stands below the model's surface (0 if nowhere), at the material grid's cells."""
    lo, hi = stock.bounds
    heights = output.heights
    ny, nx = heights.shape
    xs = lo[0] + (np.arange(nx) + 0.5) * (hi[0] - lo[0]) / nx
    ys = lo[1] + (np.arange(ny) + 0.5) * (hi[1] - lo[1]) / ny
    gx, gy = np.meshgrid(xs, ys)
    inside = (gx > 0) & (gx < SIZE[0]) & (gy > 0) & (gy < SIZE[1])
    return float(np.max(np.where(inside, model_height(gx, gy) - heights, 0.0)).clip(min=0.0))


def run(log=None):
    """Plan the part: the figures of expected.json."""
    libset = LibrarySet(Path(tempfile.mkdtemp()) / "library").load()
    defaults.seed(libset)
    tool = libset["tool"].get("3-mm-flat-endmill")
    machine = libset.machines.get("generic-300-router")
    mesh = load_mesh(str(MODEL))
    area = [Reference("stock_face", [1])]  # the top face of the blank: the whole part, and the blank's margin
    depths = dict(start=Depth("stock_top"), end=Depth("stock_top", -7.0))
    rough = Operation(
        kind="pocket", geometry=area, strategy="adaptive", limit_by_model=True, follow_surface=True, stepover=25.0,
        stepdown=1.5, stock=0.3, cut_direction="climb", **depths,
    )  # fmt: skip
    finish = Operation(kind="contour", geometry=area, stepover=20.0, stepdown=1.5, cut_direction="climb", **depths)
    setup = CAMSetup([ToolGroup(tool.id, [rough, finish])])
    job = build_job("cam", machine, tools=[tool], mesh=mesh, cam_setup=setup)
    setup.stock.margin = 3.0
    setup.stock.auto(mesh)
    messages = []
    slice_job(job, log=messages.append if log is None else log)
    program = Path(tempfile.mkdtemp()) / "relief-part.nc"
    program.write_text(job.program.to_text(), encoding="utf8")
    lo, hi = setup.stock.bounds
    diameter = float(tool.resolved()["diameter"])
    hits, worst, deepest = audit(program, (lo[0], lo[1], hi[0], hi[1]), float(hi[2]), diameter, 0.05)
    heights = job.material_results[-1].heights
    for warning in job.warnings:
        (log or messages.append)(f"WARNING: {warning}")
    if hits:
        (log or messages.append)(f"air or rapid moves touching stock: {hits}; worst (mm, line, x, y): {worst}")
    return {
        "complete": not any(w.startswith("DEBUG ONLY") for w in job.warnings),
        "warnings": len(job.warnings),
        "layers": len(job.layers),
        "program_lines": len(job.program.lines),
        "machine_s": round(build_toolpath(job.program).stats["est_time_s"]),
        "air_or_rapid_moves_touching_stock": sum(hits.values()),
        "deepest_cut_mm": round(max(deepest.values()), 2),
        "lowest_material_mm": round(float(heights.min()), 2),
        # The hill's top is the top of the blank: left standing shows the model was kept out of.
        "highest_material_mm": round(float(heights.max()), 2),
        "model_faces_looking_up": int(ModelShadow(mesh).triangles.shape[0]),
        "material_cut_below_the_model_mm": round(cut_below_model(setup.stock, job.material_results[-1]), 2),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare with expected.json; exit 1 on a difference")
    parser.add_argument("--verbose", action="store_true", help="print the planning log, warnings and findings")
    parser.add_argument("--write", action="store_true", help="write the model and expected.json")
    args = parser.parse_args(argv)
    if args.write or not MODEL.exists():
        write_model(MODEL)
    result = run(log=print if args.verbose else None)
    print(json.dumps(result, indent=2))
    if args.write:
        EXPECTED.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    if args.check:
        expected = json.loads(EXPECTED.read_text(encoding="utf8"))
        differences = {k: (expected.get(k), result.get(k)) for k in expected if expected.get(k) != result.get(k)}
        if differences:
            print("differs from expected.json (expected, now):", differences)
            return 1
        print("as expected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
