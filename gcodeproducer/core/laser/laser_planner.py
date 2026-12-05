"""LaserPlanner — the passes of one operation of laser work.

The geometry is CAM's: the same picked edges, faces, material and reference
shapes, resolved by the same Selection, and the same generators (a Profile's
side and offset, a Pocket's area with its Overcut and Material boundary, its
lines or wall contours). The beam stands in for the cutter: paths are offset
by half its width. What is not CAM's: there is no material to engage, no
entry, lead, link or holder to check; every pass is its paths burnt at the
operation's power and feed.

**A Pocket stops at the model**, as a CAM Pocket limited by the model does:
its area is the selection (with its Overcut and Material boundary), crossed
in lines or wall contours, and every move is burnt with the power the model's
depth under it gives (LaserDepth): full where the model is a whole depth of
cut below the pass, none where the pass above already reached it, the share
between. A pass that would burn nothing is left out.

**Passes.** A Profile or a Pocket is burnt ``Passes`` times, each pass a
Depth of cut deeper. With a Z axis the head goes down to where each pass
starts, so the beam stays focused; without one the beam is wider at each
pass's depth by its focal angle, and the paths of that pass are offset by
that width. A Contour's passes are LaserContour's.
"""

from __future__ import annotations

import copy
import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import ROTARY_STRATEGIES
from gcodeproducer.core.cam.cutting_data import CuttingData
from gcodeproducer.core.cam.operations.clearing_region import pocket_area
from gcodeproducer.core.cam.operations.pocket_generator import PocketGenerator, pocket_paths
from gcodeproducer.core.cam.operations.profile_generator import ProfileGenerator
from gcodeproducer.core.cam.planner.operation_run import OperationRun
from gcodeproducer.core.cam.planner.selection import Selection

from .laser_beam import LaserBeam
from .laser_constants import LASER_KINDS, LASER_STRATEGIES, LINES
from .laser_contour import LaserContour
from .laser_depth import LaserDepth
from .laser_pass import LaserPass
from .laser_rotary import LaserRotary


