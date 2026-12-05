"""ContourGenerator — surface-following XYZ rasters clamped to successive depth floors."""

from __future__ import annotations
import math
from .operation_generator import OperationGenerator
from gcodeproducer.core.cam.surface_paths import surface_contours, surface_raster, surface_spiral
from shapely import BufferJoinStyle
from shapely.geometry import box
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.cam.surface_simplifier import SurfaceSimplifier
from gcodeproducer.core.settings.preferences import pref
from .surface_common import drop_surface, prepare_surface
from gcodeproducer.core.cam.surface_band import SurfaceBand
from gcodeproducer.core.cam.cam_constants import FOLLOW_GAP_DIAMETERS, FOLLOW_PASSES, ROTARY_STRATEGIES
from gcodeproducer.core.cam.follow_pieces import cutting_pieces
import numpy as np


class ContourGenerator(OperationGenerator):
    """Contour: finishing passes that follow the model surface over the selected area, in depth bands."""

    kinds = ("contour",)
    needs_closed = True
    allows_sloped = True

    def band_paths(self, run, region, surface, floors, z, ceiling, planning, *, simplifier=None, lift=None):
        """XYZ paths for one depth band — pure geometry on the drop surface."""

        op = run.op
        band = SurfaceBand(
            region,
            surface,
            run.radius,
            run.diameter * op.stepover / 100,
            z,
            op.stock,
            planning.ctx.log,
            floors,
            ceiling,
            simplifier=simplifier,
            direction=run.direction,
            stay_down=op.stay_down_lines,
            lift=lift,
        )
        if op.strategy == "wall_parallel":
            return surface_contours(band)
        if op.strategy == "spiral":
            return surface_spiral(band)
        return surface_raster(band, op.strategy)

    @staticmethod
    def centre_region(run, region, planning):
        """Where the cutter's centre may go: the selected area, set back by the cutter's radius.

        The selection bounds what is cut, so the cutter's edge comes up to it
        and the centre stays a radius inside (as for Pocket).
        Where the selection reaches the edge of the blank, the cutter's edge
        goes to that edge plus the operation's Material boundary: 0 touches
        it, -1 leaves 1 mm of material, +1 passes 1 mm beyond.
        """

        op, setup = run.op, planning.setup
        if not math.isfinite(op.material_limit):
            raise ValueError(f"{op.name}: material boundary limit must be finite")
        if setup.stock.allocated and abs(op.material_limit) > 1e-12:
            lo, hi = setup.stock.bounds
            blank = box(lo[0], lo[1], hi[0], hi[1])
            limit = blank.buffer(op.material_limit, join_style=BufferJoinStyle.mitre)
            if limit.is_empty:
                raise ValueError(f"{op.name}: material boundary limit removes the whole blank")
            if op.material_limit > 0:
                # Only where the selection itself reaches the blank's edge.
                beyond = limit.difference(blank).intersection(
                    region.buffer(op.material_limit + 1e-6, join_style=BufferJoinStyle.mitre)
                )
                region = region.union(beyond).buffer(0)
            else:
                region = region.intersection(limit)
        centre = region.buffer(-run.radius, join_style=BufferJoinStyle.mitre)
        if centre.is_empty:
            raise ValueError(
                f"{op.name}: the selected area is too small for this tool "
                "(the cutter's edge stays inside the selection)"
            )
        return centre

    def generate(self, run, selection, planning):
        if run.op.strategy in ROTARY_STRATEGIES:
            raise ValueError(
                f"{run.op.name}: its cutting strategy is for 4-axis work; choose a three-axis one, or the CAM 4 Axis "
                "workflow"
            )

        op, ctx, job = run.op, planning.ctx, planning.job
        region, surface_top = prepare_surface(run, selection, planning)
        region = self.centre_region(run, region, planning)
        surface = drop_surface(run, region, planning)
        floors = [
            (
                box(lo[0], lo[1], hi[0], hi[1]).buffer(run.radius + op.stock + surface.resolution),
                math.ceil(float(hi[2]) * 1000 - 1e-9) / 1000,
            )
            for lo, hi in planning.tabs
        ]
        ceiling = min(run.start, surface_top)
        simplifier = SurfaceSimplifier(float(pref(job, "cam_surface_tolerance")))
        left = planning.left(run.radius)
        if left is not None:  # after other operations: a depth of cut at a time off what they left
            return self.follow(run, (region, surface, floors, ceiling), left, planning, simplifier)
        bands = [run.depth(i) for i in range(run.count) if run.depth(i) < surface_top - 1e-6]
        produced = 0
        for z in bands:
            lines = self.band_paths(run, region, surface, floors, z, ceiling, planning, simplifier=simplifier)
            if not lines:
                continue
            low = min(float(p[:, 2].min()) for p in lines)
            # Clamp to successive floors: never drop straight to the final
            # surface through uncleared material above it.
            run.add_layer(
                planning, [Path("cut", p, width=run.diameter) for p in lines], low, min(run.step, run.start - z), 0
            )
            produced += 1
        if not produced:
            raise ValueError(
                f"{op.name}: no model surface below Start Z{run.start:g} that the cutter can reach in the "
                "selected area. Check Start/End Z and the tool diameter."
            )
        ctx.log(
            f"  {op.name}: Contour, {produced} depth-limited surface passes, "
            f"maximum depth per pass {run.step:g} mm, Z{run.start:g} to Z{run.end:g}"
        )

    def follow(self, run, where, left, planning, simplifier):
        """A Contour after other operations: each pass goes a depth of cut below what is left (the first below
        what the earlier passes left, as low as this cutter's tip comes on it), never below the model or End Z,
        until nothing is left above the model. A pass lifts over stretches with nothing to cut longer than
        FOLLOW_GAP_DIAMETERS cutter diameters and carries on, in the order of its strategy.
        """
        region, surface, floors, ceiling = where
        op = run.op
        rest = left.rest(run.radius)
        gap = FOLLOW_GAP_DIAMETERS * run.diameter
        produced, cut_length, air_length = 0, 0.0, 0.0
        for k in range(1, FOLLOW_PASSES + 1):

            def lift(xy, depth=k * run.step):
                return np.minimum(rest(xy), ceiling) - depth

            def before(xy, depth=(k - 1) * run.step):
                return np.minimum(rest(xy), ceiling) - depth

            lines = self.band_paths(
                run, region, surface, floors, run.end, ceiling, planning, simplifier=simplifier, lift=lift
            )
            pieces, cut, air = cutting_pieces(lines, before, gap, surface.resolution, run.diameter)
            if not pieces:
                break
            cut_length, air_length = cut_length + cut, air_length + air
            low = min(float(p[:, 2].min()) for p in pieces)
            run.add_layer(planning, [Path("cut", p, width=run.diameter) for p in pieces], low, run.step, 0)
            produced += 1
        if not produced:
            raise ValueError(
                f"{op.name}: nothing is left above the model in the selected area after the operations before it"
            )
        planning.log(
            f"  {op.name}: Contour on what the operations before it left, {produced} passes of at most "
            f"{run.step:g} mm; {air_length:,.0f} mm with nothing to cut lifted over, {cut_length:,.0f} mm kept"
        )
