"""PocketGenerator — planar clearing of a closed region to a flat floor."""

from __future__ import annotations
import math
import numpy as np
from .operation_generator import OperationGenerator
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.geometry.infill import scan_fill
from gcodeproducer.core.cam.paths import contour_pocket, link_contours, boundary_paths
from shapely.geometry import LineString
from .operations_constants import RASTER_LINK_STEPS
from gcodeproducer.core.cam.wavefront import wavefront_paths
from .clearing_region import pocket_area


def pocket_paths(op, loops, region, diameter, direction, log=None, **adaptive_options):
    """Clearing paths for one planar pocket region.

    Also used, depth by depth, when the pocket is limited by the model surface.
    """

    strategy = op.strategy
    paths = []
    if strategy == "wall_parallel":
        order = []  # which contours must be cut before which
        contours = contour_pocket(
            loops, diameter / 2, op.stock, op.stepover, direction, log, region=region, after=order
        )
        linked = link_contours(
            contours, loops, diameter / 2, op.stock, direction, op.stay_down, region=region, after=order
        )
        paths = [
            Path(
                "cut",
                p,
                closed=True,
                width=diameter,
                stay_down=link,
                stay_down_from=tuple(linked[i - 1][0][0]) if link else None,
            )
            for i, (p, link) in enumerate(linked)
        ]
    elif strategy == "adaptive":
        return wavefront_paths(op, region, diameter, direction, log, **adaptive_options)
    elif strategy in ("raster_x", "raster_y"):
        centre_region = region.buffer(-(diameter / 2 + op.stock))
        regions = [p for p, _ in boundary_paths(centre_region, direction)]
        if not regions:
            raise ValueError(f"{op.name}: pocket is too small for this tool")
        # scan_fill's angle is the line NORMAL, not its travel direction. Its lines step along the
        # normal and run from a to b with the next (uncut) line on their right: climb with M3.
        normal = math.pi / 2 if strategy == "raster_x" else 0.0
        spacing = diameter * op.stepover / 100
        lines = scan_fill(regions, normal, spacing, 0, 0, 0.01)
        n = np.array([math.cos(normal), math.sin(normal)])
        rows = {}
        for a, b in lines:
            rows.setdefault(round(float(np.dot(a, n)) / spacing), []).append(np.array([a, b]))
        room = centre_region.buffer(1e-6)
        for k, row in enumerate(rows[key] for key in sorted(rows)):
            backwards = direction == "conventional" or (direction == "meander" and k % 2)
            if backwards:
                row = [pts[::-1] for pts in row[::-1]]
            for pts in row:
                path = Path("cut", pts, width=diameter)
                if direction == "meander" and paths and not paths[-1].closed:
                    # Meander: carry on to the next line along the area's edge without lifting.
                    end = tuple(paths[-1].points[-1])
                    link = LineString([end, tuple(pts[0])])
                    if link.length <= RASTER_LINK_STEPS * spacing + 1e-9 and room.covers(link):
                        path.stay_down, path.stay_down_from = True, end
                paths.append(path)
        paths.extend(Path("cut", p, closed=True, width=diameter) for p in regions)
    else:
        raise ValueError(f"Unknown pocket strategy '{op.strategy}'")
    return paths


class PocketGenerator(OperationGenerator):
    """Pocket to a flat floor: clears the selected closed region depth by depth."""

    kinds = ("pocket",)
    clearing = True
    needs_closed = True

    def paths(self, run, selection, planning):

        op, ctx = run.op, planning.ctx
        if not 0 < op.stepover <= 100:
            raise ValueError("Pocket stepover must be between 0 and 100 percent")
        loops = selection.loops
        region, _, _ = pocket_area(run, selection, planning, by_model=False)
        return pocket_paths(
            op,
            loops,
            region,
            run.diameter,
            run.direction,
            ctx.log,
            cutting=run.cutting,
            tool_type=run.tool.get("type", "endmill"),
            tabs=bool(planning.tabs),
            depth_step=run.step,
            warn=planning.mark_partial,
        ), region
