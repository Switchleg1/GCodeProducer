"""Adaptive clearing for the application: wavefront plans as CAM paths for one depth."""

from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LinearRing, LineString

from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.cam.cam_constants import RAMP_ANGLE
from gcodeproducer.core.cam.operation import Operation
from shapely.affinity import scale
from .level_summary import LevelSummary
from .planner import clear_pocket
from .stroke import Stroke
from .timing import machine_time
from .wavefront_constants import (
    PLANNED_RADIUS,
    WALL_HOOKS,
    MIRROR_FOR_CLIMB,
    END_ALLOWANCE,
    MATERIAL_REACH,
    WAVEFRONT_LEFT_MM2,
    WAVEFRONT_SIMPLIFY,
    STEPOVER_SHARES,
    STEPOVER_FLOOR,
    STEPOVER_FLOOR_SHARE,
    SPIRAL_SHARE,
    SPIRAL_LARGEST,
)
import pickle
from concurrent.futures import BrokenExecutor
from functools import partial
from gcodeproducer.core.fdm.layer_threads import process_pool


def engagement_width(op):
    """The operation's sampled width limit as a share of the cutter diameter (its stepover)."""
    width = op.stepover / 100
    if not math.isfinite(width) or not 0.001 <= width <= 1.0:
        raise ValueError(f"{op.name}: Adaptive stepover (the engagement limit) must be between 0.1 and 100%")
    return width


def stepover_ladder(diameter, limit):
    """(stepovers a front may advance by in mm, largest first; widest spiral lap spacing in mm).

    On a straight front the engaged width is the stepover, so the largest
    useful stepover is the limit's width (limit x diameter) and the rest are
    shares of it for fronts that curve round the cutter. A fixed list in mm
    suited one cutter and one limit: with a 4 mm cutter it stopped at 1 mm
    (25 %) and the spiral at 0.5 mm (12.5 %), so 25 % and 40 % cut the same
    spiral, and at 10 % six stepovers too large to pass were tried first.
    """
    width = float(limit) * float(diameter)
    floor = min(STEPOVER_FLOOR, STEPOVER_FLOOR_SHARE * width)
    steps = []
    for share in STEPOVER_SHARES:
        step = round(max(floor, share * width), 4)
        if not steps or step < steps[-1] - 1e-9:
            steps.append(step)
    spiral = min(width, max(min(SPIRAL_LARGEST, width), SPIRAL_SHARE * width))
    return tuple(steps), spiral


def clear_as_the_application_does(
    pocket, diameter, limit, *, material=None, depth_step=1.0, lead_angle=RAMP_ANGLE, direction="climb"
):
    """clear_pocket with the settings the application uses: (strokes, residual, report, mirrored).

    The one place those settings are chosen: plan_level (the application) and
    tools/benchmark_shapes.py (the table a change to a constant is judged on)
    both come through here.

    The planner keeps the stock on the left of each cut. With an M3
    (clockwise) spindle that is conventional milling; climb keeps it on the
    right. Planning the mirror image and mirroring the result back turns
    every cut, spiral and helix the other way and keeps all its geometry.
    Meander cuts each front from whichever end is nearer (both hands; not for
    metals that gall).
    """
    # Planned at the cutter size the planner's lengths were tuned for, and scaled back: see wavefront_constants.
    size = PLANNED_RADIUS / (diameter / 2)
    same = abs(size - 1.0) < 1e-9
    mirror = MIRROR_FOR_CLIMB if direction != "conventional" else not MIRROR_FOR_CLIMB

    def flip(shape, back=False):
        k = 1.0 if same else (1 / size if back else size)
        return scale(shape, xfact=-k if mirror else k, yfact=k, origin=(0.0, 0.0)) if mirror or not same else shape

    stepovers, spiral_largest = stepover_ladder(2 * PLANNED_RADIUS, limit)
    strokes, residual, report = clear_pocket(
        flip(pocket),
        PLANNED_RADIUS,
        limit=limit,
        # The setting is a width: across the cutter, square to its travel. A thin crescent in a corner
        # or a wedge where a front meets the wall touches a wide angle but little width, and an angle
        # limit refused those at every stepover.
        measure="width",
        stepovers=stepovers,
        spiral_largest=spiral_largest,
        relief=True,
        material=None if material is None else flip(material),
        top=0.0,
        depth=-depth_step * (1.0 if same else size),
        lead_angle=lead_angle,
        end_allowance=END_ALLOWANCE,
        wall_pull_back=WALL_HOOKS,
        wall_profile=WALL_HOOKS,
        leave_wall_crescents=not WALL_HOOKS,
        both_ways=direction == "meander",
    )
    if not same:
        report = report.resized(1 / size)
    if mirror or not same:
        k, side = (1.0 if same else 1 / size), (-1.0 if mirror else 1.0)
        strokes = [
            Stroke(s.kind, [(side * k * q[0], k * q[1]) for q in s.points], s.stepover_mm * k, s.peak_deg)
            for s in strokes
        ]
        for entry in report.entries:
            entry["helix_xyz"] = [(side * q[0], *q[1:]) for q in entry["helix_xyz"]]
        residual = flip(residual, back=True)
    if not same:
        report.machine_time = machine_time(strokes, report.islands, top=report.top_mm, depth=report.depth_mm)
    return strokes, residual, report, mirror


