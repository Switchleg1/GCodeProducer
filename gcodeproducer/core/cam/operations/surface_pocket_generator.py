"""SurfacePocketGenerator: Pocket limited by the model surface.

Full-area clearing at each depth, protecting all model material above it."""

from __future__ import annotations
from .operation_generator import OperationGenerator
from shapely.geometry import box
from shapely.ops import unary_union
from .operations_constants import STEP_UP_TALL_MARGIN, SURFACE_SKIN
from gcodeproducer.core.cam.wavefront import plan_levels
from gcodeproducer.core.cam.paths import machining_areas
from .pocket_generator import pocket_paths
from .operations_constants import DEEP_CUT_MM2
from .operations_constants import STEP_UP_SHORTEST, STEP_UP_CLEAR
import numpy as np
from shapely.geometry import LineString
from .operations_constants import STEP_UP_LEAST_MM2
from shapely.geometry.polygon import orient
from gcodeproducer.core.geometry.polygon_parts import polygons
from shapely.ops import linemerge
from .operations_constants import SLOPE_PASSES, SLOPE_STEP_MIN, SLOPE_SAME
from shapely import segmentize
from gcodeproducer.core.cam.surface_paths import follow_heights
from .operations_constants import SLOPE_AIR
from shapely import STRtree
from shapely.geometry import Point
from gcodeproducer.core.jobs.path import Path
from .operations_constants import SLOPE_JOIN_STEPS, SLOPE_SLANT
from shapely.geometry import LineString as _Line
from shapely import BufferJoinStyle
from gcodeproducer.core.cam.engagement import over_limit, plan_engagement
from gcodeproducer.core.cam.wavefront.app_paths import engagement_width
from gcodeproducer.core.cam.planner.pass_scheduler import drop_air_paths
from .clearing_region import pocket_area
from .surface_common import prepare_surface
from .operations_constants import ADAPTIVE_STEP_UPS
import math
from .surface_common import drop_surface
from gcodeproducer.core.cam.surface_simplifier import simplify3d


