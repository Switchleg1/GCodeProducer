"""Wall-parallel CAM clearing with topology-aware cutter-centre regions.

Shapely/GEOS offsets split/merge contours where advancing fronts meet walls
or islands. Unlike independent polygon offsets, this cannot knowingly route a
closed clearing loop through an island when a square meets a circle.
Output remains polygonal G1 paths from STL, not fitted controller arcs.
"""

from __future__ import annotations

from gcodeproducer.core.cam.cam_constants import DIRECTIONS, MAX_MOVES, MEETING_OVER, MEETING_SHARE, MEETING_SHORTEST
import numpy as np
from shapely.geometry import Polygon, LineString, Point
from shapely.prepared import prep
from shapely import BufferJoinStyle, contains_xy, segmentize
from shapely.ops import nearest_points
from gcodeproducer.core.geometry.kernel import signed_orient
from gcodeproducer.core.geometry.kernel import slice_z
from shapely.geometry import MultiPoint
from shapely.ops import unary_union


def direction_for(job, operation=None):
    """The cutting direction of an operation: its own, or the machine's when it says 'machine'."""
    value = getattr(operation, "cut_direction", "machine")
    if value == "machine":
        value = job.m("cut_direction", "climb")
    if value not in DIRECTIONS:
        raise ValueError(f"Unknown cutting direction '{value}'")
    return value


def orient_contour(points, direction, *, material_inside, index=0):
    """M3 spindle: climb CW around retained islands, CCW inside pocket walls.

    material_inside identifies the retained/uncut side of this boundary, not
    input winding. Meander alternates absolute CCW/CW winding between loops.
    This specifies contour handedness, not constant tool engagement.
    """
    ccw = not material_inside
    if direction == "conventional":
        ccw = not ccw
    elif direction == "meander":
        ccw = index % 2 == 0
    return signed_orient(np.asarray(points, float), ccw=ccw)


def pocket_region(loops):
    """The region enclosed by closed loops, nested loops alternating (a loop inside another is an island); overlapping
    loops are refused.
    """
    region = Polygon()
    polygons = []
    for loop in loops:
        p = Polygon(loop)
        if not p.is_valid or p.area <= 1e-9:
            raise ValueError("Pocket boundary is invalid or self-intersecting; repair/reselect geometry")
        if not any(p.equals(q) for q in polygons):
            polygons.append(p)
    # Match the nesting/even-odd convention used by the other CAM stages.
    for i, p in enumerate(polygons):
        for q in polygons[:i]:
            if p.overlaps(q):
                raise ValueError("Pocket boundaries overlap without nesting; select separate closed regions")
        region = region.symmetric_difference(p)
    if region.is_empty or not region.is_valid:
        raise ValueError("Pocket has no valid closed removal region")
    return region


def part_section(mesh, depths, clearance=0.0):
    """Union of valid part cross-sections sampled just above each depth (even-odd nesting).

    Conservative: protects part material anywhere in the sampled depth range.
    Polygons that fail to form valid rings are dilated point sets, never dropped.
    """

    sections = []
    for z in sorted(set(float(d) for d in depths)):
        region = Polygon()
        for loop in slice_z(mesh, z + 1e-4):
            loop = np.asarray(loop, float)
            if len(loop) < 3:
                continue
            p = Polygon(loop)
            if not p.is_valid:
                p = p.buffer(0)
                if p.is_empty:
                    p = MultiPoint(loop).convex_hull
            region = region.symmetric_difference(p)
        if not region.is_empty:
            sections.append(region.buffer(0))
    union = unary_union(sections) if sections else Polygon()
    return union.buffer(clearance, join_style=BufferJoinStyle.round) if clearance > 0 and not union.is_empty else union


def overcut_region(region, overcut, protected, limit=None):
    """Grow a pocket region into void material only: never into the part section."""
    if overcut <= 0:
        return region
    grown = region.buffer(overcut, join_style=BufferJoinStyle.round)
    if limit is not None:
        grown = grown.intersection(limit)
    if protected is not None and not protected.is_empty:
        grown = grown.difference(protected)
    result = region.union(grown).buffer(0)
    if result.is_empty or not result.is_valid:
        raise ValueError("Overcut produced no valid removal region")
    return result