class LaserPlanner:
    """Plans the operations of a laser setup into the job's layers: see the module."""

    def __init__(self, planning):
        self.planning = planning
        self.beam = LaserBeam(planning.job.machine)

    def settings(self, op):
        """(depth of cut, passes) of ``op``, checked."""
        step, passes = float(op.stepdown), int(op.laser_passes)
        if op.kind not in LASER_KINDS:
            raise ValueError(f"{op.name}: laser work has Profile, Pocket and Contour; switch it off or delete it")
        if not step > 0 or not math.isfinite(step):
            raise ValueError(f"{op.name}: the depth of cut per pass must be above zero")
        if not 0 < float(op.laser_power) <= 100:
            raise ValueError(f"{op.name}: the power must be above 0 and at most 100 %")
        if not float(op.laser_feed) > 0:
            raise ValueError(f"{op.name}: the feed rate must be above zero")
        if passes < (0 if op.kind == "contour" else 1):
            raise ValueError(f"{op.name}: the number of passes must be at least 1")
        return step, passes

    def feed(self, op):
        """The operation's feed, no faster than the machine's Max feed (said once in the log)."""
        feed, most = float(op.laser_feed), float(self.planning.job.m("max_feed", 0) or 0)
        if most > 0 and feed > most:
            self.planning.log(f"  {op.name}: feed {feed:g} limited to the machine's Max feed {most:g} mm/min")
            return most
        return feed

    def operation(self, gi, oi, op):
        """Plan ``op`` (operation ``oi`` of group ``gi``) and add its passes to the job's layers."""
        planning = self.planning
        setup = planning.setup
        step, passes = self.settings(op)
        if setup.rotary:
            return self.turning(gi, oi, self.view(op), (step, passes, self.feed(op)))
        if not setup.stock.allocated:
            raise ValueError("Laser work needs allocated material: its top is where the beam is focused")
        if not op.geometry:
            raise ValueError(f"{op.name}: select what to burn first (edges, a face, or reference geometry)")
        top = float(setup.stock.top)
        feed = self.feed(op)
        view = self.view(op)
        generator = ProfileGenerator() if op.kind == "profile" else PocketGenerator()
        selection = Selection.resolve(view, planning.topo, setup, op.kind == "pocket")
        if op.kind == "contour":
            return self.contour(gi, oi, view, selection, (top, step, passes, feed))
        made = 0
        paths = None
        model = self.model(view) if op.kind == "pocket" else None
        for k in range(1, passes + 1):
            depth = k * step
            tool = self.beam.tool(depth - step)  # as wide as where the pass starts
            cutting = CuttingData(0.0, feed, feed, step, setup.stock.category)
            run = OperationRun(view, tool, gi, oi, cutting, top - depth + step, top - depth, step, 1, "climb")
            if paths is None or not self.beam.has_z:
                generator.validate(run, selection)
                paths = self.paths(run, selection)
            burnt = [copy.copy(p) for p in paths]
            if model is not None:  # a Pocket stops at the model: the power of every move from its depth there
                burnt = [piece for p in paths for piece in model.burnt(self.line(p), top - depth + step, top - depth)]
            if not burnt:
                continue
            layer = run.add_layer(planning, burnt, top - depth, step, 0)
            layer.laser = self.laser_pass(op, feed, k, depth, top - depth + step)
            made += 1
        if not made:
            raise ValueError(f"{op.name}: the model is nowhere below the top of the material in the selected area")
        planning.log(
            f"  {op.name}: laser {op.kind}, {made} passes of {step:g} mm at {op.laser_power:g} % and {feed:g} mm/min, "
            f"beam {self.beam.diameter(0):.3f} mm"
            + ("" if self.beam.has_z else f" (to {self.beam.diameter(made * step - step):.3f} mm at the last pass)")
        )

    def view(self, op):
        """``op`` as the CAM generators read it: the line distance as a stepover, never limited by the model,
        lines back and forth."""
        view = copy.copy(op)
        view.limit_by_model = view.follow_surface = False
        view.stay_down = True
        allowed = [value for _, value in LASER_STRATEGIES.get(op.kind, ())]
        if self.planning.setup.rotary:
            if op.kind != "contour":
                raise ValueError(f"{op.name}: Laser 4D has Contour only so far; switch the {op.kind} off or delete it")
            if op.strategy not in ROTARY_STRATEGIES:
                raise ValueError(f"{op.name}: choose lines along or around the turning axis as its cutting strategy")
        elif op.kind in LASER_STRATEGIES and op.strategy not in allowed:
            raise ValueError(
                f"{op.name}: laser work cuts a {op.kind} in lines along X or Y"
                + (" or in wall contours" if op.kind == "pocket" else " or in a spiral from the centre")
                + "; choose one of those as its cutting strategy"
            )
        return view

    def model(self, op):
        """The model's depth under the beam over the material (LaserDepth), for a Pocket's power."""
        if not float(op.laser_line_distance) > 0:
            raise ValueError(f"{op.name}: the distance between lines must be above zero")
        lo, hi = self.planning.setup.stock.bounds
        reach = abs(float(op.material_limit)) + float(op.overcut)
        bounds = (lo[0] - reach, lo[1] - reach, hi[0] + reach, hi[1] + reach)
        pitch = min(float(op.laser_line_distance), self.beam.spot)
        return LaserDepth(self.planning.job, bounds, pitch, self.beam, op.laser_model_only)

    @staticmethod
    def line(path):
        """A path's points as a polyline (a closed one back to its start)."""
        points = np.asarray(path.points, float)[:, :2]
        return np.vstack([points, points[:1]]) if path.closed and len(points) > 1 else points

    def paths(self, run, selection):
        """The paths of one pass of a Profile or a Pocket, offset by half the beam's width in ``run``."""
        op = run.op
        if op.kind == "profile":
            return ProfileGenerator().paths(run, selection, self.planning)[0]
        if not float(op.laser_line_distance) > 0:
            raise ValueError(f"{op.name}: the distance between lines must be above zero")
        lined = copy.copy(op)
        lined.stepover = 100.0 * float(op.laser_line_distance) / run.diameter
        if op.strategy == "contour" and lined.stepover > 100.0 + 1e-9:
            raise ValueError(
                f"{op.name}: wall contours can be at most the beam's width apart ({run.diameter:.3f} mm); "
                "reduce the distance between lines, or cut the Pocket in lines"
            )
        # The selected area with its Overcut, inside the Material boundary: the model limits the depth, not it.
        region, limit, _ = pocket_area(run, selection, self.planning, by_model=True)
        if limit is not None:
            region = region.intersection(limit).buffer(0)
        direction = "climb" if op.strategy == "contour" else "meander"
        return pocket_paths(lined, selection.loops, region, run.diameter, direction, self.planning.ctx.log)

    def laser_pass(self, op, feed, number, depth, focus):
        """The LaserPass of pass ``number`` ending ``depth`` below the top: the head at ``focus`` with a Z axis."""
        air = bool(op.laser_air) and self.beam.air
        return LaserPass(float(op.laser_power), feed, air, focus if self.beam.has_z else None, number, depth)

    def turning(self, gi, oi, op, settings):
        """Laser 4D: a Contour round the turning material (LaserRotary), down to the model's depth below the
        stock's surface (at most ``passes`` when above 0). It needs no picked geometry: the whole model."""
        step, passes, feed = settings
        planning = self.planning
        rotary = LaserRotary(op, planning, self.beam)
        axis = rotary.axis
        needed = max(1, math.ceil(rotary.depth() / step - 1e-9))
        count = min(needed, passes) if passes > 0 else needed
        cutting = CuttingData(0.0, feed, feed, step, planning.setup.stock.category)
        made = 0
        for k in range(1, count + 1):
            paths = rotary.paths(k, step)
            if not paths:
                continue
            top = axis.top - (k - 1) * step
            run = OperationRun(op, self.beam.tool(0.0), gi, oi, cutting, top, top - step, step, 1, "meander")
            layer = run.add_layer(planning, paths, top - step, step, 0)
            layer.laser = self.laser_pass(op, feed, k, k * step, top)
            layer.laser_axis = axis
            made += 1
        if not made:
            raise ValueError(f"{op.name}: the model is nowhere below the surface of the material")
        planning.log(
            f"  {op.name}: laser Contour about {axis.letter}, {made} passes of {step:g} mm"
            + (f" (the model needs {needed})" if needed != count else "")
            + f", lines {rotary.pitch:g} mm apart {'around' if rotary.around else 'along'} the axis, power up to "
            f"{op.laser_power:g} % by the model's depth, {feed:g} mm/min over the surface"
        )

    def contour(self, gi, oi, op, selection, settings):
        """A laser Contour: LaserContour's passes, down to the model's depth (at most ``passes`` when above 0)."""
        top, step, passes, feed = settings
        planning = self.planning
        if not selection.closed:
            raise ValueError(f"{op.name}: select closed edges or a face: the area the lines cross")
        contour = LaserContour(op, selection, planning, self.beam)
        needed = max(1, math.ceil(contour.depth(top) / step - 1e-9))
        count = min(needed, passes) if passes > 0 else needed
        tool = self.beam.tool(0.0)
        cutting = CuttingData(0.0, feed, feed, step, planning.setup.stock.category)
        made = 0
        for k in range(1, count + 1):
            before, level = top - (k - 1) * step, top - k * step
            paths = contour.paths(before, level)
            if not paths:
                continue
            run = OperationRun(op, tool, gi, oi, cutting, before, level, step, 1, "meander")
            layer = run.add_layer(planning, paths, level, step, 0)
            layer.laser = self.laser_pass(op, feed, k, k * step, before)
            made += 1
        if not made:
            raise ValueError(f"{op.name}: the model is nowhere below the top of the material in the selected area")
        planning.log(
            f"  {op.name}: laser Contour, {made} passes of {step:g} mm"
            + (f" (the model needs {needed})" if needed != count else "")
            + f", {LINES[op.strategy]} {contour.pitch:g} mm apart, power up to "
            f"{op.laser_power:g} % by the model's depth, {feed:g} mm/min"
        )
