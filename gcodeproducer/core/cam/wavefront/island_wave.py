"""IslandWave — the fronts of one island of a wavefront plan."""

import math

from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, unary_union

from gcodeproducer.core.geometry.polygon_parts import polygons
from .contact import cut, cutting_pieces
from .regions import clear_of, clearance, eased, fronts, grow_clearance, roll_off_walls, sweep, without_slivers
from .relief import relieve
from .walls import wall_ends
from .wavefront_constants import (
    BOTH_WAYS_GAIN,
    FRONT_RUN_OUT,
    LINK_RUN_POINTS,
    MIN_GAIN_MM2,
    RAISE_PATIENCE,
    RAISE_PATIENCE_MAX,
    RELIEF_LEAVE,
    RELIEF_ROUNDS,
    RELIEF_WORTH,
    ROLL_STEPOVER,
    STEADY_STEPOVER,
    STUCK_SPOT,
    SWEEP_SEGMENTS,
)


class IslandWave:
    """Grow one island as if it were alone, cutting only where real stock remains.

    ``own`` is the stock this island would see by itself; it keeps the fronts
    concentric when they reach space another island has opened. A shared
    island leaves arcs that mostly belong to a neighbour for that neighbour.
    ``region``, if given, is the stretch of the centre region this island
    works; its edges that are not pocket wall are not fronts.

    The pocket's live stock, the strokes and the links belong to the
    clearing (:class:`PocketClearing`); this class holds what is the island's
    own: its stock, its cleared region, the stepover level in use and the
    spots no stepover could take.
    """

    def __init__(self, clearing, index, centre, own, shared, focus=None, region=None):
        c = self.c = clearing
        self.index, self.centre, self.own, self.shared = index, centre, own, shared
        self.here = c.allowed if region is None else region
        self.edge = c.wall if region is None else region.boundary
        self.own_clear = clearance(self.here, own, c.radius)
        self.first_level, self.passes, self.arcs, self.blocked = 0, 0, 0, False
        # stepover level in use; passes at it; passes to wait before a larger one is tried again
        self.steady, self.since, self.patience = 0, 0, RAISE_PATIENCE
        self.easing = c.relief and c.measure == "width"
        # focus is the middle of the front last cut. Where it is given, that front is followed until it
        # is finished; elsewhere the front nearest the cutter goes next, which keeps links short and
        # measured better on the L-shape, cross and square with a boss.
        self.focus, self.follow = focus, focus is not None
        # Spots no stepover could take, kept out of later fronts so the rest of the pocket goes on.
        self.stuck, self.stuck_zone = [], None
        self.progressed, self.used = False, None

    # ------------------------------------------------------------------ passes
    def run(self):
        """Cut fronts until none is left or none can be cut: (passes, front arcs, blocked)."""
        c = self.c
        while not c.out_of_time():
            part = self.nearest_part()
            if part is None:
                break
            self.advance(part)
            if not self.progressed:
                if self.focus is None:
                    break
                self.focus = None  # The front being followed cannot be cut at all: give every front a turn.
                continue
            self.passes += self.used is not None
            self.adapt()
        c.stuck_spots.extend(self.stuck)
        return self.passes, self.arcs, self.blocked

    def nearest_part(self):
        """The piece of this island's cleared region nearest its start, or None when nothing is left."""
        parts = [g for g in polygons(self.own_clear) if g.area > 1e-6]
        return min(parts, key=lambda g: g.distance(Point(self.centre))) if parts else None

    def adapt(self):
        """Choose the stepover level the next pass starts at.

        A larger stepover is tried again only now and then. A front that takes
        0.5 mm but not 0.65 mm would otherwise have every pass replayed twice,
        once to be refused.
        """
        c, used = self.c, self.used
        if used is not None:
            if used < self.steady:
                # It took more: try more again at once.
                self.steady, self.since, self.patience = used, RAISE_PATIENCE, RAISE_PATIENCE
            elif used > self.steady:
                # Dropped: climb back without waiting.
                self.steady, self.since, self.patience = used, RAISE_PATIENCE, RAISE_PATIENCE
            elif self.first_level < self.steady and c.stepovers[self.steady] < STEADY_STEPOVER:
                self.since = self.patience  # A thin peel: keep trying for a thicker one every pass.
            elif self.first_level < self.steady:
                # The larger one was refused: wait longer.
                self.since, self.patience = 0, min(2 * self.patience, RAISE_PATIENCE_MAX)
            else:
                self.since += 1
        self.first_level = max(0, self.steady - 1) if self.since >= self.patience else self.steady

    def advance(self, part):
        """One pass: step ``part`` out by the largest stepover its fronts take, trying smaller ones in turn."""
        c = self.c
        self.progressed, self.used, zone, self.blocked = False, None, None, False
        last = len(c.stepovers) - 1
        for level in range(self.first_level, len(c.stepovers)):
            stepover = c.stepovers[level]
            grown = part.buffer(stepover, quad_segs=SWEEP_SEGMENTS).intersection(self.here)
            runs = fronts(part, grown, self.edge, zone=zone)
            if self.stuck_zone is not None:
                runs = clear_of(runs, self.stuck_zone)
            failed, peaks = self.cut_fronts(part, runs, level, zone)
            self.blocked = bool(failed)
            if failed and level == last and peaks:
                # Even the smallest stepover is refused here: typically a thin wedge where a front
                # meets the wall at a shallow angle, or a tight inside corner of the stock. Leave
                # a cutter-sized spot round each refusal and let the fronts go on round it; the
                # corner moves and the wall finish come back for what is left.
                self.stuck.extend(peaks)
                self.stuck_zone = unary_union([Point(q).buffer(STUCK_SPOT * c.radius, quad_segs=8) for q in self.stuck])
                self.progressed, self.blocked = True, False
                break
            if not failed or c.out_of_time():
                break
            zone = unary_union(failed).buffer(max(1.0, 2 * stepover))
            part = self.nearest_part()

    # ------------------------------------------------------------------ fronts
    def cut_fronts(self, part, runs, level, zone):
        """Cut the fronts of one stepover: (fronts refused, spots where they were over the limit)."""
        c = self.c
        failed, halt, peaks = [], False, []
        while runs and not halt:
            # Stay with one front. Round a boss two fronts set off opposite ways; taking whichever
            # is nearer advances both, and they meet head-on on the far side in a narrowing pinch.
            # One front followed all the way round breaks through into the space the spiral opened.
            run, closed, side = self.next_run(runs)
            shapes, ends = self.shapes(run, closed, part, level)
            before = len(peaks)
            done, skip, near_stuck, path, kept, trial = self.try_shapes(
                shapes, ends, run, closed, side, level, zone, peaks
            )
            if skip:
                continue
            if done is None:
                failed.append(LineString(run))
                if near_stuck is not None and len(peaks) == before:
                    peaks.append(near_stuck)
                # Retry this front lighter before turning to another; only when it cannot be
                # cut at all do the others get their turn. Trying the others at the same heavier
                # stepover first refuses them too, and the lighter retry then cuts one front in
                # each arm in turn, crossing the pocket between arms on every pass.
                halt = zone is None and level < len(c.stepovers) - 1
                continue
            if c.trace is not None:
                c.trace.append(
                    {
                        "island": self.index,
                        "stepover_mm": c.stepovers[level],
                        "retry": zone is not None,
                        "wall_ended": path is shapes[0] and c.wall_pull_back and not closed,
                        "run_start_xy": run[0],
                        "run_end_xy": run[-1],
                        "pieces": len(done),
                        "path_mm": LineString(path).length,
                        "path_end_xy": path[-1],
                        "outcome": "cut" if done else "air",
                    }
                )
            followed = self.take(run, path, done, kept, trial, level)
            # Stay with this stretch of front, also while it passes through space already
            # open; the others wait their turn.
            halt = zone is None and (bool(done) or followed)
        return failed, peaks

    def next_run(self, runs):
        """Take the next front off ``runs``: (points, closed, side the stock is on: 1 left, -1 right)."""
        c = self.c
        if self.focus is None:
            at = c.strokes[-1].points[-1] if c.strokes else self.centre
            pick = min(range(len(runs)), key=lambda k: math.dist(at, runs[k][0][0]))
        else:
            pick = min(range(len(runs)), key=lambda k: LineString(runs[k][0]).distance(Point(self.focus)))
        run, closed = runs.pop(pick)
        side = 1
        if c.both_ways and not closed and c.strokes:
            # Cut it from whichever end is nearer: the far end would mean travelling the
            # whole front back over cut ground first. Against its run that is conventional.
            cutter = c.strokes[-1].points[-1]
            if math.dist(cutter, run[-1]) + BOTH_WAYS_GAIN * c.radius < math.dist(cutter, run[0]):
                run, side = run[::-1], -1
        return run, closed, side

    def shapes(self, run, closed, part, level):
        """The ways a front may be shaped, in the order tried: (paths or callables building one, wall-end notes)."""
        c = self.c
        ends = None

        def plain():
            return eased(run, closed, part, c.allowed, c.blend)

        # Sweep the wall at the arc ends; only at ROLL_STEPOVER or below fall back to
        # rolling off before the wall, so a lighter cut gets to try the wall first.
        if c.wall_pull_back and not closed:
            ends, others = [], []
            shapes = [
                wall_ends(run, part, self.own, c.radius, c.allowed, c.rings, c.blend, note=ends, alternatives=others),
                *others,
            ]
            if c.stepovers[level] <= ROLL_STEPOVER or level == len(c.stepovers) - 1:
                shapes.append(plain)
        elif not closed:
            # No hooks: leave the wall alone; the front turns off short of it toward
            # cleared ground and the crescent there is left.
            shapes = [roll_off_walls(plain(), part, c.allowed, c.wall, c.radius)]
        else:
            shapes = [plain()]
        if self.stuck_zone is not None:
            shapes.append(plain)
        return shapes, ends

    def try_shapes(self, shapes, ends, run, closed, side, level, zone, peaks):
        """Replay the front in each shape until one is within the limit.

        Returns (cuts or None if refused, left to a neighbour, a stuck spot it
        ran into, the path used, the stretches travelled, the stock after).
        """
        c = self.c
        done, skip, near_stuck, path, kept, trial = None, False, None, None, [], c.stock
        left_over = []
        for candidate in shapes:
            # Fallback shapes are callables, built only when the shapes before them fail.
            path = candidate() if callable(candidate) else candidate
            if self.stuck_zone is not None and len(path) > 1 and LineString(path).intersects(self.stuck_zone):
                # An end along the wall would run into a spot left as stuck. If no shape is
                # left, the spot grows to take this front's end in too.
                touch = nearest_points(LineString(path), self.stuck_zone)[0]
                near_stuck = (touch.x, touch.y)
                continue
            if len(path) < 2:
                continue
            pieces = cutting_pieces(path, c.stock, c.radius, run_out=FRONT_RUN_OUT * c.radius, run_in=1.0)
            if self.shared and pieces:
                points = [q for piece in pieces for q in piece]
                if sum(c.owner(q) == self.index for q in points) < len(points) / 2:
                    skip = True  # A neighbour finishes this stretch; do not advance through it.
                    break
            where = {
                "run": run,
                "closed": closed,
                "zone": zone,
                "first_shape": path is shapes[0],
                "ends": ends,
            }
            done, trial, kept = self.cut_pieces(path, pieces, level, side, peaks, left_over, where)
            if done is not None:
                break
        return done, skip, near_stuck, path, kept, trial

    def cut_pieces(self, path, pieces, level, side, peaks, left_over, where):
        """Replay the stretches of one shaped front that meet stock.

        Returns (cuts [(points, peak, tally)] or None if the front is refused,
        the stock after them, the stretches of the path travelled).
        """
        c = self.c
        stepover = c.stepovers[level]
        trial, done, kept, search, changed = c.stock, [], [], 0, False
        for piece in pieces:
            if self.easing:
                # Where this piece lies in the path, for what is swept from the island's own stock.
                first = path.index(piece[0], search)
                last = path.index(piece[-1], first)
                kept.append(path[search : first + 1])
                search = last
                if c.for_the_wall_pass(piece, trial):
                    # A scrap against the wall: the pass along the wall takes it with the
                    # crescents. Going to it now is a move of its own, often with a lift.
                    kept.append(piece)
                    c.scraps += 1
                    continue
            at, tally = [], [0.0, 0.0, 0.0]
            peak, after = cut(
                piece,
                trial,
                c.radius,
                c.sample_step,
                where=at,
                tally=tally,
                stop_above=c.limit,
                measure=c.measure,
                ends=c.end_allowance,
            )
            spot = None
            if peak > c.limit and at:
                where_over = LineString(piece).interpolate(at[0])
                spot = (where_over.x, where_over.y)
            if peak > c.limit and self.easing:
                # One stretch of the front is over the limit: ease that stretch back, and if it
                # still is, leave its stock standing. The rest of the front is cut as it is.
                eased_piece, peak, after, tally = self.ease(piece, trial, level, side, peak, after, tally)
                if peak > c.limit or eased_piece is None:
                    if LineString(piece).length > RELIEF_LEAVE * c.radius:
                        # Too long a stretch to leave standing: the front is refused.
                        done = None
                        if spot is not None:
                            peaks.append(spot)
                        break
                    if spot is not None:
                        left_over.append(spot)
                    if c.trace is not None:
                        c.trace.append(
                            {
                                "island": self.index,
                                "stepover_mm": stepover,
                                "retry": where["zone"] is not None,
                                "run_start_xy": where["run"][0],
                                "run_end_xy": where["run"][-1],
                                "peak_deg": peak,
                                "piece_mm": LineString(piece).length,
                                "outcome": "piece_left",
                            }
                        )
                    changed = True
                    continue
                piece, changed = eased_piece, True
            elif peak > c.limit:
                done = None
                if spot is not None:
                    peaks.append(spot)
                if c.trace is not None:
                    hooked = where["first_shape"] and c.wall_pull_back and not where["closed"]
                    c.trace.append(
                        {
                            "island": self.index,
                            "stepover_mm": stepover,
                            "retry": where["zone"] is not None,
                            "wall_ended": hooked and len(path) > 0,
                            "ends": list(where["ends"]) if hooked else None,
                            "run_start_xy": where["run"][0],
                            "run_end_xy": where["run"][-1],
                            "peak_deg": peak,
                            "peak_at_mm": at[0] if at else None,
                            "piece_mm": LineString(piece).length,
                            "piece_end_xy": piece[-1],
                            "outcome": "over_limit",
                        }
                    )
                break
            if self.easing:
                kept.append(piece)
            if trial.area - after.area >= MIN_GAIN_MM2:
                done.append((piece, peak, tally))
            trial = after
        if self.easing and done is not None:
            kept.append(path[search:])
            if changed and not done:
                # Every stretch that meets stock was left standing: no pass at all. Try a
                # smaller stepover.
                done = None
                peaks.extend(left_over)
            del left_over[:]
        return done, trial, kept

    def ease(self, piece, trial, level, side, peak, after, tally):
        """Ease a stretch that is over the limit back toward cleared ground: (points or None, peak, stock, tally).

        None, or a peak still over the limit, means it could not be eased, or
        only so far that the next stepover down would take more per mm of travel.
        """
        c = self.c
        eased_piece = piece
        for _ in range(RELIEF_ROUNDS):
            eased_piece = relieve(
                eased_piece,
                trial,
                c.radius,
                c.limit,
                c.sample_step,
                most=c.stepovers[level],
                ends=c.end_allowance,
                side=side,
            )
            if (
                eased_piece is None
                or len(eased_piece) < 2
                or LineString(eased_piece).difference(c.allowed).length > 1e-3
            ):
                break
            tally = [0.0, 0.0, 0.0]
            peak, after = cut(
                eased_piece,
                trial,
                c.radius,
                c.sample_step,
                tally=tally,
                stop_above=c.limit,
                measure=c.measure,
                ends=c.end_allowance,
            )
            if peak <= c.limit:
                break
        if peak <= c.limit and eased_piece is not None and level < len(c.stepovers) - 1:
            # Eased back so far that the next stepover down would take more per mm of
            # travel: no gain, that one is the better cut.
            travel_mm = LineString(eased_piece).length
            if trial.area - after.area < RELIEF_WORTH * c.stepovers[level + 1] * travel_mm:
                eased_piece = None
        return eased_piece, peak, after, tally

    def take(self, run, path, done, kept, trial, level):
        """Commit a front's cuts and move the island on; True if a followed front moved without cutting."""
        c = self.c
        stepover = c.stepovers[level]
        for piece, peak, tally in done:
            at = path.index(piece[0]) if piece[0] in path else None
            ahead = path[max(0, at - LINK_RUN_POINTS) : at + 1] if at is not None and at > 0 else None
            c.commit("front", piece, stepover, peak, run_in=ahead)
            to = path.index(piece[-1]) if piece[-1] in path else None
            c.run_off = path[to : to + LINK_RUN_POINTS + 1] if to is not None and to < len(path) - 1 else None
            c.count(tally)
        if done:
            trial = without_slivers(trial)
            c.cleared = grow_clearance(c.stock_clear(), c.allowed, trial, path, c.radius)
        c.stock = trial
        before = self.own.area
        if self.easing:
            # Only what was travelled: a stretch left standing is still this island's to cut.
            for stretch_cut in kept:
                if len(stretch_cut) > 1:
                    self.own = sweep(stretch_cut, self.own, c.radius)
        else:
            self.own = sweep(path, self.own, c.radius)
        self.own_clear = grow_clearance(self.own_clear, self.here, self.own, path, c.radius)
        # A pass through air counts only if it moved the front on; otherwise it would repeat for ever.
        moved = bool(done) or before - self.own.area > MIN_GAIN_MM2
        self.progressed = self.progressed or moved
        followed = self.focus is not None and moved
        if self.follow and (done or followed):
            middle = LineString(run).interpolate(0.5, normalized=True)
            self.focus = (middle.x, middle.y)
        if done:
            self.arcs += len(done)
            self.used = level if self.used is None else self.used
        return followed
