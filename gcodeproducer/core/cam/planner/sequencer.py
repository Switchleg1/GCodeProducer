"""Sequencer — the planner's job loop over tool groups and operations.

For every enabled operation, in execution order, the sequencer resolves its
tool, cutting data, depths and selection, then calls the operation-kind
generator with a :class:`PlanningContext`. Material history flows through the
one :class:`MaterialModel` across operations and tool changes.
"""

from __future__ import annotations
import math
from gcodeproducer.core.cam.topology import cached_topology
from gcodeproducer.core.cam.tabs import resolve_tabs
from gcodeproducer.core.settings.preferences import pref
from .material_model import MaterialModel
from .planning_context import PlanningContext
from gcodeproducer.core.cam.cam_constants import KINDS, AREA_KINDS
from gcodeproducer.core.cam.depth import Depth
from gcodeproducer.core.cam.cutting import resolve_cutting
from gcodeproducer.core.cam.paths import direction_for
from gcodeproducer.core.cam.operations import generator_for
from .operation_run import OperationRun
from .selection import Selection
from ..work_datum import safe_height
from ..rotary_axis import RotaryAxis
from gcodeproducer.core.cam.operations.rotary_contour_generator import RotaryContourGenerator
from .rotary_pocket import RotaryPocket
from gcodeproducer.core.laser.laser_planner import LaserPlanner


