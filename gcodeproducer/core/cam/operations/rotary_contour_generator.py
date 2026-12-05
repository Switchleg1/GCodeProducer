"""RotaryContourGenerator — 4-axis Contour: the stock turns under the cutter while it steps along the axis
(Raster around: a spiral, RotaryPasses), or the cutter runs along the axis while the stock is turned a stepover
between lines (Raster along: RotaryLines).

The cutter stays over the turning axis and follows the model's surface in Z.
One pass is a single unbroken line: a full turn at one end, a spiral advancing
one stepover per turn, and a full turn at the other end (RotaryPasses).
Where there is more material than one depth of cut over the model the pass is
repeated from the outside in, each a depth of cut nearer the axis and no
lower than the model, over the stretch of the axis where it still finds
material.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import (
    ROTARY_PASSES,
    ROTARY_REST_LEAST,
    ROTARY_STOCK_CELLS,
    ROTARY_THROUGH,
    SURFACE_MAX_POINTS,
)
from gcodeproducer.core.cam.engagement_bands import engagement_band, feed_factor
from gcodeproducer.core.cam.rotary_drop import RotaryDrop
from gcodeproducer.core.cam.rotary_stock import RotaryStock
from gcodeproducer.core.cam.rotary_surface import RotarySurface
from gcodeproducer.core.jobs.cut_condition import CutCondition
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.settings.preferences import pref

from .operations_constants import (
    ROTARY_AIR,
    ROTARY_CUT,
    ROTARY_FULL_WIDTH,
    SURFACE_CELLS_PER_DIAMETER,
    SURFACE_MIN_RESOLUTION,
    ROTARY_LEAD_IN,
    ROTARY_LEAD_OUT,
    ROTARY_PHASES,
)
from .rotary_leads import RotaryLeads
from .rotary_lines import RotaryLines
from .rotary_partial import RotaryPartial
from .rotary_passes import RotaryPasses
from .rotary_rates import RotaryRates


class RotaryContourGenerator:
    """4-axis Contour: spirals round the turning stock that follow the model's surface, from the outside in."""

    def generate(self, run, axis, planning):
        """Plan the passes of ``run`` about ``axis`` and add them to the job, one layer a pass."""
        op, job = run.op, planning.job
        if not 0 < op.stepover <= 100:
            raise ValueError(f"{op.name}: stepover must be between 0 and 100 percent")
        if op.stock < 0 or not math.isfinite(op.stock):
            raise ValueError(f"{op.name}: stock to leave must be zero or positive")
        if run.direction not in ("climb", "conventional") and op.strategy != "along":
            raise ValueError(
                f"{op.name}: a 4-axis Contour turns one way only; set its cutting direction to Climb or Conventional"
            )
        along, _, distance = axis.polar(job.mesh.vertices)
        low, high = max(float(along.min()), axis.low), min(float(along.max()), axis.high)
        if high - low < 1e-6:
            raise ValueError(f"{op.name}: the model does not lie along the stock's turning axis")
        if float(distance.max()) > axis.swing + 1e-3:
            planning.warn(
                f"{op.name}: the model reaches {float(distance.max()):.2f} mm from the turning axis, beyond the "
                f"stock's {axis.swing:.2f} mm; resize the stock or use Auto.",
                "STOCK",
            )
        model_low, model_high = low, high
        low, high = self.span(run, axis, (low, high), planning)
        model = self.surface(run, axis, low, high, planning)
        model = RotaryDrop(job.mesh, axis, model, self.keep_rods(model, axis, planning))
        ball = run.tool.get("type", "endmill") == "ballnose"
        pitch = run.diameter * op.stepover / 100
        sense = 1.0 if run.direction == "conventional" else -1.0
        tolerance = float(pref(job, "cam_surface_tolerance"))
        cutter = run.radius, ball, float(op.stock)
        # The stock as the operations before this one left it (the first: as placed).
        left = planning.rotary_stock
        stock = left.grid if left is not None else RotarySurface.of_stock(axis, model.grid)
        if op.strategy == "along":
            passes = RotaryLines(model, stock, (low, high), cutter, pitch, sense, tolerance, run.direction == "meander")
        else:
            passes = RotaryPasses(model, stock, (low, high), cutter, pitch, sense, tolerance)
        if left is not None:  # after an earlier operation: take a depth of cut off what it left, all over
            passes.follow = run.step
        leads = RotaryLeads(
            op.lead_length or run.diameter,
            (op.lead_angle, op.lead_out_angle),
            model.step,
            (op.lead_in_arc, op.lead_out_arc),
        )
        passes.leads, passes.lead_modes = leads, (op.lead_in, op.lead_out)
        if low < model_low - 1e-9:  # the passes go on past the model's ends to the rods: turn beside its faces
            passes.turn_beside(model_low, -1)
        if high > model_high + 1e-9:
            passes.turn_beside(model_high, 1)
        if op.reach_sides:
            self.reach_into(run, axis, passes, planning, (model_low, model_high))
        if op.edges_first and op.strategy != "along" and left is None:  # outer passes in lines, not turns in air

            def lines():
                made = RotaryLines(model, stock, (low, high), cutter, pitch, sense, tolerance, False, lazy=True)
                made.leads, made.lead_modes = leads, (op.lead_in, op.lead_out)
                return made

            cutting = run.cutting
            rates = RotaryRates(
                cutting.feed,
                cutting.plunge_feed or cutting.lead_feed,
                cutting.lead_feed * self.conditions(run, planning)[ROTARY_LEAD_IN].feed_factor,
                float(job.m("rapid_xy", 3000)),
                axis.most,
                float(job.m("max_feed", 0) or 0),
            )
            passes = RotaryPartial(passes, lines, rates)
        top, least = passes.top, passes.deepest
        if least <= ROTARY_THROUGH:
            planning.warn(
                f"{op.name}: the model comes within {max(least, 0):.2f} mm of the turning axis under the cutter, so "
                "the stock is cut through (or nearly) there; whatever is beyond is held from one end only.",
                "STOCK",
            )
        made, air, length, layers = self.levels(run, axis, passes, planning)
        if self.more_after((run.group, run.index), planning):
            self.leave_stock(axis, layers, (run.radius, ball), planning)
        if not made:
            raise ValueError(f"{op.name}: nothing of the stock stands outside the model along the turning axis")
        planning.log(
            f"  {op.name}: 4-axis Contour about {axis.letter}, {made} passes from radius {top:g} mm down to the model "
            f"(nearest the axis {max(least, 0):g} mm), "
            + (
                f"lines along {'XY'[axis.along]} {pitch:g} mm apart round the stock"
                if op.strategy == "along"
                else f"{pitch:g} mm along the axis per turn"
            )
            + f", {run.direction}, surface grid {model.resolution:.3f} mm; {air / max(length, 1e-9):.0%} of the "
            "cutting length through air, at the rapid feed"
            + (
                f"; the first {passes.in_lines} in lines along {'XY'[axis.along]} where material stands only part "
                "of the way round"
                if getattr(passes, "in_lines", 0)
                else ""
            )
        )

    def levels(self, run, axis, passes, planning):
        """Add a layer for each depth pass of ``passes``, from the top of what it finds down to the model: (passes
        made, length through air, cutting length, the layers).
        """
        op = run.op
        clearance = max(0.05, float(pref(planning.job, "lead_clearance")))
        conditions = self.conditions(run, planning)
        top, least = passes.top, passes.deepest
        count = ROTARY_PASSES if passes.follow else max(1, math.ceil((top - least) / run.step - 1e-9))
        if count > ROTARY_PASSES:
            raise ValueError(f"{op.name}: too many depth passes ({count}) from the stock down to the model")
        made, points, air, length, layers = 0, 0, 0.0, 0.0, []
        for i in range(count):
            found = passes.cut(top - (i + 1) * run.step if i < count - 1 else -math.inf)
            if found is None:
                if passes.follow:
                    break  # nothing left above the model
                continue
            lines, lift = found
            paths, lowest = [], math.inf
            for line, kinds, entry in lines:
                # Rapidly down to clear of whatever may be left there, then onto the first point at the plunge feed.
                line = np.vstack([[line[0, 0], line[0, 1], entry + clearance, line[0, 3]], line])
                kinds = np.r_[kinds[0], kinds]
                points += len(line)
                if points > SURFACE_MAX_POINTS:
                    raise ValueError(f"{op.name}: too many points; raise the surface tolerance or the stepover")
                path = Path(
                    "cut",
                    np.column_stack([axis.tip(line[:, 0], line[:, 2], line[:, 3]), np.degrees(line[:, 1])]),
                    width=run.diameter,
                )
                path.cut_conditions = [conditions[k] for k in kinds]
                path.phases = ["plunge"] + [ROTARY_PHASES.get(int(k), "cut") for k in kinds[1:]]
                paths.append(path)
                lowest = min(lowest, float(line[1:, 2].min()))
                # Over the part: along the axis, round it (at the height of the cutter) and in height.
                steps = np.diff(line[1:, :3], axis=0)
                steps[:, 1] *= line[2:, 2]
                moved = np.linalg.norm(steps, axis=1)
                air += float(moved[kinds[1:] == ROTARY_AIR].sum())
                length += float(moved.sum())
            layer = run.add_layer(planning, paths, axis.centre[1] + lowest, run.step, 0)
            layer.cam_rotary = axis
            # Cut one way, the lines of a pass are joined above all its material rather than at Safe Z.
            layer.cam_rotary_lift = None if lift is None else axis.centre[1] + lift + clearance
            layers.append(layer)
            made += 1
        return made, air, length, layers

    @staticmethod
    def more_after(place, planning):
        """Whether an enabled operation comes after the one at ``place`` (its group and index): it then starts
        from what this one leaves."""
        group, index = place
        groups = planning.setup.groups
        later = list(groups[group].operations[index + 1 :])
        later += [op for later_group in groups[group + 1 :] for op in later_group.operations]
        return any(op.enabled for op in later)

    @staticmethod
    def leave_stock(axis, layers, cutter, planning):
        """Cut this operation's passes into the turning stock the next operation starts from (RotaryStock: never
        less stock than there is, to half a cell)."""
        stock = planning.rotary_stock
        if stock is None:
            job = planning.job
            cells = min(int(pref(job, "stock_max_cells")), ROTARY_STOCK_CELLS)
            stock = planning.rotary_stock = RotaryStock(axis, float(pref(job, "stock_resolution")), cells)
        for layer in layers:
            for path in layer.paths:
                points = np.asarray(path.points, float)
                turning = np.abs(np.diff(points[:, 3])) > 1e-9
                rises = np.diff(points[:, 2]) > stock.grid.step
                running = np.diff(points[:, axis.along])
                back = np.r_[running[:-1] * running[1:] < 0, False]  # the next move goes back the way it came
                for k in range(1, len(points)):
                    # Its whole footprint where it stops, turns a corner from turning the stock to running along,
                    # rises (riding up onto a face, it leaves what was under it where it was), or turns back.
                    whole = k == len(points) - 1 or turning[k - 1] != turning[k] or rises[k] or back[k - 1]
                    stock.cut(points[k - 1, :3], points[k, :3], (points[k - 1, 3], points[k, 3]), cutter, whole)
        stock.grid.changed()

    @staticmethod
    def reach_into(run, axis, passes, planning, span):
        """Reach into crevices with Y (X for B): where the cutter over the axis cannot get down to the model, the
        spiral goes to the side there and back (RotaryPasses.reach_into)."""
        op = run.op
        side = "YX"[axis.along]
        if op.strategy == "along":
            planning.log(f"  {op.name}: Reach into crevices is made by Raster around only; not used for lines")
            return
        limit = min(float(op.reach_max), axis.half[0])  # never further to the side than the stock reaches
        least = max(ROTARY_REST_LEAST, passes.air)
        moved = passes.reach_into(limit, least, span)
        share = moved / max(1, len(passes.along))
        planning.log(
            f"  {op.name}: reach into crevices: the cutter goes to the side in {side} (up to {limit:g} mm) on "
            f"{share:.1%} of the spiral, where over the axis it stays more than {least:.2f} mm off the model"
        )

    @staticmethod
    def surface(run, axis, low, high, planning):
        """The model about the axis, on a grid as fine as the three-axis surface grid would be."""
        job = planning.job
        explicit = float(pref(job, "cam_surface_resolution"))
        wanted = (
            max(0.01, explicit)
            if explicit > 0
            else max(
                SURFACE_MIN_RESOLUTION,
                min(float(pref(job, "stock_resolution")), run.diameter / SURFACE_CELLS_PER_DIAMETER),
            )
        )
        pad = run.radius + 3 * wanted
        surface = RotarySurface.of_mesh(
            job.mesh, axis, low - pad, high + pad, wanted, int(pref(job, "stock_max_cells"))
        )
        if surface.resolution > wanted + 1e-9:
            planning.warn(
                f"{run.op.name}: surface grid coarsened to {surface.resolution:.3f} mm (cell limit); "
                "more material is left on steep faces.",
                "SURFACE",
            )
        return surface

    @staticmethod
    def span(run, axis, model, planning):
        """Where along the axis the passes go: the model's length, and on to the end of the stock at an end a
        holding tab's rod runs to (the stock beyond the model is then cut down to the rod, the cutter's edge
        going to the stock's end plus the operation's Material boundary). Without a rod an end of the stock
        beyond the model is left whole: it is what holds the part.
        """
        low, high = model
        beyond = run.radius - float(run.op.material_limit)  # the cutter's middle, from the stock's end
        for lo, hi in planning.tabs:
            if lo[axis.along] <= axis.low + 1e-6:
                low = min(low, axis.low + beyond)
            if hi[axis.along] >= axis.high - 1e-6:
                high = max(high, axis.high - beyond)
        if (low, high) != model:
            planning.log(
                f"  {run.op.name}: holding tabs run to the stock's ends: the passes go from "
                f"{'XY'[axis.along]}{low:.3f} to {'XY'[axis.along]}{high:.3f}, beyond the model "
                f"({model[0]:.3f} to {model[1]:.3f})"
            )
        return low, high

    @staticmethod
    def keep_rods(model, axis, planning):
        """Holding tabs: each a rod on the turning axis, kept as if it were model (the stock is never cut closer
        to the axis than the rod's radius along it). Raised into ``model`` (the distance model) and given back as
        (from, to along the axis, radius) each."""
        places, rods = model.positions(), []
        for lo, hi in planning.tabs:
            radius = float(hi[2] - lo[2]) / 2
            rows = (places >= lo[axis.along] - model.step / 2) & (places <= hi[axis.along] + model.step / 2)
            model.radius[rows] = np.maximum(model.radius[rows], np.float32(radius))
            rods.append((float(lo[axis.along]), float(hi[axis.along]), radius))
        model.changed()
        return rods

    @staticmethod
    def conditions(run, planning):
        """How each kind of move cuts: the first turn of a pass is a full-width cut, the rest takes a stepover a
        turn, and some go through air.
        """
        machine = planning.job.machine.resolved()
        out = {ROTARY_AIR: CutCondition(0.0, "air", "air", 1.0)}
        for kind, engagement in ((ROTARY_FULL_WIDTH, 1.0), (ROTARY_CUT, run.op.stepover / 100)):
            band = engagement_band(engagement, machine)
            hand = "neutral" if band == "slot" else run.direction
            out[kind] = CutCondition(engagement, band, hand, feed_factor(band, run.op, run.tool, machine))
        # (Coming in, taken to be at full width; going out over what was just cut, as the passes.)
        out[ROTARY_LEAD_IN], out[ROTARY_LEAD_OUT] = out[ROTARY_FULL_WIDTH], out[ROTARY_CUT]
        return out