def _polygons(region):
    if region.geom_type == "Polygon":
        return [region]
    return [p for p in getattr(region, "geoms", ()) if p.geom_type == "Polygon"]


def boundary_paths(region, direction, start_index=0):
    """(points, is_island) contours, in deterministic area order."""
    result = []
    for poly in sorted(_polygons(region), key=lambda p: (-p.area, p.bounds)):
        # Outer region boundary: retained material outside. Holes: retained inside.
        rings = [(poly.exterior, False)] + [(r, True) for r in poly.interiors]
        for ring, island in rings:
            points = np.asarray(ring.coords, float)[:-1]
            if len(points) < 3:
                continue
            points = orient_contour(points, direction, material_inside=island, index=start_index + len(result))
            result.append((points, island))
    return result


def machining_areas(paths, kind, region=None):
    """Group all paths of a connected pocket region, or each independent non-pocket path.

    An annulus (outer ring plus island) is ONE area, as are its inward offset
    fronts even if they later split. Overcut can merge two pockets into one
    region. Preserve generated ordering within each area. Do not group by
    touching cutter sweeps: neighbouring offset contours naturally overlap.
    """
    if kind != "pocket":
        return [[p] for p in paths]
    # Spatial order avoids tiny area differences in tessellated copies changing
    # which of otherwise identical pockets is visited first.
    components = sorted(_polygons(region), key=lambda p: p.bounds)
    grouped = [[] for _ in components]
    for path in paths:
        # Cutter centres are inside their component, including raster endpoints
        # and boundary contours (allow only GEOS roundoff at the boundary).
        point = Point(np.asarray(path.points)[0, :2])
        matches = [i for i, poly in enumerate(components) if poly.distance(point) < 1e-6]
        if len(matches) != 1:
            raise ValueError("Pocket path cannot be assigned to a unique machining area")
        grouped[matches[0]].append(path)
    return [group for group in grouped if group]


def _nearest_seam(points, position):
    """Rotate/insert a seam at the nearest point on a closed loop, preserving winding."""
    p = np.asarray(points, float)
    delta = np.roll(p, -1, axis=0) - p
    length2 = (delta * delta).sum(axis=1)
    u = np.clip(((position - p) * delta).sum(axis=1) / np.maximum(length2, 1e-20), 0, 1)
    nearest = p + u[:, None] * delta
    distance2 = ((nearest - position) ** 2).sum(axis=1)
    i = int(np.argmin(distance2))
    if u[i] < 1e-9:
        phased = np.roll(p, -i, axis=0)
    elif u[i] > 1 - 1e-9:
        phased = np.roll(p, -(i + 1), axis=0)
    else:
        phased = np.vstack((nearest[i], p[i + 1 :], p[: i + 1]))
    return float(distance2[i]), phased