class SurfacePocketGenerator(OperationGenerator):
    """Pocket limited by the model surface: each depth clears what stands free of the model there."""

    kinds = ("pocket",)
    clearing = True
    needs_closed = True
    allows_sloped = True

    @staticmethod
    def free_at(run, region, limit, z, planning, edge=None):
        """(free region, active tabs) the cutter may work in at ``z``."""

        blocked = planning.shadow.at(z)
        active = [box(lo[0], lo[1], hi[0], hi[1]) for lo, hi in planning.tabs if z < hi[2] - 1e-6]
        if active:
            blocked = unary_union([blocked] + active)
        base = region if edge is None else unary_union([region, edge])
        free = base if blocked.is_empty else base.difference(blocked)
        if limit is not None:
            free = free.intersection(limit)
        free = free.buffer(0)
        return free, active

    def level_free(self, run, region, limit, z, above, planning, edge=None, follow=None, part_stock=False):
        """(free region, active tabs) of the depth at ``z``.

        Following the surface, the depth works the area free at the depth
        above: where the model rises between the two depths the cutter rides up
        it instead of stopping at its shadow (see lift).

        part_stock: keep the stock to leave from the part (its shadow and the
        tabs) here, not from the selected area's edge. That edge is a wall the
        cutter does not cross, whether there is material beyond it or not: the
        cutter's edge may come up to it (plus Overcut), and no closer to the
        part than the stock to leave.
        """

        free, active = self.free_at(run, region, limit, z, planning, edge)
        if part_stock and run.op.stock > 0:
            free = free.difference(self.blocked(z, active, planning).buffer(run.op.stock)).buffer(0)
        if follow is None or above <= z + 1e-6:
            return free, active
        wider, _ = self.free_at(run, region, limit, above, planning, edge)
        if active:
            wider = wider.difference(unary_union(active))
        if part_stock and run.op.stock > 0:
            wider = wider.difference(self.blocked(above, active, planning).buffer(run.op.stock))
        return wider.union(free).buffer(0), active

    @staticmethod
    def blocked(z, active, planning):
        """The part's shadow at ``z`` and the tabs active there."""

        shadow = planning.shadow.at(z)
        return unary_union([shadow, *active]) if active else shadow

    def adaptive_free(self, run, region, limit, z, above, planning, edge=None):
        """(free region, active tabs) Adaptive works at depth ``z`` under the depth ``above``.

        Stock the cutter could not reach at the depth above (the fillet a round
        cutter leaves in a concave corner of that depth's walls) still stands
        there at full height. Where this depth's wall has moved out by less
        than that fillet, cutting it here would cut two depths at once, so it
        is kept out of this depth's area as a wall. It depends only on the two
        areas, not on the paths, so depths can still be planned ahead.
        """

        free, active = self.level_free(run, region, limit, z, above, planning, edge, None, part_stock=True)
        if above < run.start - 1e-6 and not free.is_empty:
            upper, _ = self.level_free(run, region, limit, above, above, planning, edge, None, part_stock=True)
            reached = upper.buffer(-run.radius).buffer(run.radius + 1e-3, quad_segs=16)
            fillets = upper.difference(reached).intersection(free)
            if fillets.area > 1e-6:
                free = free.difference(fillets.buffer(STEP_UP_TALL_MARGIN)).buffer(0)
        return free, active

    def plan_ahead(self, run, region, limit, surface_top, planning, edge=None, follow=None):
        """Adaptive clearing: plan every depth at once, in worker processes; {z: (material, plan)}.

        A depth's plan needs only that depth's free region and the material there,
        and cutting one depth never changes the material below it, so the depths
        are independent. The loop still checks each plan's material before use.
        """

        op = run.op
        if op.strategy != "adaptive" or run.count < 2:
            return {}
        jobs, above = [], run.start
        for i in range(run.count):
            z = run.depth(i)
            if z >= surface_top - 1e-6:
                continue
            # Adaptive plans the flat area only; the slope up to the depth above is a band of its own.
            free, active = self.adaptive_free(run, region, limit, z, above, planning, edge)
            above = z
            if active or free.is_empty or free.buffer(-(run.radius + op.stock)).is_empty:
                continue
            jobs.append((z, free, planning.material.planar_at(z), min(run.step, run.start - z)))
        if len(jobs) < 2:
            return {}
        plans = plan_levels(
            op,
            [(free, material, step) for _, free, material, step in jobs],
            run.diameter,
            run.direction,
            stock_applied=True,
        )
        return {z: (material, plan) for (z, _, material, _), plan in zip(jobs, plans)}

    def level_paths(
        self, run, region, limit, z, planning, edge=None, ahead=None, above=None, follow=None, step_up=None
    ):
        """(free region, areas) the cutter can clear at ``z``.

        step_up: (level below, depth above) for an Adaptive step-up level
        between two depths: see step_up_paths.
        """

        op = run.op
        above = run.start if above is None else above
        # Adaptive's engagement checks apply only at the planned Z.
        adaptive = op.strategy == "adaptive"
        if adaptive and step_up is None:
            free, active = self.adaptive_free(run, region, limit, z, above, planning, edge)
        else:
            free, active = self.level_free(
                run, region, limit, z, above, planning, edge, None if adaptive else follow, part_stock=adaptive
            )
        if adaptive and step_up is None and above < run.start - 1e-6 and not free.is_empty:
            # Stock the depth above actually left standing in this depth's area (what its wall
            # passes could not take) would be cut here at two depths' height. Beyond a trace,
            # it is kept out as a wall, and the depth is planned now instead of from the plan
            # made ahead, which did not know of it.
            standing = planning.material.planar_at(above)
            standing = None if standing is None else standing.intersection(free)
            if standing is not None and standing.area > DEEP_CUT_MM2:
                free = free.difference(standing.buffer(STEP_UP_TALL_MARGIN)).buffer(0)
                ahead = None
        if free.is_empty or free.buffer(-(run.radius + op.stock)).is_empty:
            return free, None
        if step_up is not None:
            band = self.step_up_paths(run, region, limit, z, planning, edge, free, step_up)
            return free, [band] if band else []
        try:
            options = {}
            if op.strategy == "adaptive":
                material = planning.material.planar_at(z)
                options = dict(
                    material=material,
                    cutting=run.cutting,
                    tool_type=run.tool.get("type", "endmill"),
                    tabs=bool(active),
                    depth_step=min(run.step, run.start - z),
                    warn=planning.mark_partial,
                    depth_label=f"Z{z:g}",
                    stock_applied=True,
                )
                early = (ahead or {}).get(z)
                if early is not None and _same(early[0], material):
                    options["planned"] = early[1]
            paths = pocket_paths(
                op,
                [],
                free,
                run.diameter,
                run.direction,
                planning.ctx.log if op.strategy == "adaptive" else None,
                **options,
            )
        except ValueError as exc:
            if "too small" not in str(exc):
                raise
            return free, []
        areas = machining_areas(paths, "pocket", free) if paths else []
        return free, areas

    def step_up_paths(self, run, region, limit, z, planning, edge, free, step_up):
        """Planar passes at ``z`` over the stair a deeper level left beside the part.

        The level below cleared its own free area; this level's free area
        reaches further in to the model. Starting from where the cutter is
        clear of the material actually left at ``z``, passes step in to the
        model one engagement-limit width at a time (slope_band, kept flat),
        so each takes the step beside it. The cutter never works deeper than
        the distance to the depth above (step_up[1]): stock still standing at
        that depth (left there by the depth above) is treated as a wall and
        not approached.
        """

        ceiling = step_up[1]
        material = planning.material.planar_at(z)
        if material is None:
            return []
        tall = planning.material.planar_at(ceiling)
        if tall is not None and not tall.is_empty:
            free = free.difference(tall.intersection(free).buffer(STEP_UP_TALL_MARGIN)).buffer(0)
        outer = free.buffer(-run.radius)
        if outer.is_empty:
            return []
        # (A little further than the cutter's radius: a pass must not begin grazing the stock.)
        inner = outer.difference(
            material.intersection(free.buffer(run.radius)).buffer(run.radius + STEP_UP_CLEAR, quad_segs=32)
        )
        if inner.is_empty:
            return []
        paths = self.slope_band(run, None, free, inner=inner, shortest=STEP_UP_SHORTEST)
        return self.worth_cutting(paths, material, run.radius)

    @staticmethod
    def worth_cutting(paths, material, radius):
        """The step-in passes that take stock, in order; the rest are dropped.

        The passes are edges of regions grown a step at a time, so some come
        out as a lap round ground the level below already cleared, or as a
        dot where two edges meet at a corner of the blank: each would be a
        travel, a descent and a lift for nothing. A pass is kept only if it
        removes more than STEP_UP_LEAST_MM2 of the stock standing when its
        turn comes (after the passes before it).
        """

        kept = []
        for path in paths or []:
            points = np.asarray(path.points, float)[:, :2]
            if path.closed:
                points = np.vstack((points, points[:1]))
            if len(points) < 2:
                continue
            swept = LineString(points).buffer(radius, quad_segs=16)
            if material.intersection(swept).area <= STEP_UP_LEAST_MM2:
                continue
            material = material.difference(swept)
            kept.append(path)
        return kept

    @staticmethod
    def slope_band(run, flat, wide, follow=None, z=None, ceiling=None, inner=None, shortest=None):
        """Passes up the slope between this depth and the one above, for adaptive clearing.

        The flat area is cleared first. Its cutter-centre region is then grown
        by one step at a time, each step a width the engagement limit allows,
        and the new edge inside the wider region (free at the depth above) is
        one pass: lifted onto the model, every pass is higher than the one
        before, so it takes only the step beside it and never cuts under a
        pass already made. Edges keep the stock on their right (climb).
        """

        op = run.op
        offset = run.radius  # stock to leave is already kept from the part (level_free)
        inner, outer = (flat.buffer(-offset) if inner is None else inner), wide.buffer(-offset)
        if inner.is_empty or outer.difference(inner).area < 1e-3:
            return []
        step = max(SLOPE_STEP_MIN, run.diameter * op.stepover / 100)
        width = outer.hausdorff_distance(inner)
        pieces = []  # (step number, points, closed)
        least = run.radius if shortest is None else shortest
        previous = inner
        for k in range(1, min(SLOPE_PASSES, int(width / step) + 2) + 1):
            # The cutter-centre area after this pass: a step further out, but never past the wall.
            # Its edge is the pass, less the stretches the pass before already ran (along a wall
            # it had reached); the last pass runs along the wall itself, over less than a step.
            grown = inner.buffer(k * step, quad_segs=8).intersection(outer)
            done = previous.boundary.buffer(SLOPE_SAME)
            for part in polygons(grown):
                part = orient(part, sign=1.0)
                for ring in (part.exterior, *part.interiors):
                    line = LineString(ring.coords)
                    fresh = line.difference(done)
                    if fresh.is_empty:
                        continue
                    if fresh.geom_type == "LineString" and fresh.equals(line):
                        pieces.append((k, np.asarray(line.coords, float)[:-1], True))
                        continue
                    if fresh.geom_type == "MultiLineString":
                        fresh = linemerge(fresh)
                    for piece in getattr(fresh, "geoms", [fresh]):
                        if piece.geom_type != "LineString" or piece.length < least:
                            continue
                        # GEOS keeps the line's direction in its pieces: still stock on the right.
                        pieces.append((k, np.asarray(piece.coords, float), False))
            previous = grown
            if outer.difference(grown).area < 1e-3:
                break
        if follow is not None:
            pieces = SurfacePocketGenerator.on_the_slope(pieces, run, follow, ceiling)
        return SurfacePocketGenerator.chain_band(pieces, outer.difference(inner), step, run.diameter, outer)

    @staticmethod
    def on_the_slope(pieces, run, follow, ceiling):
        """Only the stretches of each pass that lie on the slope, below the depth above.

        Where the model rises past the depth above, a lifted pass would ride at
        that depth through air the pass above has already cleared. A pass round
        a part of the model crosses several such patches of slope; cut whole,
        every pass would visit each patch in turn, lifting off and entering
        again between them. Split there, each patch is climbed and finished
        before the cutter moves on.
        """

        surface, floors = follow
        kept = []
        for k, points, closed in pieces:
            line = np.vstack((points, points[:1])) if closed else points
            dense = np.asarray(segmentize(LineString(line), surface.resolution).coords)[:, :2]
            low = follow_heights(surface, dense, run.radius, run.op.stock, floors) < ceiling - SLOPE_AIR
            if low.all():
                kept.append((k, points, closed))
                continue
            edges = np.flatnonzero(np.diff(np.r_[False, low, False].astype(int)))
            for first, last in zip(edges[::2], edges[1::2]):
                stretch = dense[first:last]
                if len(stretch) > 1 and LineString(stretch).length >= run.radius:
                    kept.append((k, stretch, False))
        return kept

    @staticmethod
    def chain_band(pieces, band, step, diameter, room=None):
        """Order the slope passes so the cutter finishes one stretch of slope before the next.

        A pass may be cut once every pass one step below it beside it is cut
        (it must never cut under a pass not yet made). Among the passes free
        to go, the nearest to where the cutter is goes next, so the cutter
        climbs the slope in one place and then moves on, instead of making
        each pass all round the model before the next. Each pass joins the last
        by a short step out where they are that close, so a stretch of slope is
        one path - one lead-in and one lead-out. Passes that run the same way
        (stretches of slope, not loops) are joined by riding back along the pass
        before last, which has cleared everything beside it, and stepping up.
        """

        if not pieces:
            return []
        lines = [LineString(np.vstack((points, points[:1])) if closed else points) for _, points, closed in pieces]
        tree = STRtree(lines)
        below = []
        for i, (k, _, _) in enumerate(pieces):
            near = tree.query(lines[i], predicate="dwithin", distance=1.5 * step)
            below.append({int(j) for j in near if pieces[int(j)][0] == k - 1})
        done, order, at = set(), [], None
        while len(done) < len(pieces):
            free = [i for i in range(len(pieces)) if i not in done and below[i] <= done]
            if not free:  # cannot happen with a well-formed band; take the lowest left rather than loop
                free = [min((i for i in range(len(pieces)) if i not in done), key=lambda i: pieces[i][0])]
            if at is None:
                pick = min(free, key=lambda i: (pieces[i][0], i))
            else:
                pick = min(free, key=lambda i: lines[i].distance(Point(at)))
            done.add(pick)
            k, points, closed = pieces[pick]
            if closed and at is not None:  # start a loop where it is nearest the cutter
                first = int(np.argmin(np.linalg.norm(points - np.asarray(at), axis=1)))
                points = np.vstack((points[first:], points[:first]))
            if closed:
                points = np.vstack((points, points[:1]))
            order.append(points)
            at = points[-1]
        reach = SLOPE_JOIN_STEPS * step

        def turn_into(here, points, room):
            """A half turn from the ride back into the next pass, so it meets the stock tangentially.

            Stepping straight across into it would drive the cutter's side into the
            face the pass is to cut; turning round behind its start, it comes onto it
            along its own way. Left out where the turn would leave the pocket.
            """
            start = points[0]
            ahead = points[min(len(points) - 1, 1)] - start
            gap = start - here
            size, run_ = float(np.linalg.norm(gap)), float(np.linalg.norm(ahead))
            if size < 1e-6 or run_ < 1e-9:
                return []
            u, bulge = gap / size, -ahead / run_
            centre, rho = (here + start) / 2, size / 2
            turn = [centre + rho * (-u * np.cos(t) + bulge * np.sin(t)) for t in np.linspace(0.0, np.pi, 9)[1:-1]]
            if room is not None:
                if not room.buffer(1e-6).covers(_Line([here, *turn, start])):
                    return []
            return turn

        paths, chain, made = [], [], []
        for points in order:
            if chain and np.linalg.norm(points[0] - chain[-1]) <= reach:
                chain.extend(points)
                made.append(points)
                continue
            if chain and made:
                # Back to the start along the pass before last: everything beside it is cut, so the
                # cutter rides back through cleared slope and steps up into the next pass. After the
                # first pass of a stretch there is none yet; that pass itself is cut on both sides
                # but the stock it left, which the cutter only grazes going back.
                back = made[-2] if len(made) >= 2 else made[-1]
                a = int(np.argmin(np.linalg.norm(back - chain[-1], axis=1)))
                b = int(np.argmin(np.linalg.norm(back - points[0], axis=1)))
                if (
                    a > b
                    and np.linalg.norm(back[a] - chain[-1]) <= reach
                    and np.linalg.norm(back[b] - points[0]) <= reach
                ):
                    chain.extend(back[b : a + 1][::-1])
                    turn = turn_into(back[b], points, room)
                    if turn:
                        chain.extend(turn)
                        chain.extend(points)
                    else:
                        # No room to turn round behind it (it starts against a wall): come onto it at a
                        # slant a little way along, leaving its very start beside the wall.
                        along = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
                        j = min(int(np.searchsorted(along, SLOPE_SLANT * step)), len(points) - 1)
                        chain.extend(points[j:])
                    made.append(points)
                    continue
            if len(chain) > 1:
                paths.append(Path("cut", np.asarray(chain, float), width=diameter))
            chain, made = list(points), [points]
        if len(chain) > 1:
            paths.append(Path("cut", np.asarray(chain, float), width=diameter))
        return paths

    def generate(self, run, selection, planning):

        op, ctx, material = run.op, planning.ctx, planning.material
        region, surface_top = prepare_surface(run, selection, planning)
        region, limit, blank = pocket_area(run, selection, planning, by_model=True, region=region)
        edge = self.blank_edge(op, region, limit, blank)
        if op.area_order == "area":
            ctx.log(f"  {op.name}: the reachable area changes with depth; machining each depth across all areas")
        produced = reachable = lifted = 0
        follow, step_ups = self.slopes(run, region, planning)
        ahead = self.plan_ahead(run, region, limit, surface_top, planning, edge, follow)
        levels = self.levels(run, surface_top, step_ups)
        raised = 0
        measured = {}  # Adaptive: what the fronts, and the passes along the walls, came to on the shared measure
        for z, above, step_up in levels:
            if step_up is not None and z >= surface_top - 1e-6:
                continue
            free, areas = self.level_paths(run, region, limit, z, planning, edge, ahead, above, follow, step_up)
            ceiling = above
            if areas is None:
                if step_up is None:
                    ctx.log(
                        f"  {op.name}: Z{z:g} has no area the cutter can reach above the model surface; pass skipped"
                    )
                continue
            raised += bool(areas) and step_up is not None
            reachable += len(areas)
            remaining = material.planar_at(z)
            adaptive_depth = op.strategy == "adaptive" and step_up is None
            # Stock the depth above left standing (crescents along its walls): cutting it here
            # would cut deeper than the step.
            tall = material.planar_at(above) if adaptive_depth else None
            deep = 0.0

            def batches(z=z, above=above, free=free, areas=areas):
                yield from enumerate(areas)
                if adaptive_depth and run.direction != "conventional" and not planning.debug_partial:
                    # Adaptive fronts turn off short of the walls and leave crescents along them. Taken
                    # now, they are one step high; left, the next depth meets them at twice that. Passes
                    # step in to the wall over what is actually left (see step_up_paths).
                    band = self.step_up_paths(run, region, limit, z, planning, edge, free, (z, above))
                    if band:
                        yield len(areas), band

            for ai, planned in batches():
                remaining = material.planar_at(z) if ai >= len(areas) else remaining
                if follow is not None:
                    # Adaptive's own paths are planned in the flat area, where the model is below this
                    # depth: lifting them would only turn grid round-off at the model's edge into 3D moves,
                    # each split off and entered again on its own. Only its slope passes ride up.
                    planned = [
                        self.lift(path, z, ceiling, follow, run)
                        if op.strategy != "adaptive" or getattr(path, "slope", False)
                        else path
                        for path in planned
                    ]
                    planned = [path for path in planned if path is not None]
                    if not planned:
                        continue
                    lifted += sum(np.asarray(path.points).shape[1] == 3 for path in planned)
                planned[0].stay_down, planned[0].stay_down_from = False, None
                # Adaptive paths were planned against this same material and only cut where it is;
                # checking them for air again would buffer every long chain for nothing.
                if planning.skip_air and remaining is not None and op.strategy != "adaptive":
                    planned = drop_air_paths(planned, remaining, run.radius, op.name, ctx.log)
                    if not planned:
                        continue
                height = min(run.step, run.start - z) if step_up is None else step_up[1] - z
                planning.add_warnings(
                    plan_engagement(
                        planned, planning.job, op, run.tool, None, remaining, floor=z, skin=SURFACE_SKIN * height
                    )
                )
                if op.strategy == "adaptive":
                    tally = measured.setdefault("walls" if ai >= len(areas) else "fronts", [0.0, 0.0, 0.0])
                    widest, over, cutting = over_limit(planned, engagement_width(op))
                    tally[:] = max(tally[0], widest), tally[1] + over, tally[2] + cutting
                swept = material.remove_planar(planned, z, run.radius)
                if tall is not None and swept is not None and not tall.is_empty:
                    deep += swept.intersection(tall).area
                run.add_layer(planning, planned, z, height, ai)
                produced += 1
            if deep > DEEP_CUT_MM2:
                planning.add_warnings(
                    [
                        f"{op.name}: Z{z:g} cuts {deep:.1f} mm² of stock the depth above left standing "
                        f"above Z{above:g} (along its walls): deeper there than the depth of cut."
                    ]
                )
            if planning.debug_partial:
                break
        if not produced and reachable:
            ctx.log(f"  {op.name}: selected area already cleared by earlier operations; no cutting needed")
            return
        if not produced:
            raise ValueError(
                f"{op.name}: no machinable paths between the selection and the model surface "
                f"from Z{run.start:g} to Z{run.end:g}. Check that End Z is below the surface to machine "
                "(link it to a lower edge/face) and that the cutter fits."
            )
        ctx.log(
            f"  {op.name}: Pocket limited by the model surface, {produced} area/depth passes, "
            f"Z{run.start:g} to Z{run.end:g}"
            + (f"; {lifted} paths follow the surface up to the depth above" if follow else "")
            + (f"; {raised} adaptive step-up levels on the slopes" if raised else "")
        )
        self.report_widths(op, measured, ctx)

    @staticmethod
    def blank_edge(op, region, limit, blank):
        """Where the area reaches the blank's edge, the band to extend it by (None where nothing is)."""
        grow = op.material_limit + op.stock
        if blank is None or grow <= 1e-12 or op.strategy == "adaptive":
            return None
        # Clearing paths are offset by radius + stock to leave from every boundary. Stock to leave protects the
        # part, not the blank: where the region reaches the blank edge, extend it by the same amount so the cutter
        # edge still meets that edge (plus the material boundary limit) instead of leaving a wall of raw stock.
        edge = limit.difference(blank).intersection(region.buffer(grow + 1e-6, join_style=BufferJoinStyle.mitre))
        return None if edge.is_empty else edge

    def slopes(self, run, region, planning):
        """How Follow the surface takes the slope between two depths: (the surface to ride up, or None; how many
        step-up levels Adaptive adds between depths)."""
        op = run.op
        if not op.follow_surface:
            return None, 0
        if op.strategy != "adaptive":
            return self.follow_setup(run, region, planning), 0
        # Adaptive's engagement is planned in a plane. So the slope between two depths is taken by step-up levels:
        # after each depth, planar adaptive passes at heights between it and the depth above, each against the
        # material left there (a band beside the model).
        if run.direction == "conventional":
            planning.ctx.log(f"  {op.name}: step-up levels on slopes are cut climb only; none added.")
            return None, 0
        return None, ADAPTIVE_STEP_UPS

    @staticmethod
    def levels(run, surface_top, step_ups):
        """The levels the Pocket is cut at, (Z, the depth above, None or the (lower, upper) of a step-up level)."""
        levels, above = [], run.start
        for i in range(run.count):
            z = run.depth(i)
            if z >= surface_top - 1e-6:
                continue
            levels.append((z, above, None))
            rise = (above - z) / (step_ups + 1)
            if step_ups and rise >= SLOPE_STEP_MIN:
                heights = [z] + [round(z + k * rise, 3) for k in range(1, step_ups + 1)]
                levels.extend((u, above, (lower, above)) for lower, u in zip(heights, heights[1:]))
            above = z
        return levels

    @staticmethod
    def report_widths(op, measured, ctx):
        """Adaptive: how wide its fronts and its passes along the walls cut, against the limit."""
        for name, text in (("fronts", "fronts and links"), ("walls", "passes along the walls (not held to the limit)")):
            if name in measured:
                widest, over, cutting = measured[name]
                ctx.log(
                    f"  {op.name}: {text}: widest cut {widest * 100:.0f}% of the cutter, "
                    f"{over:.0f} of {cutting:.0f} mm over the {engagement_width(op) * 100:g}% limit"
                )

    @staticmethod
    def follow_setup(run, region, planning):
        """(drop-height grid, tab floors) for following the model within each depth."""

        surface = drop_surface(run, region.buffer(run.radius), planning)
        floors = [
            (
                box(lo[0], lo[1], hi[0], hi[1]).buffer(run.radius + run.op.stock + surface.resolution),
                math.ceil(float(hi[2]) * 1000 - 1e-9) / 1000,
            )
            for lo, hi in planning.tabs
        ]
        return surface, floors

    @staticmethod
    def lift(path, z, ceiling, follow, run):
        """The path with its depth varied: at ``z``, raised over the model (plus stock to leave) up to ``ceiling``.

        A flat depth stops at the model's shadow and leaves the slope above it
        as a step. Working the area free at the depth above instead, each point
        rides at the model's height under the cutter where that is above this
        depth, so the step is cut down to the surface in the same pass. Paths
        that stay flat are returned unchanged; a lifted closed contour is opened
        at its highest point so its lead ramps in down the slope.
        """

        surface, floors = follow
        xy = np.asarray(path.points, float)[:, :2]
        if len(xy) < 2 or ceiling <= z + 1e-6:
            return path
        if path.closed:
            xy = np.vstack((xy, xy[:1]))
        dense = np.asarray(segmentize(LineString(xy), surface.resolution).coords)[:, :2]
        depth = np.clip(follow_heights(surface, dense, run.radius, run.op.stock, floors), z, ceiling)
        if depth.max() <= z + 1e-6:
            return path
        if depth.min() >= ceiling - 1e-6:
            # Riding at the depth above all the way (along a wall the model stands above): that
            # depth's own pass cleared it, so this one would only rub the wall. Left out.
            return None
        points = np.column_stack((dense, depth))
        if path.closed:
            top = int(np.argmax(points[:-1, 2]))
            points = np.vstack((points[top:-1], points[: top + 1]))
        lifted = Path(path.feature, simplify3d(points), width=path.width, speed=path.speed)
        return lifted


def _same(one, other):
    """Two material regions (or None) are the same, to well under a square micron."""
    if one is None or other is None:
        return one is other
    return one.symmetric_difference(other).area < 1e-6
