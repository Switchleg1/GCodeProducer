"""Adaptive clearing on the reference shapes, as the application plans it: one table.

A change to a tuning constant of the wavefront planner is judged on every row
of this table, not on the one part it was tuned for. Geometry only: the
machine time is the planner's own estimate (wavefront_constants.MACHINE_DEFAULTS)
and nothing here qualifies a path for a machine.

    python tools/benchmark_shapes.py                      all shapes, 4 mm cutter, 20 % and 40 %
    python tools/benchmark_shapes.py --scale 1 2          also each shape and the cutter twice the size
    python tools/benchmark_shapes.py --limits 10 rectangle boss

``--scale k`` enlarges the shape and the cutter together. Clearing is then the
same problem at another size: the same number of fronts and lifts, k times the
feed. Where the rows differ, something in the planner is a fixed length in mm
that ought to follow the cutter.
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
from shapely import from_wkt
from shapely.affinity import scale as scaled
from shapely.geometry import LineString, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gcodeproducer.core.cam.cut_contact import chunk_contact
from gcodeproducer.core.cam.wavefront.app_paths import clear_as_the_application_does

SHAPES = Path(__file__).resolve().parents[1] / "examples" / "hsm-shapes"


def cut_widths(strokes, pocket, radius, step):
    """(width share, mm) of every sample of the fronts, replayed in order against the stock as it stands."""
    stock, widths, lengths = pocket, [], []
    for stroke in strokes:
        points = stroke.points
        for i in range(0, len(points) - 1, 40):
            chunk = points[i : i + 41]
            xs, ys = zip(*[(q[0], q[1]) for q in chunk])
            reach = radius + 0.01
            local = stock.intersection(box(min(xs) - reach, min(ys) - reach, max(xs) + reach, max(ys) + reach))
            across = []
            _, steps = chunk_contact(chunk, local, radius, step, widths=across)
            if stroke.kind == "front":
                widths += across
                lengths += steps
            stock = stock.difference(LineString(chunk).buffer(radius, quad_segs=8))
    return np.asarray(widths), np.asarray(lengths)


def row(name, diameter, limit, factor):
    pocket = from_wkt((SHAPES / f"{name}.wkt").read_text())
    if factor != 1:
        pocket = scaled(pocket, xfact=factor, yfact=factor, origin=(0.0, 0.0))
    diameter = diameter * factor
    started = time.time()
    strokes, residual, report, _ = clear_as_the_application_does(pocket, diameter, limit)
    planned = time.time() - started
    widths, lengths = cut_widths(strokes, pocket, diameter / 2, 0.1 * factor)
    cutting = widths > 1e-4
    total = float(lengths[cutting].sum()) or 1.0
    over = float(lengths[widths > limit * 1.05].sum())
    return {
        "shape": name,
        "cutter": diameter,
        "limit %": limit * 100,
        "fronts": report.front_arcs,
        "lifts": report.retract_rapids,
        "feed mm": report.cut_feed_mm,
        "feed/size": report.cut_feed_mm / factor,
        "mean w/limit": float((widths[cutting] * lengths[cutting]).sum() / total / limit),
        "over limit mm": over,
        "left mm2": report.reachable_residual_mm2,
        "wall mm2": report.wall_crescents_mm2,
        "machine s": report.machine_time["total_s"],
        "plan s": planned,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("shapes", nargs="*", help="names under examples/hsm-shapes (default: all)")
    parser.add_argument("--limits", nargs="+", type=float, default=[20.0, 40.0], help="engagement limits in %%")
    parser.add_argument("--diameter", type=float, default=4.0, help="cutter diameter in mm at scale 1")
    parser.add_argument("--scale", nargs="+", type=float, default=[1.0], help="sizes of shape and cutter together")
    args = parser.parse_args(argv)
    names = args.shapes or sorted(p.stem for p in SHAPES.glob("*.wkt"))
    rows = [row(n, args.diameter, limit / 100, k) for n in names for limit in args.limits for k in args.scale]
    columns = list(rows[0])
    text = [
        [
            f"{r[c]:.2f}"
            if isinstance(r[c], float) and c in ("mean w/limit", "left mm2")
            else f"{r[c]:.0f}"
            if isinstance(r[c], float)
            else str(r[c])
            for c in columns
        ]
        for r in rows
    ]
    wide = [max(len(c), *(len(t[i]) for t in text)) for i, c in enumerate(columns)]
    print("  ".join(c.ljust(w) for c, w in zip(columns, wide)))
    for t in text:
        print("  ".join(v.rjust(w) if i else v.ljust(w) for i, (v, w) in enumerate(zip(t, wide))))
    return rows


if __name__ == "__main__":
    main()
