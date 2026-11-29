"""PocketClearing — one planar pocket cleared by helical starts, spirals and offset fronts."""

import math
import time

import numpy as np
from shapely import distance, segmentize
from shapely.geometry import LineString, Point, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from gcodeproducer.core.geometry.polygon_parts import polygons
from .contact import cut, cutting_pieces
from .entry import seed_entry
from .island_wave import IslandWave
from .links import heading, smooth_link, stay_down_link
from .regions import (
    center_regions,
    channel_stretches,
    choose_seeds,
    clearance,
    eased,
    find_lobes,
    fronts,
    round_a_boss,
    spiral_out,
    spiral_pitch,
    sweep,
    without_slivers,
)
from .stroke import Stroke
from .timing import machine_time
from .walls import convex_corners, corner_pecks
from .wavefront_constants import (
    CORNER_RUN_IN,
    LINK_RUN_MIN,
    LINK_TOLERANCE,
    LINK_WALL_NEAR,
    LINK_WALL_RUN,
    LINK_WALL_TURN,
    MIN_GAIN_MM2,
    PROFILE_CHUNK,
    PROFILE_INSETS,
    REST_MM2,
    REST_PASSES,
    REST_STEPOVER,
    RESTART_MM2,
    RESTARTS,
    SPIRAL_LARGEST,
    SPIRAL_SCALES,
    STEPOVERS,
    SWEEP_SEGMENTS,
    WALL_SCRAP_LENGTH,
    WALL_TOLERANCE,
)


