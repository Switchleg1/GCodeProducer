"""Cutter-centre regions of a wavefront pocket: starts, spirals, fronts and the cleared area."""

import math

import numpy as np
from shapely import (
    clip_by_rect,
    covers,
    dwithin,
    get_coordinates,
    get_parts,
    points,
    prepare,
    segmentize,
    shortest_line,
)
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, polylabel, split, unary_union

from gcodeproducer.core.geometry.polygon_parts import polygons
from .polyline import stretch
from .wavefront_constants import (
    ROLL_TURN,
    ROLL_BACK,
    ROLL_STEPS,
    NEAR_WALL_ROLL,
    CENTER_BUFFER_SEGMENTS,
    CUT_SEGMENTS,
    WALL_TOLERANCE,
    SLIVER,
    ELONGATED_ASPECT,
    NECK_RATIO,
    HOLED_NECK_RATIO,
    SPAN_SLACK,
    PROBE_MARGIN,
    CLEAR_SIMPLIFY,
)


def center_regions(pocket, radius, *, margin=0.0):
    """Return positive-area center components in reproducible spatial order.

    The model deliberately excludes zero-width connections. These components
    describe geometric access only, not a cleared route through live stock.
    """
    if not math.isfinite(radius) or radius <= 0 or not math.isfinite(margin) or margin < 0:
        raise ValueError("expected a positive radius and nonnegative margin")
    if pocket.geom_type not in {"Polygon", "MultiPolygon"} or not pocket.is_valid:
        raise ValueError("expected valid planar pocket polygons")
    centers = pocket.buffer(-(radius + margin), quad_segs=CENTER_BUFFER_SEGMENTS)
    return tuple(sorted((p for p in polygons(centers) if p.area > 0), key=lambda p: p.bounds))


def find_lobes(allowed, *, min_radius, step=0.25, neck_ratio=None):
    """Split a cutter-centre region at its necks: [(widest xy, distance to wall, bounds)].

    The region is shrunk in steps. A piece counts as a lobe while its widest
    spot is at least neck_ratio times the shrink that separated it, so a
    passage must be clearly narrower than the areas it joins. Round a boss a
    milder narrowing counts: fronts from one start would have to wrap round
    the boss both ways and fan out at its corners, so each wider spot on the
    way round is worth its own start.
    """
    if neck_ratio is None:
        holed = any(part.interiors for part in polygons(allowed))
        neck_ratio = HOLED_NECK_RATIO if holed else NECK_RATIO

    def widest(part):
        centre = polylabel(part, tolerance=0.05)
        return centre, centre.distance(allowed.boundary)

    whole = [
        (c, room, part.bounds)
        for part in polygons(allowed)
        if part.area > 1e-6
        for c, room in [widest(part)]
        if room >= min_radius
    ]
    best, shrink = whole, step
    limit = max((room for _, room, _ in whole), default=0.0) / neck_ratio
    while shrink <= limit:
        lobes = []
        for core in polygons(allowed.buffer(-shrink)):
            if core.area < 1e-6:
                continue
            centre, room = widest(core)
            if room >= max(min_radius, neck_ratio * shrink):
                lobes.append((centre, room, core.buffer(shrink).intersection(allowed).bounds))
        if len(lobes) > len(best):
            best = lobes
        shrink += step
    return [((c.x, c.y), room, bounds) for c, room, bounds in sorted(best, key=lambda lobe: -lobe[1])]


