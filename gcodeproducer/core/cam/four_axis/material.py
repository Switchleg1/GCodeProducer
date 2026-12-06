"""RotaryMaterial — a 4-axis program replayed against the turning stock, in order.

Every move is checked against the stock as it stands just before it, then
cut from it (:class:`RotaryStock`):

* a rapid move that would go into the stock is reported;
* on a feed move, the parts of the tool above its flutes (the shank, the
  chuck, the spindle body: :func:`holder_parts`) are checked as the cutter
  is, as flat cylinders pointing at the axis; a move where one meets the stock
  is reported and shown as Collision.

The stock is also drawn as it stands after each operation, for Preview's
*Calculated operation output*.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.settings.preferences import pref

from gcodeproducer.core.cam.cam_constants import HOLDER_TOLERANCE
from gcodeproducer.core.cam.four_axis.four_axis_constants import (
    ROTARY_CHECK_DEGREES,
    ROTARY_CHECK_SAMPLES,
    ROTARY_STOCK_CELLS,
)
from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_CHECK_NARROWER, ROTARY_VIEW_CELLS
from gcodeproducer.core.cam.material_output import MaterialOutput
from gcodeproducer.core.cam.four_axis.stock import RotaryStock
from gcodeproducer.core.cam.tool_reach import holder_parts, holder_warnings


class RotaryMaterial:
    """Replays a 4-axis program against the turning stock: the checks of each move, and the stock after each
    operation.
    """

    def __init__(self, job, program, sim, axis):
        self.job, self.program, self.sim, self.axis = job, program, sim, axis
        cells = min(int(pref(job, "stock_max_cells")), ROTARY_STOCK_CELLS)
        self.stock = RotaryStock(axis, float(pref(job, "stock_resolution")), cells)
        by_id = {t.id: t.resolved() for t in job.tools}
        self.tools = {int(tool.get("tool_number", 1)): tool for tool in by_id.values()}
        self.layer_tools = {layer.index: by_id.get(layer.plan.tool_id if layer.plan else None) for layer in job.layers}
        self.fallback = next(iter(by_id.values()), None)
        self.turned = axis.turns(program, sim)
        # The stock is cut at the middle of each cell and read from its near side: a cutter just touching a wall
        # it has cut would be read half a cell into it. The checks take every cutter and part a cell and a half
        # narrower, a cell clear of that.
        self.shrink = ROTARY_CHECK_NARROWER * self.stock.resolution
        self.tolerance = HOLDER_TOLERANCE
        self.warnings, self.holder, self.parts = [], {}, {}
        self.rapids = []  # lines of rapid moves into the stock

    def run(self, log=None):
        """Replay the program: (warnings, the stock before and after each operation)."""
        sim, program = self.sim, self.program
        outputs = [self.output("Initial material", -1)]
        last_op, last_layer = None, -1
        before, after = self.turned
        for i, line in enumerate(program.lines):
            if not sim.motion[i] or (not sim.moved[i] and abs(after[i] - before[i]) < 1e-9):
                continue
            if line.op != last_op and last_op is not None:
                outputs.append(self.output(last_op, last_layer))
            last_op, last_layer = line.op, line.layer
            tool = self.tool(i, line)
            if tool is None:
                continue
            radius = float(tool.get("diameter", 0)) / 2
            ball = tool.get("type", "endmill") == "ballnose"
            a = np.array([sim.px[i], sim.py[i], sim.pz[i]])
            b = np.array([sim.x[i], sim.y[i], sim.z[i]])
            turn = (float(before[i]), float(after[i]))
            offset = self.offset(a, b)
            if sim.motion_cmd[i] == "G0":
                self.check_rapid(i, a, b, turn, (radius, ball), offset)
            else:
                self.check_holder(i, tool, a, b, turn, offset)
            self.stock.cut(a, b, turn, (radius, ball), whole=not self.carries_on(i))
        if last_op is not None:
            outputs.append(self.output(last_op, last_layer))
        self.report(log)
        return self.warnings, outputs

    def offset(self, a, b):
        """How far the cutter is to the side of the turning axis at the start and the end of a move (in the sense
        its angle grows; 0 over it)."""
        side, middle = self.axis.side, self.axis.centre[0]
        ends = [float(p[side] - middle) for p in (a, b)]
        return tuple(0.0 if abs(v) <= 1e-3 else self.axis.sign * v for v in ends)

    def drop(self, along, angle, radius, ball, offsets):
        """The stock's drop at check points, each with its own offset (taken a value at a time)."""
        out = np.empty(len(along))
        values = np.round(offsets, 4)
        for value in np.unique(values):
            these = values == value
            out[these] = self.stock.drop(along[these], angle[these], radius, ball, float(value))
        return out

    def carries_on(self, i):
        """Whether the move after line ``i`` carries on as this one does (a feed move turning the stock after
        one that turns it, or running along the axis after one that does): it then cuts where this one stops as
        it passes. Into a corner (turning after running along, or the other way) it does not cut all round, nor
        rising (riding up onto a face) by more than a cell of the stock, nor going back the way it came.
        """
        sim, (before, after), side = self.sim, self.turned, self.axis.along
        position = (sim.px, sim.py)[side], (sim.x, sim.y)[side]

        def kind(k):
            return abs(after[k] - before[k]) > 1e-9, abs(position[1][k] - position[0][k]) > 1e-9

        for k in range(i + 1, min(i + 4, len(self.program.lines))):
            if sim.motion[k]:
                rises = sim.z[k] - sim.z[i] > self.stock.resolution
                back = (position[1][k] - position[0][k]) * (position[1][i] - position[0][i]) < 0
                return sim.motion_cmd[k] != "G0" and kind(k) == kind(i) and not rises and not back
        return False

    def tool(self, i, line):
        number = int(self.sim.tool[i]) if self.sim.tool is not None else -1
        return self.tools.get(number) or self.layer_tools.get(line.layer) or self.fallback

    def output(self, label, layer):
        return MaterialOutput(label, layer, self.stock.surface(ROTARY_VIEW_CELLS), self.stock.resolution)

    # -------------------------------------------------------------------- checks
    def samples(self, a, b, turn, step_mm, offsets=(0.0, 0.0)):
        """Points along a move for the checks: (along, angle in radians, tip height above the axis, offset)."""
        axis = self.axis
        span = abs(turn[1] - turn[0])
        count = max(
            1,
            math.ceil(span / ROTARY_CHECK_DEGREES),
            math.ceil(abs(b[axis.along] - a[axis.along]) / step_mm),
            math.ceil(abs(b[2] - a[2]) / step_mm),
            math.ceil(abs(offsets[1] - offsets[0]) / step_mm),
        )
        share = np.linspace(0.0, 1.0, min(count, ROTARY_CHECK_SAMPLES) + 1)
        along = a[axis.along] + share * (b[axis.along] - a[axis.along])
        angle = np.radians(turn[0] + share * (turn[1] - turn[0]))
        height = a[2] + share * (b[2] - a[2]) - axis.centre[1]
        return along, angle, height, offsets[0] + share * (offsets[1] - offsets[0])

    def check_rapid(self, i, a, b, turn, cutter, offset=(0.0, 0.0)):
        """Report a rapid move that goes into the stock as it stands; ``cutter`` is (radius, ball nose or not)."""
        axis, (radius, ball) = self.axis, cutter
        low = min(a[2], b[2]) - axis.centre[1]
        lo, hi = sorted((a[axis.along], b[axis.along]))
        radius -= self.shrink
        if radius <= 0 or low >= self.stock.reaches(lo - radius, hi + radius) + self.tolerance:
            return
        steady = abs(turn[1] - turn[0]) < 1e-9 and abs(b[axis.along] - a[axis.along]) < 1e-9
        if steady and offset[0] == offset[1] and b[2] > a[2]:
            return  # straight up: away from whatever it is in
        along, angle, height, side = self.samples(a, b, turn, self.stock.resolution, offset)
        near = height < self.stock.reaches_at(along, radius) + self.tolerance  # only where stock stands as high
        if not near.any():
            return
        depth = float((self.drop(along[near], angle[near], radius, ball, side[near]) - height[near]).max())
        if depth > self.tolerance:
            self.rapids.append(i)
            if len(self.rapids) <= 20:
                self.warnings.append(
                    f"Line {i + 1}: rapid motion meets the turning stock, up to {depth:.2f} mm into it "
                    f"(tool radius {radius:g} mm)."
                )

    def check_holder(self, i, tool, a, b, turn, offset=(0.0, 0.0)):
        """Record where the shank, the chuck or the spindle body meets the stock as it stands before the move."""
        key = id(tool)
        if key not in self.parts:
            self.parts[key] = holder_parts(tool, self.job.machine)
        axis = self.axis
        low = min(a[2], b[2]) - axis.centre[1]
        lo, hi = sorted((a[axis.along], b[axis.along]))
        samples = None
        for what, height, width, note in self.parts[key]:
            narrower = width - self.shrink
            if narrower <= 0 or low + height >= self.stock.reaches(lo - narrower, hi + narrower) + self.tolerance:
                continue  # nothing near it stands as high as this part
            if samples is None:
                samples = self.samples(a, b, turn, 1.0, offset)
            along, angle, tip, side = samples
            near = tip + height < self.stock.reaches_at(along, narrower) + self.tolerance
            if not near.any():
                continue
            depth = float(
                (self.drop(along[near], angle[near], narrower, False, side[near]) - (tip[near] + height)).max()
            )
            if depth > self.tolerance:
                record = self.holder.setdefault(what, [[], 0.0, (i, *b), note, height, width])
                record[0].append(i)
                record[1] = max(record[1], depth)
                break  # one part is enough to flag the move; the lowest is the first to meet the stock

    def report(self, log):
        """Warnings and the lines to show as Collision."""
        self.warnings.extend(holder_warnings(self.holder))
        if len(self.rapids) > 20:
            self.warnings.append(f"{len(self.rapids):,} rapid moves meet the turning stock in all (20 listed).")
        self.job.holder_lines = sorted({i for record in self.holder.values() for i in record[0]})
        if log is not None:
            log(
                f"  4-axis material: stock grid {self.stock.resolution:.3f} mm, {len(self.job.holder_lines):,} moves "
                f"where the tool above its flutes meets the stock, {len(self.rapids):,} rapid moves into it"
            )