class Sequencer:
    """The planner's loop over tool changes and operations: resolves each, calls its generator, collects the passes."""

    def run(self, job, ctx):

        setup = job.cam_setup
        tabs = resolve_tabs(job.mesh, setup)
        if tabs:
            ctx.log(f"  {len(tabs)} holding tabs protected across all operations")
        planning = PlanningContext(
            job,
            ctx,
            cached_topology(job.mesh, setup.reference_shapes),
            MaterialModel(job),
            tabs,
            bool(pref(job, "skip_air_cuts")),
        )
        job.warnings = []
        if setup.laser:  # laser work: the beam is the tool of every operation (core.laser)
            return self.laser(job, planning)
        tools = {t.id: t for t in job.tools}
        if job.m("auto_tool_change", True):  # manual changes are per file, not by T number
            self.check_tool_numbers(setup, tools, planning, int(job.m("max_tool_number", 0) or 0))
        for gi, group in enumerate(setup.groups):
            if group.tool_id not in tools:
                raise ValueError(f"CAM tool '{group.tool_id}' is missing or not allowed by the machine")
            tool = tools[group.tool_id]
            if float(tool.get("diameter", 0)) <= 0:
                raise ValueError("Tool diameter must be positive")
            for oi, op in enumerate(group.operations):
                if op.enabled:
                    self.operation(job, planning, tool, gi, oi, op)
                    if planning.debug_partial:
                        ctx.log("DEBUG ONLY: remaining CAM depths and operations omitted after incomplete clearing.")
                        break
            if planning.debug_partial:
                break
            ctx.progress((gi + 1) / max(1, len(setup.groups)))
        if not planning.layers:
            raise ValueError("CAM setup has no enabled operations that remove material")
        job.layers = planning.layers
        return f"{len(setup.groups)} tool groups, {len(planning.layers)} depth passes"

    @staticmethod
    def laser(job, planning):
        """Plan a laser setup: every enabled operation, in order, by the LaserPlanner."""
        setup, ctx = planning.setup, planning.ctx
        if setup.rotary:
            raise ValueError("Laser 4D: no operation is planned for turning material yet")
        planner = LaserPlanner(planning)
        job.tools = [planner.beam.tool()]
        for gi, group in enumerate(setup.groups):
            for oi, op in enumerate(group.operations):
                if op.enabled:
                    planner.operation(gi, oi, op)
            ctx.progress((gi + 1) / max(1, len(setup.groups)))
        if not planning.layers:
            raise ValueError("The laser setup has no enabled operations")
        job.layers = planning.layers
        return f"laser, {len(planning.layers)} passes"

    @staticmethod
    def check_tool_numbers(setup, tools, planning, highest=0):
        numbers = {}
        for group in setup.groups:
            tool = tools.get(group.tool_id)
            if tool is not None:
                number = int(tool.get("tool_number", 1))
                if highest and not 1 <= number <= highest:
                    planning.warn(
                        f"Tool number T{number} ({tool.name}) is outside the tool changer's range "
                        f"T1-T{highest}; the machine cannot load it.",
                        "TOOL",
                    )
                if number in numbers and numbers[number] != tool.id:
                    planning.warn(
                        f"Tool number T{number} is shared by different tool profiles; verify the physical tool change.",
                        "TOOL",
                    )
                numbers[number] = tool.id

    def operation(self, job, planning, tool, gi, oi, op):

        setup, topo, ctx = planning.setup, planning.topo, planning.ctx
        if setup.rotary:
            return self.rotary_operation(job, planning, tool, gi, oi, op)
        if op.kind not in KINDS or not op.geometry:
            raise ValueError(f"{op.name}: select machining geometry first")
        start = op.start.resolve(job.mesh, topo, op.geometry, setup.stock)
        end = op.end.resolve(job.mesh, topo, op.geometry, setup.stock)
        if (
            op.kind in AREA_KINDS
            and op.start.source == "selection"
            and math.isfinite(start)
            and math.isfinite(end)
            and start <= end + 1e-6
        ):
            # A single flat floor selection has no higher edge: begin at the material
            # surface (air-cut removal then drops to the current material top).
            start = Depth("stock_top", op.start.value).resolve(job.mesh, topo, op.geometry, setup.stock)
            ctx.log(f"  {op.name}: flat selection; start taken from the material surface Z{start:g}")
        if not (math.isfinite(start) and math.isfinite(end)) or end > start:
            raise ValueError(f"{op.name}: end Z must be at or below start Z")
        if not op.auto_stepdown and (op.stepdown <= 0 or not math.isfinite(op.stepdown)):
            raise ValueError(f"{op.name}: stepdown must be positive")
        cutting = resolve_cutting(job.machine, tool, setup.stock, op)
        step = cutting.stepdown
        if step <= 0 or not math.isfinite(step):
            raise ValueError(f"{op.name}: tool depth per pass must be positive")
        count = max(1, math.ceil((start - end) / step))
        if count > 10000:
            raise ValueError(f"{op.name}: too many depth passes")

        safe = safe_height(job)
        if safe <= max(float(job.mesh.bounds[1][2]), start, setup.stock.top if setup.stock.allocated else -math.inf):
            raise ValueError("Safe Z must be above the model and all operation start heights")
        generator = generator_for(op)
        selection = Selection.resolve(op, topo, setup, generator.clearing)
        if op.area_order not in ("area", "depth"):
            raise ValueError(f"{op.name}: unknown area order '{op.area_order}'")

        run = OperationRun(op, tool, gi, oi, cutting, start, end, step, count, direction_for(job, op))
        generator.validate(run, selection)
        generator.generate(run, selection, planning)

    def rotary_operation(self, job, planning, tool, gi, oi, op):
        """One operation of 4-axis work: a Contour works the whole model about the axis (no picked geometry); a
        Pocket is three-axis work with the stock held at one angle (RotaryPocket)."""
        setup = planning.setup
        if op.kind not in ("contour", "pocket"):
            raise ValueError(
                f"{op.name}: 4-axis work has Contour and Pocket so far; switch the {op.kind} operation off or delete it"
            )
        axis = RotaryAxis.of(setup, job.machine)
        if axis is None:
            raise ValueError("4-axis work needs allocated stock: it turns about the middle of the stock")
        if op.kind == "pocket":
            return RotaryPocket(planning, axis).plan(self.operation, tool, (gi, oi), op)
        cutting = resolve_cutting(job.machine, tool, setup.stock, op)
        step = cutting.stepdown
        if step <= 0 or not math.isfinite(step):
            raise ValueError(f"{op.name}: tool depth per pass must be positive")
        run = OperationRun(op, tool, gi, oi, cutting, axis.swing, 0.0, step, 1, direction_for(job, op))
        RotaryContourGenerator().generate(run, axis, planning)