def choose_seeds(allowed, count=None, *, min_radius, placement="lobes"):
    """Place island centres: (xy, distance to wall).

    One island sits at the widest spot. Several are spread along the long
    axis, one third of the way in from each end for two, each snapped to the
    widest spot of its own band.
    """
    if count is not None and count < 1:
        raise ValueError("expected at least one island")
    if placement not in ("lobes", "thirds", "widest"):
        raise ValueError("unknown island placement")
    if placement == "lobes":
        lobes = find_lobes(allowed, min_radius=min_radius)
        if len(lobes) != 1:
            return [(xy, room) for xy, room, _ in (lobes if count is None else lobes[:count])]
        # One lobe: a long shape takes two islands, a squarer one a single island.
        corners = list(allowed.minimum_rotated_rectangle.exterior.coords)[:4]
        sides = sorted((math.dist(corners[0], corners[1]), math.dist(corners[1], corners[2])))
        count = count or (2 if sides[1] >= ELONGATED_ASPECT * sides[0] else 1)
        placement = "thirds"
    if count is None:
        raise ValueError("this placement needs an island count")
    if placement == "widest" and count > 1:
        seeds, remaining = [], allowed
        for _ in range(count):
            spots = [
                (c.distance(allowed.boundary), c)
                for c in (polylabel(part, tolerance=0.05) for part in polygons(remaining) if part.area > 1e-6)
            ]
            spots = [(min(room, c.distance(remaining.boundary)), room, c) for room, c in spots]
            if not spots:
                break
            free, room, c = max(spots, key=lambda spot: spot[0])
            if free < min_radius:
                break
            seeds.append(((c.x, c.y), room))
            remaining = remaining.difference(c.buffer(room))
        return seeds
    if count == 1:
        bands = [allowed]
    else:
        corners = list(allowed.minimum_rotated_rectangle.exterior.coords)[:4]
        a, b, c = corners[0], corners[1], corners[2]
        if math.dist(a, b) < math.dist(b, c):
            a, b, c = b, c, corners[3]
        length, width = math.dist(a, b), math.dist(b, c)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        vx, vy = (c[0] - b[0]) / width, (c[1] - b[1]) / width
        half = length / (2 * (count + 1))
        bands, targets = [], []
        for i in range(count):
            mid = length * (i + 1) / (count + 1)
            lo, hi = mid - half, mid + half
            slab = [
                (a[0] + ux * lo, a[1] + uy * lo),
                (a[0] + ux * hi, a[1] + uy * hi),
                (a[0] + ux * hi + vx * width, a[1] + uy * hi + vy * width),
                (a[0] + ux * lo + vx * width, a[1] + uy * lo + vy * width),
            ]
            bands.append(allowed.intersection(Polygon(slab)))
            targets.append(Point(a[0] + ux * mid + vx * width / 2, a[1] + uy * mid + vy * width / 2))
    seeds = []
    for index, band in enumerate(bands):
        best = None
        for part in polygons(band):
            if part.area < 1e-6:
                continue
            centre = polylabel(part, tolerance=0.05)
            room = centre.distance(allowed.boundary)
            if best is None or room > best[1]:
                best = (centre.x, centre.y), room
        if best is not None and count > 1 and allowed.covers(targets[index]):
            # Keep the even spacing unless a clearly wider spot exists in the band.
            room = targets[index].distance(allowed.boundary)
            if room >= 0.95 * best[1]:
                best = (targets[index].x, targets[index].y), room
        if best is not None and best[1] >= min_radius:
            seeds.append(best)
    return seeds


def spiral_out(centre, max_radius, stepover, *, chord_error=0.0025, blend=3.0, pitch=None):
    """Stock-left (clockwise) spiral from the centre, one full circle, then a roll-off inward.

    pitch, if given, is the distance between laps as a function of the radius
    (see spiral_pitch); stepover is then only the roll-off at the end.
    """
    if max_radius <= 0 or stepover <= 0:
        raise ValueError("expected a positive spiral radius and stepover")
    points, theta = [], 0.0

    def add(radius):
        points.append((centre[0] + radius * math.cos(-theta), centre[1] + radius * math.sin(-theta)))

    def advance(radius):
        return min(0.5, 2 * math.acos(max(-1.0, 1 - chord_error / max(radius, 2 * chord_error))))

    radius = 0.0
    while radius < max_radius:
        add(radius)
        step = advance(radius)
        theta += step
        radius = stepover * theta / (2 * math.pi) if pitch is None else radius + pitch(radius) * step / (2 * math.pi)
    full = theta + 2 * math.pi
    while theta < full:
        add(max_radius)
        theta += advance(max_radius)
    retreat = min(stepover, max_radius / 2)
    sweep = blend / max_radius
    end = theta + sweep
    while theta < end:
        t = 1 - (end - theta) / sweep
        add(max_radius - retreat * t * t * (3 - 2 * t))
        theta += advance(max_radius)
    return points


def spiral_pitch(cutter, spread, largest, *, scale=1.0):
    """Lap spacing as a function of radius for a spiral whose cut stays as wide as the limit.

    A spiral widens a round hole, and a cutter widening a small hole is wrapped
    by more of it than one cutting a straight wall at the same stepover. With
    the cutter centre at radius R widening the hole from rho, the material it
    meets spans an angle phi either side of straight out, cos phi =
    (rho² - R² - r²)/(2 R r). Holding phi at the limit's spread (cos phi
    given) gives rho, and the lap spacing R + r - rho: small near the centre,
    the straight-wall stepover far out. scale < 1 leaves a margin; the
    spacing is held between a twentieth of a millimetre and ``largest``.
    """

    def pitch(R):
        R = max(R, cutter)
        rho = math.sqrt(max(0.0, R * R + cutter * cutter + 2 * R * cutter * spread))
        return min(largest, max(0.05, scale * (R + cutter - rho)))

    return pitch


