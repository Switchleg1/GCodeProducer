"""ProfileGenerator — follow the selected edges: offset outside or inside closed ones, or run along any edge."""

from __future__ import annotations
import numpy as np
from .operation_generator import OperationGenerator


class ProfileGenerator(OperationGenerator):
    """Profile, with its side: outside / inside of a closed edge by the cutter radius plus stock to leave,
    or middle, on the edge itself (a slot along it, or an engraving), the only side an open edge allows."""

    kinds = ("profile",)

    def validate(self, run, selection):
        super().validate(run, selection)
        if run.op.side != "middle" and not selection.closed:
            raise ValueError(
                f"{run.op.name}: an open edge can only be followed in the middle; "
                "choose Profile side Middle, or select closed edges"
            )

    def paths(self, run, selection, planning):
        import gcodeproducer.core.geometry.kernel as geometry
        from gcodeproducer.core.jobs.path import Path
        from gcodeproducer.core.cam.paths import orient_contour

        op, diameter = run.op, run.diameter
        if op.side == "middle":
            # The cutter's centre on the edge: closed edges as closed paths, open ones from end to end.
            paths = []
            for p in selection.polys:
                closed = len(p) > 2 and np.allclose(p[0], p[-1])
                points = p[:-1, :2] if closed else p[:, :2]
                if closed:
                    points = orient_contour(points, run.direction, material_inside=True, index=len(paths))
                paths.append(Path("cut", points, closed=closed, width=diameter))
            return paths, None
        loops = selection.loops
        sign = {"outside": -1, "inside": 1}[op.side]
        paths = []
        for p, hole in zip(loops, geometry.hole_flags(loops)):
            for q in geometry.offset_into_material(p, sign * (diameter / 2 + op.stock), hole):
                inside = not hole if op.side != "inside" else hole
                q = orient_contour(q, run.direction, material_inside=inside, index=len(paths))
                paths.append(Path("cut", q, closed=True, width=diameter))
        return paths, None