def link_contours(contours, loops, radius, allowance, direction, enabled=True, region=None, after=None):
    """Nearby loops with short, region-checked same-Z cutting links.

    The caller must reset links at every depth/operation/tool boundary. A link
    stays in the complete cutter-centre region (including radial allowance),
    not merely the XY box. If no direct visible link exists, retract instead
    of crossing an island, wall or disconnected gap. This is not cleared-stock
    routing: a feed link may intentionally cut remaining material.

    after, if given, holds for each loop the loops (by index) that must be
    cut before it (see contour_pocket): the nearest loop is then chosen among
    those whose turn has come.
    """
    if not contours:
        return []
    region = pocket_region(loops) if region is None else region
    centre = region.buffer(-(radius + allowance), join_style=BufferJoinStyle.round)
    # Only a sub-micron tolerance for GEOS boundary roundoff, not extra clearance.
    valid = prep(centre.buffer(1e-7))
    remaining = {i: np.asarray(p, float) for i, p in enumerate(contours)}
    first = remaining.pop(0)
    done = {0}
    result = [(first, False)]
    position = first[0]  # completed closed loop returns to its seam
    while remaining:
        ready = [i for i in remaining if after is None or after[i] <= done] or list(remaining)
        candidates = []
        for i in ready:
            distance, phased = _nearest_seam(remaining[i], position)
            candidates.append((distance, i, phased))
        candidates.sort(key=lambda c: (c[0], c[1]))
        chosen = candidates[0]
        permitted = False
        if enabled:
            for candidate in candidates:
                endpoint = candidate[2][0]
                segment = Point(endpoint) if candidate[0] < 1e-18 else LineString((position, endpoint))
                if valid.covers(segment):
                    chosen, permitted = candidate, True
                    break
        _, index, phased = chosen
        remaining.pop(index)
        done.add(index)
        if direction == "meander":
            phased = signed_orient(phased, ccw=len(result) % 2 == 0)
            _, phased = _nearest_seam(phased, position)
        result.append((phased, permitted))
        position = phased[0]
    return result


def meeting_passes(poly, spacing, radius, deeper=None):
    """Closed passes along the middle of the band between a front's outer ring and each of its holes.

    The contours of a pocket with an island come in from the outer wall and
    out from the island. The wall's family is cut first, ring after ring;
    when the island's is begun, its first ring has the whole band left
    between the two on one side and uncut stock on the other: up to two
    stepovers wide, twice what was asked, where every other ring takes one. A
    pass along the middle of that band, cut between the two, halves it: the
    pass and the ring after it each take half the band.

    ``poly`` is one polygon of one offset level and ``deeper`` what the
    next level keeps. Returned per hole (by its index among the interiors):
    the passes for the stretches of that hole where the band to the outer
    ring is wider than MEETING_OVER stepovers, no wider than the cutter, and
    has none of the next level in its middle. Narrower needs nothing, and
    wider has room for the next level's rings (contour_pocket leaves out what
    the next level would put in a band the cutter spans). A pass goes all the way round
    where (nearly) the whole ring needs it; a shorter stretch is run out and
    back. With a stepover under 50 % a band can be up to a cutter wide, and
    the two halves then up to 50 % each.

    The band between two islands gets none: neither side of it is cleared
    when the first ring comes to it, so whichever pass goes first is a slot.
    """
    passes = {}
    outer = LineString(poly.exterior.coords)
    for j, hole in enumerate(poly.interiors):
        ring = segmentize(LineString(hole.coords), spacing / 2)
        here = np.asarray(ring.coords)[:-1]
        across = np.array([nearest_points(Point(q), outer)[1].coords[0] for q in here])
        width = np.linalg.norm(across - here, axis=1)
        wanted = (width > MEETING_OVER * spacing) & (width <= 2 * radius + 1e-6)
        middle = (here + across) / 2
        if deeper is not None and not deeper.is_empty:
            wanted &= ~contains_xy(deeper, middle[:, 0], middle[:, 1])
        if wanted.mean() >= MEETING_SHARE:
            passes[j] = [middle]
            continue
        if not wanted.any():
            continue
        # Stretches of the ring that need it, each run out and back along the middle of its band.
        start = int(np.argmin(wanted))  # begin at a point outside every stretch
        run, found = [], []
        for i in [*np.roll(np.arange(len(here)), -start), None]:
            if i is not None and wanted[i]:
                run.append(middle[i])
                continue
            if len(run) > 2 and LineString(run).length >= MEETING_SHORTEST * spacing:
                found.append(np.asarray(run + run[-2:0:-1]))
            run = []
        if found:
            passes[j] = found
    return passes