def clearance(allowed, stock, radius):
    """Cutter-centre positions whose whole disk is clear of live stock."""
    if stock.is_empty:
        return allowed
    return allowed.difference(stock.buffer(radius, quad_segs=CENTER_BUFFER_SEGMENTS))


def grow_clearance(clear, allowed, stock, path, radius):
    """clearance(allowed, stock, radius) after a cut along path, given it from before the cut.

    A cut only opens centre positions within two cutter radii of its path,
    and stock only ever shrinks, so the new positions are worked out stretch
    by stretch near the path and added. Recomputing the whole pocket after
    every cut took over half of the run time.
    """
    reach, stretch, length, added = 2 * radius + 0.1, [path[0]], 0.0, []
    for i in range(1, len(path)):
        stretch.append(path[i])
        length += math.dist(path[i - 1], path[i])
        if length >= 8.0 or i == len(path) - 1:
            xs, ys = zip(*stretch)
            around = box(min(xs) - reach, min(ys) - reach, max(xs) + reach, max(ys) + reach)
            near = stock.intersection(around.buffer(radius + 0.1, join_style=2))
            opened = allowed.intersection(around)
            if not near.is_empty:
                opened = opened.difference(near.buffer(radius, quad_segs=CENTER_BUFFER_SEGMENTS))
            added.append(opened)
            stretch, length = [path[i]], 0.0
    # Thinned to a micron: every cut adds the arcs of its sweep to the outline, which otherwise
    # grows to tens of thousands of points and makes each union slower than the cut itself.
    return unary_union([clear, *added]).simplify(CLEAR_SIMPLIFY)


def fronts(clear, grown, wall, *, zone=None):
    """Stock-left runs of the grown boundary that are not pocket wall: (points, closed)."""
    runs = []
    for part in polygons(grown):
        if part.area < 1e-6 or not part.intersects(clear):
            continue
        part = orient(part, sign=-1.0)
        for ring in (part.exterior, *part.interiors):
            coords = np.asarray(ring.coords)[:-1, :2]
            pts = [tuple(q) for q in coords.tolist()]
            n = len(pts)
            middles = (coords + np.roll(coords, -1, axis=0)) / 2
            prepare(wall)  # the same wall for every pass: prepared once, then a fast range test
            free = (~dwithin(wall, points(middles), WALL_TOLERANCE)).tolist()
            if all(free):
                runs.append((pts + [pts[0]], True))
                continue
            if not any(free):
                continue
            start = next(i for i in range(n) if free[i] and not free[i - 1])
            run = []
            for k in range(n):
                i = (start + k) % n
                if free[i]:
                    run = run or [pts[i]]
                    run.append(pts[(i + 1) % n])
                elif run:
                    runs.append((run, False))
                    run = []
            if run:
                runs.append((run, False))
    if zone is not None:
        clipped = []
        for run, _ in runs:
            line = LineString(run)
            for piece in get_parts(line.intersection(zone)):
                if piece.geom_type != "LineString" or piece.is_empty:
                    continue
                pts = list(piece.coords)
                if line.project(Point(pts[0])) > line.project(Point(pts[-1])):
                    pts.reverse()
                clipped.append((pts, False))
        runs = clipped
    long = [(run, closed) for run, closed in runs if LineString(run).length >= 1.0]
    return long or [(run, closed) for run, closed in runs if LineString(run).length >= 0.3]


def eased(run, closed, clear, allowed, blend, *, ends=(True, True)):
    """Roll on from the old front and roll off back to it; closed rings overlap their start."""
    xy = np.asarray(run, float)[:, :2]
    line = LineString(xy)
    reach = min(blend, line.length / 3)
    if closed:
        xy = np.vstack((xy, np.asarray(stretch(line, 0.0, min(2 * reach, line.length))[1:], float).reshape(-1, 2)))
    dense = get_coordinates(segmentize(LineString(xy), 0.1))
    if len(dense) < 2:
        return [tuple(q) for q in dense.tolist()]
    travelled = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))]
    total = travelled[-1]
    near = np.minimum(travelled if ends[0] else np.inf, total - travelled if ends[1] else np.inf)
    t = near / reach if reach else np.ones(len(dense))
    blend_at = np.flatnonzero(t < 1.0)
    if len(blend_at) and not clear.is_empty:
        # Pull each point toward the old front, fully at the very ends and less further in.
        w = np.clip(t[blend_at], 0.0, 1.0)
        w = w * w * (3 - 2 * w)
        # Against the old front near these points only: the whole cleared area is far slower.
        lo, hi = dense[blend_at].min(axis=0) - reach - PROBE_MARGIN, dense[blend_at].max(axis=0) + reach + PROBE_MARGIN
        near = clip_by_rect(clear, lo[0], lo[1], hi[0], hi[1])
        foot = get_coordinates(shortest_line(points(dense[blend_at]), near))[1::2] if near.area > 0 else ()
        if len(foot) != len(blend_at):
            foot = get_coordinates(shortest_line(points(dense[blend_at]), clear))[1::2]
        dense[blend_at] = foot + (dense[blend_at] - foot) * w[:, None]
    keep = np.r_[True, np.any(np.diff(dense, axis=0) != 0, axis=1)]
    dense = dense[keep]
    inside = covers(allowed, points(dense))
    if not inside.all():
        outside = np.flatnonzero(~inside)
        dense[outside] = get_coordinates(shortest_line(points(dense[outside]), allowed))[1::2]
        dense = dense[np.r_[True, np.any(np.diff(dense, axis=0) != 0, axis=1)]]
    return [tuple(q) for q in dense.tolist()]