class PocketClearing:
    """The state of one plane being cleared, and the phases that clear it.

    ``run`` makes them in order: islands (a helix, a spiral and fronts from
    each start), restarts into stock the fronts could not reach, corner
    moves, the wall finish and the rest passes; then the report. The options
    are those of :func:`planner.clear_pocket`, which documents them.

    ``stock`` is the live material of the pocket; ``cleared`` is where the
    cutter's centre is clear of it (worked out on demand, kept up as cuts are
    made). ``strokes`` are the cuts and the stay-down links between them.
    """

    def __init__(
        self,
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
        self.pocket, self.radius = pocket, radius
        self.limit, self.sample_step, self.stepovers, self.blend = limit, sample_step, stepovers, blend
        self.islands, self.placement = islands, placement
        self.wall_pull_back, self.wall_profile, self.trace = wall_pull_back, wall_profile, trace
        self.top, self.depth, self.lead_angle, self.time_budget = top, depth, lead_angle, time_budget
        self.smooth_links, self.measure, self.end_allowance = smooth_links, measure, end_allowance
        self.rest_finish, self.leave_wall_crescents, self.both_ways = rest_finish, leave_wall_crescents, both_ways
        self.spiral_largest, self.relief = spiral_largest, relief

        self.allowed = unary_union(center_regions(pocket, radius))
        self.wall = self.allowed.boundary
        self.rings = [LineString(r.coords) for g in polygons(self.allowed) for r in (g.exterior, *g.interiors)]
        self.reachable = self.allowed.buffer(radius, quad_segs=SWEEP_SEGMENTS)
        # Leaving the wall alone: stock within a cutter radius of the pocket wall is what only a cutter
        # running along the wall takes - the crescents fronts leave when they roll off short of it.
        # It is reported, not chased; Overcut takes it where the wall is not the part's.
        self.wall_band = pocket.boundary.buffer(radius, quad_segs=8) if leave_wall_crescents else None
        self.start = pocket if material is None else pocket.intersection(material)
        self.stock = self.start
        self.strokes, self.island_reports = [], []
        self.travel = {"rapids": 0, "links": 0}
        self.contact = [0.0, 0.0, 0.0]  # committed cuts only: angle x distance, distance, distance in contact
        self.refused = {}
        self.entries = []  # {'stroke': index of the first cut after the helix, 'helix_xyz': helix points}
        self.cleared = None  # clearance for the live stock; None until asked for after a wholesale change
        self.run_off = None  # the air the last front's own shape ran on into after its cut was trimmed
        self.scraps = 0  # short stretches of front left for the wall pass
        self.started = time.time()
        self.seeds = choose_seeds(self.allowed, islands, min_radius=radius, placement=placement)
        self.front_passes, self.any_blocked = 0, False
        self.stuck_spots = []
        self.corners = {"visits": 0, "refused": 0, "no_link": 0, "feed_mm": 0.0, "peak_deg": 0.0}
        self.profile = self.rest = None

    # ------------------------------------------------------------------- state
    def open_stock(self, geometry):
        """Stock that still has to be taken: all of it, or what lies off the wall band."""
        left = geometry.intersection(self.reachable)
        return left if self.wall_band is None else left.difference(self.wall_band)

    def count(self, tally):
        for k in range(3):
            self.contact[k] += tally[k]

    def stock_clear(self):
        if self.cleared is None:
            self.cleared = clearance(self.allowed, self.stock, self.radius)
        return self.cleared

    def out_of_time(self):
        return self.time_budget is not None and time.time() - self.started > self.time_budget

    def owner(self, xy):
        """Island whose spiral disc is nearest; decides who finishes shared ground."""
        seeds = self.seeds
        return min(range(len(seeds)), key=lambda k: math.dist(xy, seeds[k][0]) - seeds[k][1])

    def for_the_wall_pass(self, piece, stock_now):
        """Whether a short stretch of front would take only stock in the wall band.

        Leaving the walls alone, the band within a cutter radius of the wall is
        finished by a pass along it. A front that has shrunk to a short arc
        cutting only inside that band is a scrap of the same stock: each one
        costs a link or a lift and an entry, for a few mm2. It is left for the
        wall pass. Longer stretches along the wall are still cut by the fronts.
        """
        if self.wall_band is None:
            return False
        line = LineString(piece)
        if line.length > WALL_SCRAP_LENGTH * self.radius:
            return False
        swept = line.buffer(self.radius, quad_segs=SWEEP_SEGMENTS)
        taken = stock_now.intersection(box(*swept.bounds)).intersection(swept)
        return taken.is_empty or taken.difference(self.wall_band).area < MIN_GAIN_MM2

    # ------------------------------------------------------------------- links
    def clear_run(self, points):
        """The stretch, if it is long enough to turn on and clear of live stock."""
        if points is None or len(points) < 2 or LineString(points).length < LINK_RUN_MIN:
            return None
        return points if LineString(points).distance(self.stock) >= self.radius - 5 * LINK_TOLERANCE else None

    @staticmethod
    def worst_turn(link, before, after):
        """Largest change of heading, in degrees, where the link leaves one cut and joins the next."""

        def angle(a, b):
            return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))

        return max(
            angle(heading(before, True), heading(link, False)), angle(heading(link, True), heading(after, False))
        )

    def along_the_wall(self, point, onward):
        """A stretch of clean wall ending at a cut that starts on the wall, to come in along; or None.

        A cut that starts square to a wall cannot be met from behind; coming
        along the wall into it turns a reversal into a quarter turn. The side
        whose last step turns least into the cut's heading is used.
        """
        if not self.rings:
            return None
        ring = min(self.rings, key=lambda r: r.distance(Point(point)))
        if ring.distance(Point(point)) > LINK_WALL_NEAR:
            return None
        here, best = ring.project(Point(point)), None
        for sign in (1, -1):
            run = [
                tuple(ring.interpolate((here - sign * d) % ring.length).coords[0])
                for d in np.linspace(LINK_WALL_RUN, 0.0, 13)
            ]
            run[-1] = tuple(point)
            if self.clear_run(run) is None:
                continue
            into = heading(run, True)
            turn = into[0] * onward[0] + into[1] * onward[1]
            if best is None or turn > best[0]:
                best = (turn, run)
        return None if best is None or best[0] < LINK_WALL_TURN else best[1]

    def smoothed(self, route, path, run_in):
        """A stay-down route between the last cut and ``path``, rounded where it leaves and joins them.

        Where the direct route cannot be rounded, the way round by the last
        front's run-off, the next cut's run-in or a stretch of clean wall is
        kept if it turns less sharply.
        """
        last = self.strokes[-1].points
        start, end = last[-1], path[0]
        smooth = smooth_link(route, heading(last, True), heading(path, False), self.allowed, self.stock, self.radius)
        tail, lead = self.clear_run(self.run_off), self.clear_run(run_in)
        if smooth is route and lead is None:
            lead = self.along_the_wall(end, heading(path, False))
        if smooth is route and (tail is not None or lead is not None):
            a = tail[-1] if tail is not None else start
            b = lead[0] if lead is not None else end
            detour = stay_down_link(self.stock_clear(), self.stock, self.radius, a, b)
            if detour is not None:
                out = heading(tail if tail is not None else last, True)
                into = heading(lead if lead is not None else path, False)
                curve = smooth_link(detour, out, into, self.allowed, self.stock, self.radius)
                joined = (tail[:-1] if tail is not None else []) + list(curve) + (lead[1:] if lead is not None else [])
                # Keep the way round by the run-in/off if it turns less sharply where it
                # joins and leaves the cuts than the direct route does.
                direct_turn = self.worst_turn(route, last, path)
                # A small heading improvement is not worth a long loop. Preserve
                # the tangent approach when the alternative is a sharp reversal.
                if (
                    direct_turn > 90 or LineString(joined).length <= LineString(route).length + self.radius
                ) and self.worst_turn(joined, last, path) < direct_turn:
                    smooth = joined
        return smooth

    def commit(self, kind, path, stepover, peak, run_in=None):
        """Join the cut to the previous one through cleared space, else count a retract and rapid.

        run_in is the air the cut's own shape runs in from before it was trimmed to the stock it
        meets (a hook along a wall, a roll-on from the old front). A link that cannot join the cut
        along its heading - a cut that starts square to a wall cannot be met from behind - joins
        that run-in instead and follows it in; likewise it may leave along the last front's run-off.
        """
        if self.strokes:
            start, end = self.strokes[-1].points[-1], path[0]
            route = stay_down_link(self.stock_clear(), self.stock, self.radius, start, end, why=self.refused)
            if route is None:
                self.travel["rapids"] += 1
            else:
                self.travel["links"] += 1
                if self.smooth_links:
                    route = self.smoothed(route, path, run_in)
                self.strokes.append(Stroke("link", route, 0.0, 0.0))
        else:
            self.travel["rapids"] += 1
        self.run_off = None
        self.strokes.append(Stroke(kind, path, stepover, peak))

    # ----------------------------------------------------------------- islands
    def wave(self, index, centre, own, shared, focus=None, region=None):
        """Grow one island's fronts (see IslandWave): (passes, front arcs, blocked)."""
        return IslandWave(self, index, centre, own, shared, focus=focus, region=region).run()

    def open_island(self, centre, room, base=None):
        """Helix and spiral for one start: (centre, spiral reach, island report, own stock, spiral kept)."""
        radius = self.radius
        region = Point(centre).buffer(room)
        entry = seed_entry(
            region, self.stock, radius=radius, top=self.top, depth=self.depth, lead_angle=self.lead_angle
        )
        alone = seed_entry(
            region,
            self.start if base is None else base,
            radius=radius,
            top=self.top,
            depth=self.depth,
            lead_angle=self.lead_angle,
        )
        if entry is None or alone is None:
            return None
        centre = tuple(entry.points[-1, :2])
        self.stock, own = entry.remaining, alone.remaining
        self.cleared = None
        reach = Point(centre).distance(self.wall) - 1e-3
        helix = np.asarray(entry.points, float)
        island = {
            "centre_xy_mm": centre,
            "radius_mm": reach,
            "helix_mm": float(np.linalg.norm(np.diff(helix, axis=0), axis=1).sum()) if len(helix) > 1 else 0.0,
        }
        entry_record = {"stroke": None, "helix_xyz": helix.tolist()}
        self.entries.append(entry_record)
        path, chosen, peak, trial, tally = self.spiral(centre, reach)
        kept = False
        if chosen is not None:
            island.update(
                stepover_mm=chosen, peak_deg=peak, feed_mm=LineString(path).length, accepted=peak <= self.limit
            )
            if peak <= self.limit:
                self.commit("spiral", path, chosen, peak)
                entry_record["stroke"] = len(self.strokes) - 1
                self.count(tally)
                self.stock, own = trial, sweep(path, own, radius)
                self.cleared = None
                kept = True
        if entry_record["stroke"] is None:
            entry_record["stroke"] = len(self.strokes)  # Leads into whatever cut comes next.
        return centre, reach, island, own, kept

    def spiral(self, centre, reach):
        """The spiral out from a helix: (path, lap spacing or None, peak, stock after, tally).

        First a spiral whose lap spacing grows with the radius so its cut stays
        as wide as the limit allows (tight laps round the helix, the full
        stepover far out); a fixed spacing must suit the tightest lap and is
        far too close further out.
        """
        radius, limit, measure, stepovers = self.radius, self.limit, self.measure, self.stepovers
        spread = 1 - 2 * limit if measure == "width" else math.cos(math.radians(limit))
        largest = min(stepovers[0], SPIRAL_LARGEST if self.spiral_largest is None else self.spiral_largest)
        path = peak = trial = tally = chosen = None
        for scale in SPIRAL_SCALES:
            pitch = spiral_pitch(radius, spread, largest, scale=scale)
            trial_path = spiral_out(centre, reach, pitch(reach), blend=self.blend, pitch=pitch)
            tally = [0.0, 0.0, 0.0]
            peak, trial = cut(
                trial_path, self.stock, radius, self.sample_step, tally=tally, stop_above=limit, measure=measure
            )
            if peak <= limit:
                path, chosen = trial_path, round(pitch(reach), 3)
                break
        for stepover in stepovers if path is None else ():
            probe = spiral_out(centre, min(reach, 1.8 * radius + 3.0), stepover, blend=self.blend)
            if cut(probe, self.stock, radius, self.sample_step, stop_above=limit, measure=measure)[0] <= limit:
                chosen = stepover
                break
        if chosen is not None and path is None:
            path = spiral_out(centre, reach, chosen, blend=self.blend)
            tally = [0.0, 0.0, 0.0]
            peak, trial = cut(path, self.stock, radius, self.sample_step, tally=tally, measure=measure)
        return path, chosen, peak, trial, tally

    def note(self, island, passes, arcs, blocked, **more):
        island.update(front_passes=passes, front_arcs=arcs, **more)
        self.front_passes += passes
        self.any_blocked = self.any_blocked or blocked
        self.island_reports.append(island)

    def clear_islands(self):
        """A helix, a spiral and fronts from every start."""
        seeds, radius = self.seeds, self.radius
        stretches = channel_stretches(self.allowed, seeds, radius) if len(seeds) > 1 else None
        if stretches is not None:
            # Several starts in one channel round a boss: open every start first, then send one front
            # forward from each, across its own stretch of channel and into the next start's spiral.
            # Fronts never meet head-on between starts.
            # Open them in order round the channel; the last one opened works first. Each front ends in the
            # next start's spiral, where the next front begins, so the fronts follow on without a lift.
            order = sorted(range(len(seeds)), key=lambda k: stretches[k][3])
            opened = {k: self.open_island(*seeds[k]) for k in order}
            for index in order[-1:] + order[:-1]:
                found = opened[index]
                if found is None:
                    continue
                centre, reach, island, own, kept = found
                region, ahead, piece, _ = stretches[index]
                # As in a ring with one start: the front runs straight on through the next start's spiral
                # up to its cut, instead of closing on it from both walls in a pinch of small arcs.
                through = self.start.difference(self.stock).intersection(piece.buffer(radius, quad_segs=SWEEP_SEGMENTS))
                passes, arcs, blocked = self.wave(
                    index,
                    centre,
                    self.stock.union(through.difference(Point(centre).buffer(reach + radius))),
                    shared=False,
                    focus=ahead,
                    region=region,
                )
                self.note(island, passes, arcs, blocked, one_way=True)
            return
        for index, (centre, room) in enumerate(seeds):
            found = self.open_island(centre, room)
            if found is None:
                continue
            centre, reach, island, own, kept = found
            focus = None
            if len(seeds) == 1 and kept:
                one_way = round_a_boss(centre, reach, self.rings, radius)
                if one_way is not None:
                    # The spiral fills a channel that runs round a boss. Its two sides would each send a
                    # front round, to meet head-on on the far side. Treat the half behind as still uncut:
                    # one front then goes all the way round and passes straight through the spiral.
                    behind, focus = one_way
                    own = own.union(self.start.difference(self.stock).intersection(behind))
            # Every island but the last leaves shared ground to its neighbour; the last one cleans up.
            passes, arcs, blocked = self.wave(index, centre, own, shared=index < len(seeds) - 1, focus=focus)
            self.note(island, passes, arcs, blocked)

    def restart_islands(self):
        """Enter stock the fronts could not get to with a fresh helix, and grow from there as a new island.

        Where the fronts could not get through (a neck held by spots no stepover
        could take, at a low limit), stock is left beyond.
        """
        radius = self.radius
        for _ in range(RESTARTS):
            if self.out_of_time():
                break
            left = self.open_stock(self.stock)
            # Room for a helix is judged on all the stock, the wall band too: in a channel only a few
            # cutters wide the band is most of it.
            room = self.allowed.intersection(
                self.stock.intersection(self.reachable).buffer(-radius, quad_segs=SWEEP_SEGMENTS)
            )
            # The overlay can come back as a collection with slivers of line among the polygons.
            room = unary_union([g for g in polygons(room) if g.area > 1e-9])
            if left.area < RESTART_MM2 or room.is_empty:
                break
            fresh = choose_seeds(room, 1, min_radius=radius, placement="widest")
            if not fresh:
                break
            found = self.open_island(*fresh[0], base=self.stock)
            if found is None:
                break
            centre, reach, island, own, kept = found
            passes, arcs, blocked = self.wave(len(self.island_reports), centre, own, shared=False)
            self.note(island, passes, arcs, blocked, restart=True)

    # ------------------------------------------------------- corners and walls
    def creep_corners(self):
        """Creep into each corner along one wall in steps no deeper than CORNER_DEPTH.

        The fronts swallow a corner once it is within a stepover, so the cutter
        centre never reaches it. Not done where the walls are left alone.
        """
        if self.leave_wall_crescents:
            return
        radius, rings, corners = self.radius, self.rings, self.corners
        creeps = [(ring, vertex, along) for ring in rings for vertex, along in convex_corners(ring)]
        for spot in self.stuck_spots:
            # A spot the fronts left is usually a wedge against the wall nearby: creep in along the wall
            # there from both sides, the same way as into a corner.
            ring = min(rings, key=lambda r: r.distance(Point(spot)))
            place = ring.project(Point(spot))
            foot = ring.interpolate(place)
            creeps.append((ring, (foot.x, foot.y), [(place, -1, 2 * CORNER_RUN_IN), (place, 1, 2 * CORNER_RUN_IN)]))
        for ring, vertex, along in creeps:
            if distance(self.stock, Point(vertex)) >= radius - WALL_TOLERANCE:
                continue
            for path in corner_pecks(vertex, along, self.stock, radius, ring):
                if path is None:
                    corners["refused"] += 1
                    continue
                last = self.strokes[-1].points[-1] if self.strokes else None
                if self.strokes and stay_down_link(self.stock_clear(), self.stock, radius, last, path[0]) is None:
                    corners["no_link"] += 1  # Not worth a lift for a corner.
                    break
                peak, trial = cut(path, self.stock, radius, self.sample_step)
                self.commit("corner", path, 0.0, peak)
                corners["peak_deg"] = max(corners["peak_deg"], peak)
                self.stock, self.cleared = without_slivers(trial), None
                corners["visits"] += 1
                corners["feed_mm"] += LineString(path).length

    def wall_rings(self, region):
        """Dense stock-left points round every edge of ``region``."""
        for part in polygons(region):
            if part.area < 1e-6:
                continue
            part = orient(part, sign=-1.0)
            for ring in (part.exterior, *part.interiors):
                yield list(segmentize(LineString(ring.coords), 0.1).coords)

    def thick_stock(self):
        """The stock without films thinner than the wall tolerance: only thicker stock sends the cutter to a wall."""
        return self.stock.buffer(-WALL_TOLERANCE / 2, join_style=2).buffer(WALL_TOLERANCE / 2, join_style=2)

    def finish_walls(self):
        """Follow the pocket wall only where stock is still on it.

        Such as the skin the last front of a channel leaves because no later
        front sweeps back over it. Clean wall is not passed again.
        """
        self.profile = {
            "pieces": 0,
            "over_limit": 0,
            "refused_mm": 0.0,
            "feed_mm": 0.0,
            "reachable_stock_before_mm2": self.stock.intersection(self.reachable).area,
        }
        for inset in PROFILE_INSETS if self.wall_profile else ():
            thick = self.thick_stock()
            for dense in self.wall_rings(self.allowed.buffer(-inset) if inset else self.allowed):
                for whole in cutting_pieces(dense, thick, self.radius, run_out=1.5, closed=True):
                    self.profile_stretch(whole, inset)

    def profile_stretch(self, whole, inset):
        """Cut one stretch of wall, judged in short pieces so one tight spot does not refuse the rest."""
        profile, radius = self.profile, self.radius
        chunks, chunk, length = [], [whole[0]], 0.0
        for q in whole[1:]:
            length += math.dist(chunk[-1], q)
            chunk.append(q)
            if length >= PROFILE_CHUNK:
                chunks.append(chunk)
                chunk, length = [q], 0.0
        if len(chunk) > 1:
            chunks.append(chunk)
        restart = False
        for piece in chunks:
            if restart:
                # The stretch before was refused, so roll on from cleared space again.
                piece = eased(piece, False, self.stock_clear(), self.allowed, 1.5, ends=(True, False))
                if len(piece) < 2:
                    continue
            tally = [0.0, 0.0, 0.0]
            peak, trial = cut(piece, self.stock, radius, self.sample_step, tally=tally, measure=self.measure)
            if self.stock.area - trial.area < MIN_GAIN_MM2:
                continue
            if peak > self.limit:
                profile["over_limit"] += 1
                profile["refused_mm"] += LineString(piece).length
                restart = True
                continue
            restart = False
            last = self.strokes[-1] if self.strokes else None
            if (
                last is not None
                and last.kind == "profile"
                and last.points[-1] == piece[0]
                and last.stepover_mm == inset
            ):
                self.strokes[-1] = Stroke("profile", last.points + piece[1:], inset, max(last.peak_deg, peak))
            else:
                self.commit("profile", piece, inset, peak)
                profile["pieces"] += 1
            self.stock = trial
            self.cleared = None
            self.count(tally)
            profile["feed_mm"] += LineString(piece).length

    # -------------------------------------------------------------------- rest
    def take_rest(self, path, stepover):
        """Cut path wherever it meets stock, without refusing; True if it took any."""
        rest = self.rest
        tally = [0.0, 0.0, 0.0]
        peak, trial = cut(path, self.stock, self.radius, self.sample_step, tally=tally, measure=self.measure)
        if self.stock.area - trial.area < MIN_GAIN_MM2:
            return False
        self.commit("rest", path, stepover, peak)
        self.stock, self.cleared = trial, None
        self.count(tally)
        length = LineString(path).length
        rest["pieces"] += 1
        rest["feed_mm"] += length
        rest["over_limit_mm"] += length if peak > self.limit else 0.0
        rest["peak"] = max(rest["peak"], peak)
        return True

    def take_the_rest(self):
        """Take stock the fronts, corners and wall finish could not take within the limit.

        Mostly in a corner the cutter only just reaches or a neck. It is taken
        whatever the engagement, and the report says how far over the limit
        that went: the feed rules slow those moves as slots or high
        engagement. A few such moves finish the depth.
        """
        radius = self.radius
        self.rest = {
            "pieces": 0,
            "feed_mm": 0.0,
            "over_limit_mm": 0.0,
            "peak": 0.0,
            "stock_before_mm2": self.open_stock(self.stock).area,
        }
        # Stock away from the wall that the fronts were stopped short of: step the cleared area out
        # into it a little at a time, as the fronts do, but without refusing a cut.
        step = REST_STEPOVER if self.measure != "width" else min(max(self.limit * 2 * radius, 0.1), REST_STEPOVER)
        for _ in range(REST_PASSES if self.rest_finish else 0):
            left = self.open_stock(self.stock)
            if left.area <= REST_MM2 or self.out_of_time():
                break
            near = left.buffer(radius + step)
            taken = False
            for part in polygons(self.stock_clear()):
                if part.area < 1e-6 or not part.intersects(near):
                    continue
                grown = part.buffer(step, quad_segs=SWEEP_SEGMENTS).intersection(self.allowed)
                for run, closed in fronts(part, grown, self.wall, zone=near):
                    path = eased(run, closed, part, self.allowed, self.blend)
                    if len(path) < 2:
                        continue
                    for piece in cutting_pieces(path, self.stock, radius):
                        taken = self.take_rest(piece, step) or taken
            if not taken:
                break
        # Leaving the walls alone, this runs only where stock off the wall band is still left - a channel
        # too narrow for a helix or a front - and is then the only way in.
        if self.rest_finish and self.open_stock(self.stock).area > REST_MM2 and not self.out_of_time():
            # What is still left lies against the wall, mostly deep in a corner: follow the wall over it.
            thick = self.thick_stock()
            for dense in self.wall_rings(self.allowed):
                for whole in cutting_pieces(dense, thick, radius, run_out=1.5, closed=True):
                    self.take_rest(whole, 0.0)
        self.rest["stock_after_mm2"] = self.open_stock(self.stock).area

    # ------------------------------------------------------------------ result
    def report(self):
        """(residual stock off the wall band, report dict) for what has been cut."""
        strokes, profile, rest, contact = self.strokes, self.profile, self.rest, self.contact
        stop = (
            "time_budget"
            if self.out_of_time()
            else "blocked"
            if (self.any_blocked or profile["over_limit"]) and rest["stock_after_mm2"] > REST_MM2
            else "front_exhausted"
        )
        residual = self.open_stock(self.stock)
        crescents = self.stock.intersection(self.reachable).area - residual.area
        total = self.start.intersection(self.reachable).area
        cuts = [s for s in strokes if s.kind == "front"]
        feeds = [s for s in strokes if s.kind not in ("link", "corner", "rest")]  # Corners are judged by depth.
        report = {
            "stop": stop,
            "placement": self.placement,
            "wall_pull_back": self.wall_pull_back,
            "lobes": [
                {"widest_xy_mm": xy, "room_mm": room, "bounds_mm": bounds}
                for xy, room, bounds in find_lobes(self.allowed, min_radius=self.radius)
            ],
            "islands": self.island_reports,
            "front_passes": self.front_passes,
            "front_arcs": len(cuts),
            "wall_profile": profile if self.wall_profile else None,
            "corners": self.corners,
            "rest": rest,
            "stuck_spots": [tuple(float(v) for v in q) for q in self.stuck_spots],
            "reachable_stock_before_profile_mm2": profile["reachable_stock_before_mm2"],
            "reachable_mm2": total,
            "reachable_residual_mm2": residual.area,
            "cleared_fraction": 1 - residual.area / total if total else None,
            "peak_contact_deg": max((s.peak_deg for s in feeds), default=None),
            "mean_contact_deg": contact[0] / contact[1] if contact[1] else None,
            "mean_contact_while_cutting_deg": contact[0] / contact[2] if contact[2] else None,
            "share_of_cut_feed_in_contact": contact[2] / contact[1] if contact[1] else None,
            "cut_feed_mm": sum(LineString(s.points).length for s in feeds),
            "link_feed_mm": sum(LineString(s.points).length for s in strokes if s.kind == "link"),
            "spiral_feed_mm": sum(LineString(s.points).length for s in strokes if s.kind == "spiral"),
            "stay_down_links": self.travel["links"],
            "retract_rapids": self.travel["rapids"],
            "retract_reasons": dict(self.refused, first_cut=1),
            "arcs_at_0.2_mm_or_less": sum(s.stepover_mm <= 0.2 for s in cuts),
            "front_stepover_histogram": {str(v): sum(s.stepover_mm == v for s in cuts) for v in self.stepovers},
            "seconds": time.time() - self.started,
        }
        report["entries"] = self.entries
        report["wall_crescents_mm2"] = crescents if self.leave_wall_crescents else 0.0
        report["wall_scraps_left"] = self.scraps
        report["top_mm"], report["depth_mm"] = self.top, self.depth
        report["machine_time"] = machine_time(strokes, report["islands"], top=self.top, depth=self.depth)
        return residual, report

    def run(self):
        """Clear the pocket: (strokes, residual, report)."""
        self.clear_islands()
        self.restart_islands()
        self.creep_corners()
        self.finish_walls()
        self.take_the_rest()
        residual, report = self.report()
        return self.strokes, residual, report
