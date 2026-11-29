"""The area a Pocket removes, built one way for the flat Pocket and the one limited by the model surface."""

from __future__ import annotations

import math

from shapely import BufferJoinStyle
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from gcodeproducer.core.cam.paths import overcut_region, part_section, pocket_region
from gcodeproducer.core.cam.surface_paths import selection_region


def validate_overcut(op):
    """Raise unless the operation's Overcut is a finite, non-negative length."""
    if op.overcut < 0 or not math.isfinite(op.overcut):
        raise ValueError(f"{op.name}: overcut must be finite and zero or positive")


def clearing_part_section(run, planning):
    """The part's cross-sections at every depth of the run (and at the tab tops), merged: what a clearing region must
    keep out of.
    """
    depths = [run.depth(i) for i in range(run.count)] + [run.start]
    depths.extend(
        math.ceil(float(hi[2]) * 1000 - 1e-9) / 1000 for _, hi in planning.tabs if run.end < hi[2] < run.start
    )
    # The path's cutter offset already leaves roughing clearance on part walls.
    return part_section(planning.job.mesh, depths)


def apply_overcut(region, op, protected, limit, ctx):
    """The region grown by the operation's Overcut into void material, keeping out of the part and inside the limit;
    logs the area added.
    """
    grown = overcut_region(region, op.overcut, protected, limit)
    ctx.log(
        f"  {op.name}: overcut {op.overcut:g} mm into void material adds "
        f"{grown.area - region.area:.1f} mm\u00b2 (part sections protected, "
        f"material limit {op.material_limit:+g} mm)"
    )
    return grown


def blank_limit(op, setup):
    """(blank outline, the outline the cutter centre region is kept inside), or (None, None) without a blank.

    Clearing paths are inset from every boundary by the cutter radius plus
    the stock to leave. At the blank edge that stock protects nothing, so the
    limit is the blank grown by it, and by the material boundary setting: the
    cutter's outer edge then lands at blank edge + material limit (0 touches,
    -1 leaves 1 mm, +1 passes beyond).
    """
    if not setup.stock.allocated:
        return None, None
    lo, hi = setup.stock.bounds
    blank = box(lo[0], lo[1], hi[0], hi[1])
    grow = op.material_limit + op.stock
    limit = blank.buffer(grow, join_style=BufferJoinStyle.mitre) if abs(grow) > 1e-12 else blank
    if limit.is_empty:
        raise ValueError(f"{op.name}: material boundary limit removes the whole blank")
    return blank, limit


def pocket_area(run, selection, planning, *, by_model, region=None):
    """(removal region, limit, blank) of a Pocket: selection, material boundary and Overcut applied.

    by_model: the model surface limits the cut depth by depth (its shadow is
    taken out later, per depth), so the region is the selected outline, and
    overlapping outlines merge; ``region`` is then that outline, already
    built. Otherwise the region is final: a selection on the material takes
    the blank less the part's sections, and it is clipped to the limit.
    """
    op, setup, ctx = run.op, planning.setup, planning.ctx
    validate_overcut(op)
    if not math.isfinite(op.material_limit):
        raise ValueError(f"{op.name}: material boundary limit must be finite")
    blank, limit = blank_limit(op, setup)
    if by_model:
        region = selection_region(selection.loops, ctx.log, op.name) if region is None else region
        if op.overcut > 0:
            # Expand the selected boundary, not the per-depth holes left by part shadow or tabs.
            region = apply_overcut(region, op, clearing_part_section(run, planning), limit, ctx)
        return region, limit, blank
    stock_loops = selection.edge_loops(selection.stock_edges) if selection.stock_edges else []
    region = pocket_region(stock_loops if stock_loops else selection.loops)
    protected = None
    if op.overcut > 0 or selection.stock_edges:
        protected = clearing_part_section(run, planning)
    if selection.stock_edges:
        # Material references define the exterior removal envelope, never permission
        # to machine through the model or automatically bore its internal holes.
        # Fill section holes conservatively; use a separate part-selected operation
        # for those features. Part references can still supply the end Z.
        sections = [protected] if protected.geom_type == "Polygon" else list(getattr(protected, "geoms", ()))
        protect = [Polygon(p.exterior) for p in sections if p.geom_type == "Polygon"]
        # Selected part rims/face footprints are retained inner boundaries,
        # not just depth hints. Honour them even above/below that model rim.
        protect.extend(pocket_region([loop]) for loop in selection.edge_loops(selection.keep_edges))
        protected = unary_union(protect)
        region = (limit if limit is not None else region).difference(protected).buffer(0)
        if region.is_empty:
            raise ValueError(f"{op.name}: no material outside the protected part at these depths")
        ctx.log(f"  {op.name}: material-boundary pocket; part sections protected")
    if op.overcut > 0:
        region = apply_overcut(region, op, protected, limit, ctx)
    elif limit is not None and not limit.covers(region):
        region = region.intersection(limit).buffer(0)
        if region.is_empty:
            raise ValueError(f"{op.name}: material boundary limit removes the whole pocket")
    return region, limit, blank