def without_slivers(stock):
    """Drop films thinner than 2*SLIVER that polygon arithmetic leaves along walls and between cuts.

    A cutter disc is a 128-sided polygon here, so two cuts that meet exactly
    leave a film under a micron thick. Every film puts a scallop in the
    cleared region, whose outline then grows by thousands of points and slows
    every later step.
    """
    if stock.is_empty:
        return stock
    return stock.buffer(-SLIVER, join_style=2).buffer(SLIVER, join_style=2)


def sweep(path, stock, radius):
    """Remove the cutter's swept area without measuring contact."""
    return without_slivers(stock.difference(LineString(path).buffer(radius, quad_segs=CUT_SEGMENTS)))


def round_a_boss(centre, reach, rings, radius):
    """Where a spiral spans the channel between the outer wall and a boss: (half behind it, way ahead).

    The half is everything more than a cutter radius behind the line across
    the channel through the spiral's centre, so that the cutter centre may
    come up to that line. None when the spiral does not touch two walls.
    """
    at = Point(centre)
    near = sorted(rings, key=lambda ring: ring.distance(at))
    if len(near) < 2 or near[1].distance(at) > reach + SPAN_SLACK * radius:
        return None
    wall = nearest_points(near[0], at)[0]
    span = wall.distance(at)
    if span < 1e-9:
        return None
    dx, dy = (wall.x - at.x) / span, (wall.y - at.y) / span
    px, py, far = -dy, dx, 1e4
    line = [
        (at.x - radius * px - far * dx, at.y - radius * py - far * dy),
        (at.x - radius * px + far * dx, at.y - radius * py + far * dy),
    ]
    behind = Polygon(
        line + [(line[1][0] - far * px, line[1][1] - far * py), (line[0][0] - far * px, line[0][1] - far * py)]
    )
    return behind, (at.x + reach * px, at.y + reach * py)