def plan_level(op, region, diameter, material=None, depth_step=None, direction="climb", stock_applied=False):
    """Plan one depth: (paths, summary). A plain function of picklable arguments, for worker processes.

    Every stay-down chain of cuts and links is one path. A path that begins at
    a start leads with the last lap of its helix orbit as a closed contour, so
    the lead planner ramps down on the orbit the plan's contact checks
    assumed, and the chain follows it without lifting. Stock to leave
    (op.stock) is kept from every wall, unless stock_applied: the caller has
    already kept it from the part only, and the region's other edges are walls
    the cutter's edge may come right up to.
    """
    radius = diameter / 2
    pocket = region.buffer(-op.stock) if op.stock and not stock_applied else region
    if material is not None and not material.is_empty:
        # Where the pocket reaches past the material (an overcut past the blank edge), work only
        # up to where the cutter just leaves it: the cutter centre may go a cutter radius past the
        # material's edge, and the fronts end there as at a wall instead of crossing strips of air.
        pocket = pocket.intersection(material.buffer(2 * radius + MATERIAL_REACH, quad_segs=16))
    if pocket.is_empty or pocket.buffer(-radius).is_empty:
        raise ValueError(f"{op.name}: pocket is too small for this tool")
    limit = engagement_width(op)
    strokes, residual, report, mirror = clear_as_the_application_does(
        pocket,
        diameter,
        limit,
        material=material,
        depth_step=depth_step or op.stepdown,
        lead_angle=op.lead_angle,
        direction=direction,
    )
    leads = {entry["stroke"]: np.asarray(entry["helix_xyz"], float) for entry in report.entries}
    paths, chain, after = [], [], [None]

    def flush():
        if len(chain) > 1:
            line = LineString(chain).simplify(WAVEFRONT_SIMPLIFY)
            path = Path("cut", np.asarray(line.coords, float), width=diameter)
            if after[0] is not None:
                path.stay_down, path.stay_down_from = True, after[0]
            paths.append(path)
        chain.clear()
        after[0] = None

    for index, stroke in enumerate(strokes):
        points = [tuple(q) for q in stroke.points]
        if not chain or math.dist(chain[-1], points[0]) > 1e-6 or index in leads:
            flush()
            helix = leads.get(index)
            if helix is not None and len(helix):
                # The last lap of the helix, as a closed contour the lead planner ramps down on;
                # the cuts then follow at depth without lifting.
                lap = helix[np.isclose(helix[:, 2], helix[-1, 2]), :2]
                if len(lap) > 2 and math.dist(lap[0], lap[-1]) < 1e-6:
                    lap = lap[:-1]
                if len(lap) > 2:
                    # Round the same way as the spiral that follows (counter-clockwise for climb), so the
                    # cutter carries straight on from the orbit into the spiral instead of reversing.
                    if LinearRing(lap).is_ccw != mirror:
                        lap = np.vstack((lap[:1], lap[:0:-1]))
                    paths.append(Path("cut", np.asarray(lap, float), closed=True, width=diameter))
                    after[0] = tuple(float(v) for v in lap[0])
                    if math.dist(lap[0], points[0]) > 1e-6:
                        chain.append(tuple(lap[0]))
        if chain and math.dist(chain[-1], points[0]) < 1e-9:
            points = points[1:]
        chain.extend(points)
    flush()
    summary = LevelSummary(
        left_mm2=report.reachable_residual_mm2,
        wall_mm2=report.wall_crescents_mm2,
        stop=report.stop,
        fronts=report.front_arcs,
        corner_moves=report.corners["visits"],
        width_limit=limit,
        seconds=report.seconds,
    )
    return paths, summary