def contour_pocket(loops, radius, allowance, stepover, direction, log=None, region=None, after=None):
    """Successive inward offsets of the whole pocket, including island fronts.

    Return closed XY loops. Fronts split into mixed-shape loops as islands meet
    the outside wall. At most 50% diameter spacing avoids a central uncut strip
    when two offset fronts disappear between consecutive sampled distances.
    Where the fronts from a wall and an island meet, a pass is added along the
    middle of the band between them (meeting_passes), and a speck of a front
    that the ring round it has already swept is left out.

    after, if a list, receives for each loop the set of loops (by index) that
    must be cut before it, so that every loop finds the ground beside it
    cleared and takes one stepover (link_contours keeps to it):

    - an outer ring comes after the outer ring one level out that encloses it;
    - a ring round an island comes after its front's outer ring, after
      everything deeper inside that front, and after the middle pass of its
      band: the island's family is cut from the middle of the pocket back
      towards the island.

    The loops are returned in an order that already keeps to this.
    """
    if not 0 < stepover <= 100:
        raise ValueError("Pocket stepover must be between 0 and 100 percent")
    if radius <= 0 or allowance < 0:
        raise ValueError("Pocket tool radius must be positive and stock allowance nonnegative")
    region = pocket_region(loops) if region is None else region
    inset = radius + allowance
    centre = region.buffer(-inset, join_style=BufferJoinStyle.round)
    if centre.is_empty:
        raise ValueError("Pocket is too small for this tool and stock allowance")
    requested = 2 * radius * stepover / 100
    spacing = min(requested, radius)
    if requested > spacing + 1e-9 and log:
        log("  contour pocket stepover capped at 50% to cover meeting offset fronts")
    levels = []  # per level: [(polygon, index of its outer ring, {hole: index}, {hole: [indices of middle passes]})]
    result, vertices = [], 0
    rules = []

    def add(points, island, needs):
        nonlocal vertices
        vertices += len(points)
        if vertices > MAX_MOVES["pocket"]:
            raise ValueError("Contour pocket has too many vertices; increase stepover or simplify geometry")
        result.append(orient_contour(points, direction, material_inside=island, index=len(result)))
        rules.append(set(needs))
        return len(result) - 1

    for k in range(10000):
        front = centre if k == 0 else centre.buffer(-k * spacing, join_style=BufferJoinStyle.round)
        if front.is_empty or front.area < 1e-9:
            break
        polys = sorted(_polygons(front), key=lambda p: (-p.area, p.bounds))
        if k and radius - spacing > 1e-6:
            # The ring one level out is a stepover away all round and sweeps a cutter radius: a part of
            # this level no deeper than the difference is cut by it already.
            polys = [p for p in polys if not p.buffer(-(radius - spacing)).is_empty]
        level = []
        for poly in polys:
            points = np.asarray(poly.exterior.coords, float)[:-1]
            if len(points) < 3:
                continue
            parent = None
            if levels:
                inside = poly.representative_point()
                parent = next((q for q in levels[-1] if q[0].contains(inside)), None)
            level.append([poly, add(points, False, [] if parent is None else [parent[1]]), {}, {}, parent, []])
        if not level:
            break
        levels.append(level)
    else:
        raise ValueError("Contour pocket needs too many offset passes; increase stepover")
    # Everything deeper inside each front: its children's outer rings and, added below, their islands' rings.
    for k in range(len(levels) - 1, -1, -1):
        kept = unary_union([record[0] for record in levels[k + 1]]) if k + 1 < len(levels) else None
        for record in levels[k]:
            poly, outer, holes, middles, parent, deeper = record
            needs = {outer, *deeper}
            for j, found in meeting_passes(poly, spacing, radius, kept).items():
                middles[j] = [add(points, False, needs) for points in found]
            for j, hole in enumerate(poly.interiors):
                points = np.asarray(hole.coords, float)[:-1]
                if len(points) >= 3:
                    holes[j] = add(points, True, needs | set(middles.get(j, ())))
            if parent is not None:
                parent[5].extend([outer, *deeper, *holes.values(), *(i for found in middles.values() for i in found)])
    if not result:
        raise ValueError("No wall-parallel pocket paths could be generated")
    if after is not None:
        after[:] = rules
    return result