def channel_stretches(allowed, seeds, radius):
    """For starts along one channel round a boss: [(stretch, point ahead, own piece, rank)] per start, else None.

    rank is the start's place going forward round the channel.

    The centre region is cut across the channel at every start. A start's
    stretch runs forward from its cut to the next start's cut, plus the next
    start's spiral disc, so its front can run on into that spiral. Forward is
    the direction of the outer wall's outline.
    """
    parts = list(polygons(allowed))
    if len(parts) != 1 or len(parts[0].interiors) != 1 or len(seeds) < 2:
        return None
    outer, inner = LineString(parts[0].exterior.coords), LineString(parts[0].interiors[0].coords)

    def first_hit(at, dx, dy):
        hits = [
            g
            for g in get_parts(LineString([(at.x, at.y), (at.x + 1e3 * dx, at.y + 1e3 * dy)]).intersection(outer))
            if g.geom_type == "Point"
        ]
        return min(hits, key=at.distance) if hits else None

    feet, places = [], []
    for centre, room in seeds:
        at = Point(centre)
        if outer.distance(at) > room + SPAN_SLACK * radius or inner.distance(at) > room + SPAN_SLACK * radius:
            return None  # This start's spiral does not span the channel.
        into = nearest_points(inner, at)[0]
        span = math.dist((at.x, at.y), (into.x, into.y))
        if span < 1e-9:
            return None
        out = first_hit(at, (at.x - into.x) / span, (at.y - into.y) / span)
        if out is None:
            return None
        feet.append(into)
        places.append(outer.project(out))
    ranked = sorted(range(len(seeds)), key=lambda k: places[k])
    cuts, forward = [None] * len(seeds), [None] * len(seeds)
    for rank, k in enumerate(ranked):
        (cx, cy), _ = seeds[k]
        (nx, ny), _ = seeds[ranked[(rank + 1) % len(ranked)]]
        span = math.hypot(nx - cx, ny - cy)
        if span < 1e-9:
            return None
        fx, fy = (nx - cx) / span, (ny - cy) / span
        into = feet[k]
        # Cut across the channel: from the boss to the start, then on to the outer wall square to the
        # way forward. A corner outside the start then falls to the stretch that arrives there,
        # whose front runs straight on into it, instead of being split down its bisector.
        ox, oy = -fy, fx
        if ox * (cx - into.x) + oy * (cy - into.y) < 0:
            ox, oy = -ox, -oy
        out = first_hit(Point(cx, cy), ox, oy)
        if out is None:
            return None
        bx, by = cx - into.x, cy - into.y
        size = math.hypot(bx, by)
        cuts[k] = LineString([(into.x - bx / size, into.y - by / size), (cx, cy), (out.x + ox, out.y + oy)])
        forward[k] = (fx, fy)
    pieces = list(polygons(split(parts[0], unary_union(cuts))))
    if len(pieces) != len(seeds):
        return None
    stretches = [None] * len(seeds)
    for rank, k in enumerate(ranked):
        following = ranked[(rank + 1) % len(ranked)]
        (cx, cy), room = seeds[k]
        tx, ty = forward[k]
        probe = Point(cx + 0.5 * tx, cy + 0.5 * ty)
        piece = next((g for g in pieces if g.buffer(1e-6).covers(probe)), None)
        if piece is None:
            return None
        (nx, ny), next_room = seeds[following]
        stretch = unary_union([piece, Point(nx, ny).buffer(next_room)]).intersection(allowed)
        stretches[k] = (stretch, (cx + room * tx, cy + room * ty), piece, rank)
    return stretches


def clear_of(runs, zone):
    """The runs with every stretch inside ``zone`` taken out; each remaining stretch is an open run."""
    kept = []
    for run, closed in runs:
        line = LineString(run)
        if not line.intersects(zone):
            kept.append((run, closed))
            continue
        for piece in get_parts(line.difference(zone)):
            if piece.geom_type == "LineString" and piece.length >= 0.3:
                kept.append((list(piece.coords), False))
    return kept


def roll_off_walls(path, clear, allowed, wall, radius, *, turn=None, back=None):
    """The path with each end that runs into the wall turned off short of it, toward cleared ground.

    Instead of meeting the wall square (or hooking along it), the cut leaves
    its course a little way before the wall on a circle that curves away
    from the stock, up to a quarter turn, and stops where the circle would
    leave the pocket: it finishes running beside the wall rather than into
    it, and a link can carry on from it. The crescent it leaves against the
    wall is left there. Ends not on the wall are unchanged.
    """
    turn = ROLL_TURN * radius if turn is None else turn
    back = ROLL_BACK * radius if back is None else back
    pts = [tuple(q) for q in path]
    if len(pts) < 3:
        return pts
    inside = allowed.buffer(1e-3)
    prepare(inside)

    def rolled(seq):
        """seq runs toward the end to roll off; returns it rolled, same direction."""
        end = Point(seq[-1])
        if wall.distance(end) > NEAR_WALL_ROLL:
            return seq
        line = LineString(seq)
        if line.length < 2 * back:
            return seq
        cut_at = line.length - back
        keep = stretch(line, 0.0, cut_at)
        p = keep[-1]
        q = stretch(line, max(0.0, cut_at - 0.3), cut_at)
        hx, hy = q[-1][0] - q[0][0], q[-1][1] - q[0][1]
        size = math.hypot(hx, hy)
        if size < 1e-9:
            return seq
        hx, hy = hx / size, hy / size
        # Turn toward the side the cleared ground is on.
        probe = 0.5 * radius
        left = clear.distance(Point(p[0] - probe * hy, p[1] + probe * hx))
        right = clear.distance(Point(p[0] + probe * hy, p[1] - probe * hx))
        side = 1.0 if left < right else -1.0
        cx, cy = p[0] - side * turn * hy, p[1] + side * turn * hx
        a0 = math.atan2(p[1] - cy, p[0] - cx)
        arc = []
        for k in range(1, ROLL_STEPS + 1):
            a = a0 + side * (math.pi / 2) * k / ROLL_STEPS
            point = (cx + turn * math.cos(a), cy + turn * math.sin(a))
            if not inside.covers(Point(point)):
                break
            arc.append(point)
        if not arc:
            return seq
        return list(keep) + arc

    pts = rolled(pts)
    pts = rolled(pts[::-1])[::-1]
    return pts