def plan_levels(op, levels, diameter, direction="climb", stock_applied=False):
    """plan_level for each (region, material, depth step) in levels, in worker processes when there are several.

    Returns the results in order; an exception is returned in place of a
    result, so one level that cannot be planned does not stop the others.
    """

    work = partial(_plan_level_safely, op, diameter, direction, stock_applied)
    pool = process_pool() if len(levels) > 1 else None
    if pool is None:
        return [work(level) for level in levels]
    try:
        return list(pool.map(work, levels))
    except (BrokenExecutor, OSError, pickle.PicklingError):
        # The pool itself failed (a worker died, or the work could not be sent): plan here instead.
        # An error in planning a level is not caught here: it comes back as that level's result.
        return [work(level) for level in levels]


def _plan_level_safely(op, diameter, direction, stock_applied, level):
    region, material, depth_step = level
    try:
        return plan_level(op, region, diameter, material, depth_step, direction, stock_applied)
    except ValueError as exc:
        return exc


def wavefront_paths(
    op,
    region,
    diameter,
    direction,
    log=None,
    *,
    material=None,
    cutting=None,
    tool_type="endmill",
    tabs=False,
    depth_step=None,
    warn=None,
    depth_label="",
    planned=None,
    stock_applied=False,
):
    """XY cut paths for one planar region, for the normal CAM lead, feed and depth planner.

    See plan_level. planned, if given, is plan_level's result for exactly these
    arguments, worked out ahead (several depths at once in worker processes).
    The limit is the sampled engaged width (op.stepover, percent
    of the cutter diameter), measured square to the cutter's travel. Stock the
    plan cannot reach is reported as an incomplete, debug-only result, never
    silently left.
    """
    if tabs or tool_type != "endmill" or Operation.lead_mode(op.lead_in) == "none" or not op.stay_down:
        raise ValueError(
            f"{op.name}: Adaptive clearing requires a flat endmill, lead-in and stay-down, "
            "and does not support this tab-protected area. No contour fallback was generated."
        )
    engagement_width(op)
    if planned is None:
        planned = plan_level(op, region, diameter, material, depth_step, direction, stock_applied)
    if isinstance(planned, Exception):
        raise planned
    paths, summary = planned
    left = summary.left_mm2
    where = f" at {depth_label}" if depth_label else ""
    if left > WAVEFRONT_LEFT_MM2:
        message = (
            f"DEBUG ONLY — incomplete adaptive clearing: {op.name}{where} left {left:.3f} mm² of "
            f"reachable stock ({summary.stop}, {summary.fronts} fronts). "
            "Partial toolpath; do not run on a machine."
        )
        if not paths or warn is None:
            raise ValueError(message)
        warn(message)
    elif log:
        log(
            f"  {op.name}: Adaptive (wavefront) clearing{where}: {summary.fronts} fronts, "
            f"{summary.corner_moves} corner moves, {len(paths)} entries or lifts, "
            f"width limit {100 * summary.width_limit:g} % of the cutter, {left:.2f} mm² left, "
            + (
                f"{summary.wall_mm2:.1f} mm² along the walls (Overcut clears it at the blank edge), "
                if summary.wall_mm2
                else ""
            )
            + f"planned in {summary.seconds:.1f} s"
        )
    return paths
