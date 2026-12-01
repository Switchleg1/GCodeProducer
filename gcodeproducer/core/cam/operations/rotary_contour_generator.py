"""RotaryContourGenerator — 4-axis Contour: the stock turns under the cutter while it steps along the axis.

The cutter stays over the turning axis and follows the model's surface in Z.
One pass is a single unbroken line: a full turn at one end of the model, a
spiral advancing one stepover per turn, and a full turn at the other end.
Where there is more material than one depth of cut over the model the pass is
repeated from the outside in, each a depth of cut nearer the axis and no
lower than the model, over the stretch of the axis where it still finds
material.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import ROTARY_CUT_LEAST, ROTARY_PASSES, ROTARY_THROUGH, SURFACE_MAX_POINTS
from gcodeproducer.core.cam.engagement_bands import engagement_band, feed_factor
from gcodeproducer.core.cam.rotary_surface import RotarySurface
from gcodeproducer.core.cam.surface_simplifier import simplify3d
from gcodeproducer.core.jobs.cut_condition import CutCondition
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.settings.preferences import pref

from .operations_constants import SURFACE_CELLS_PER_DIAMETER, SURFACE_MIN_RESOLUTION


class RotaryContourGenerator:
    """4-axis Contour: spirals round the turning stock that follow the model's surface, from the outside in."""

    def generate(self, run, axis, planning):
        """Plan the passes of ``run`` about ``axis`` and add them to the job, one layer a pass."""
        op, job = run.op, planning.job
        if not 0 < op.stepover <= 100:
            raise ValueError(f"{op.name}: stepover must be between 0 and 100 percent")
        if op.stock < 0 or not math.isfinite(op.stock):
            raise ValueError(f"{op.name}: stock to leave must be zero or positive")
        if run.direction not in ("climb", "conventional"):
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
        surface = self.surface(run, axis, low, high, planning)
        ball = run.tool.get("type", "endmill") == "ballnose"
        model = surface.drop(run.radius, ball) + np.float32(op.stock)
        before = RotarySurface.of_stock(axis, surface).drop(run.radius, ball)  # the cutter resting on what is there
        rows = surface.positions()
        work = np.flatnonzero((rows >= low - 1e-9) & (rows <= high + 1e-9))
        if len(work) < 2:
            raise ValueError(f"{op.name}: the model is shorter along the axis than the surface grid can resolve")
        pitch = run.diameter * op.stepover / 100
        sense = 1.0 if run.direction == "conventional" else -1.0
        clearance = max(0.05, float(pref(job, "lead_clearance")))
        tolerance = float(pref(job, "cam_surface_tolerance"))
        conditions = self.conditions(run, planning)
        top, least = float(before[work].max()), float(model[work].min())
        count = max(1, math.ceil((top - least) / run.step - 1e-9))
        if count > ROTARY_PASSES:
            raise ValueError(f"{op.name}: too many depth passes ({count}) from the stock down to the model")
        if least <= ROTARY_THROUGH:
            planning.warn(
                f"{op.name}: the model comes within {max(least, 0):.2f} mm of the turning axis under the cutter, so "
                "the stock is cut through (or nearly) there; whatever is beyond is held from one end only.",
                "STOCK",
            )
        angle, made, points = 0.0, 0, 0
        for i in range(count):
            level = top - (i + 1) * run.step if i < count - 1 else -math.inf
            target = np.maximum(model, np.float32(level))
            cuts = np.flatnonzero((target[work] < before[work] - ROTARY_CUT_LEAST).any(axis=1))
            if not len(cuts):
                continue
            first, last = work[cuts[0]], work[cuts[-1]]
            # (The model's own ends are not on a row of the grid: a pass that reaches the end row goes to the end.)
            a = low if first == work[0] else float(rows[first])
            b = high if last == work[-1] else float(rows[last])
            line, kinds = self.spiral(surface, target, (a, b), pitch, angle, sense, tolerance, axis.swing)
            entry = max(float(surface.at(before, a, angle)) + clearance, float(line[0, 2]) + clearance)
            line = np.vstack([[line[0, 0], line[0, 1], entry], line])
            points += len(line)
            if points > SURFACE_MAX_POINTS:
                raise ValueError(f"{op.name}: too many points; raise the surface tolerance or the stepover")
            path = Path(
                "cut", np.column_stack([axis.tip(line[:, 0], line[:, 2]), np.degrees(line[:, 1])]), width=run.diameter
            )
            path.cut_conditions = [conditions[k] for k in kinds]
            layer = run.add_layer(planning, [path], axis.centre[1] + float(line[1:, 2].min()), run.step, 0)
            layer.cam_rotary = axis
            before[first : last + 1] = np.minimum(before[first : last + 1], target[first : last + 1])
            angle = float(line[-1, 1])
            made += 1
        if not made:
            raise ValueError(f"{op.name}: nothing of the stock stands outside the model along the turning axis")
        planning.log(
            f"  {op.name}: 4-axis Contour about {axis.letter}, {made} passes from radius {top:g} mm down to the model "
            f"(nearest the axis {max(least, 0):g} mm), {pitch:g} mm along the axis per turn, {run.direction}, "
            f"surface grid {surface.resolution:.3f} mm"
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
    def conditions(run, planning):
        """How the pass cuts: the first turn at an end is a full-width cut, the rest takes a stepover each turn."""
        machine = planning.job.machine.resolved()
        out = []
        for engagement in (1.0, run.op.stepover / 100):
            band = engagement_band(engagement, machine)
            hand = "neutral" if band == "slot" else run.direction
            out.append(CutCondition(engagement, band, hand, feed_factor(band, run.op, run.tool, machine)))
        return out

    @staticmethod
    def spiral(surface, target, span, pitch, start, sense, tolerance, swing):
        """One pass over ``span`` of the axis: (N, 3) of (along the axis, angle in radians, height above the axis),
        and for each move 0 (the full-width first turn) or 1.

        The angle runs on from ``start`` without wrapping, ``sense`` +1 or -1.
        Points are thinned to ``tolerance``, measuring the angle as the arc it
        is at the stock's ``swing`` radius, so no point is further out than
        that from the line kept.
        """
        a, b = span
        per_turn = surface.columns
        step = 2 * math.pi / per_turn
        between = math.ceil((b - a) / pitch * per_turn) if b - a > 1e-9 else 0
        pieces = [(np.full(per_turn + 1, a), 0)]
        if between:
            pieces.append((a + (b - a) * np.arange(between + 1) / between, 1))
            pieces.append((np.full(per_turn + 1, b), 1))
        lines, kinds, turned = [], [], 0
        for along, kind in pieces:
            angle = start + sense * step * (turned + np.arange(len(along)))
            turned += len(along) - 1
            height = surface.at(target, along, angle)
            kept = simplify3d(np.column_stack([along, angle * swing, height]), tolerance)
            kept[:, 1] /= swing
            lines.append(kept if not lines else kept[1:])
            kinds.extend([kind] * (len(lines[-1]) - (not kinds)))
        line = np.vstack(lines)
        return line, [kinds[0], *kinds]  # one more for the descent onto the first point
