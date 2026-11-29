"""Wavefront clearing of a planar pocket, and of a pocket in levels."""

from dataclasses import replace
import math

from .pocket_clearing import PocketClearing
from .wavefront_constants import STEPOVERS


def clear_pocket(
    pocket,
    radius,
    *,
    limit=60.0,
    sample_step=0.1,
    stepovers=STEPOVERS,
    blend=3.0,
    islands=None,
    placement="lobes",
    wall_pull_back=True,
    wall_profile=True,
    trace=None,
    top=0.0,
    depth=-2.0,
    lead_angle=2.5,
    time_budget=None,
    smooth_links=True,
    material=None,
    measure="angle",
    end_allowance=None,
    rest_finish=True,
    leave_wall_crescents=False,
    both_ways=False,
    spiral_largest=None,
    relief=False,
):
    """Return (strokes, residual, report) for one target plane.

    both_ways: cut an open front from whichever end is nearer the cutter
    (stock on the left from one end, on the right from the other), so it is
    never travelled back over cut ground just to start from the same end.

    The stock starts as the whole pocket, or as the part of it inside
    material where earlier cuts or levels already removed some. limit is
    the largest contact angle in degrees, or with measure='width' the largest
    engaged width as a share of the cutter diameter (see contact.cut).
    end_allowance, as (mm, factor), lets each front's first and last mm reach
    factor times the limit (see contact.cut).

    relief: a front usually meets the stock in several stretches (the band it
    advances into, and lumps earlier passes left near it). Where one stretch
    cuts wider than the limit, ease that stretch back toward cleared ground
    (relief.relieve), or leave its stock standing for a later front, instead
    of refusing the whole front and cutting all of it at a smaller stepover.
    Width limits only.

    stepovers are the distances (mm, largest first) a front may advance by;
    spiral_largest the widest lap spacing of the spiral round an entry. Both
    default to fixed values that suit a 2 mm cutter; the application derives
    them from the cutter and the limit (app_paths.stepover_ladder).
    """
    return PocketClearing(
        pocket,
        radius,
        limit=limit,
        sample_step=sample_step,
        stepovers=stepovers,
        blend=blend,
        islands=islands,
        placement=placement,
        wall_pull_back=wall_pull_back,
        wall_profile=wall_profile,
        trace=trace,
        top=top,
        depth=depth,
        lead_angle=lead_angle,
        time_budget=time_budget,
        smooth_links=smooth_links,
        material=material,
        measure=measure,
        end_allowance=end_allowance,
        rest_finish=rest_finish,
        leave_wall_crescents=leave_wall_crescents,
        both_ways=both_ways,
        spiral_largest=spiral_largest,
        relief=relief,
    ).run()


def clear_depths(pocket, radius, *, top=0.0, bottom, step_down, **options):
    """Clear a pocket in levels from top down to bottom: [(z, strokes, residual, report)].

    Levels are equal and at most step_down deep; each starts from intact
    stock at its own depth, with the floor of the level above as the top its
    helices start from. pocket is one outline for every level (a 2.5D
    pocket), or a function of Z giving each level's outline (the slices of a
    a Pocket limited by the model surface). With one outline the plan is the same at every level, so
    it is worked out once and moved down: only the helices differ in Z.
    clear_pocket options pass through.
    """
    if step_down <= 0 or bottom >= top:
        raise ValueError("expected a positive step-down and a bottom below the top")
    count = max(1, math.ceil((top - bottom) / step_down - 1e-9))
    levels, above, first = [], top, None
    for k in range(1, count + 1):
        z = top - (top - bottom) * k / count
        if callable(pocket) or first is None:
            outline = pocket(z) if callable(pocket) else pocket
            strokes, residual, report = clear_pocket(outline, radius, top=above, depth=z, **options)
            first = first or (z, above)
        else:
            z0, above0 = first
            _, strokes, residual, base = levels[0]
            shift = z - z0
            report = replace(
                base,
                top_mm=above,
                depth_mm=z,
                reused_from_mm=z0,
                seconds=0.0,
                entries=[
                    dict(entry, helix_xyz=[[x, y, hz + shift] for x, y, hz in entry["helix_xyz"]])
                    for entry in base.entries
                ],
            )
            if abs((above - z) - (above0 - z0)) > 1e-9:
                raise AssertionError("levels are meant to be equal")
        levels.append((z, strokes, residual, report))
        above = z
    return levels
