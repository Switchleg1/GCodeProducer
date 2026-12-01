"""MaterialSimulation — the emitted program replayed against the material, in order, across all operations."""

import numpy as np

from gcodeproducer.core.gcode.gcode_constants import CAM_CUT_FEATURES
from gcodeproducer.core.settings.preferences import pref
from .cam_constants import (
    HYBRID_MAX_SWEEPS,
    HYBRID_DISPLAY_LEVELS,
    HOLDER_TOLERANCE,
    HYBRID_SECTION_TOLERANCE,
    LIVE_DISPLAY_CELLS,
    LIVE_MAX_CELLS,
    RAMP_ANGLE,
)
from .hybrid_stock import HybridStock
from .tool_reach import holder_parts, part_contact
from .lead_angle import lead_slope
from .live_material import LiveMaterial
from .material_output import MaterialOutput
from .planner.planner_constants import CLEARANCE_MARGIN
from .preview_sweeps import arc_segments, profile
from .sweep_surface import surface


class MaterialSimulation:
    """Replays every move of a program and keeps three records of the material.

    ``state`` is the height field the checks are made against (contact of
    rapids, plunges into uncleared stock, tabs). ``detail`` holds the recorded
    cutter sweeps the per-operation outputs are drawn from (None once a
    cutter or an arc cannot be modelled; the outputs then use the grid).
    ``rows`` are the same sweeps as plain numbers, for the material at the
    playback position (:class:`LiveMaterial`).
    """

    def __init__(self, job, program, state, sim):
        self.job, self.program, self.state, self.sim = job, program, state, sim
        self.stock = job.cam_setup.stock
        by_id = {t.id: t.resolved() for t in job.tools}
        self.tools = {int(by_id[t.id].get("tool_number", 1)): by_id[t.id] for t in job.tools}
        self.layer_tools = {layer.index: by_id.get(getattr(layer, "cam_tool_id", None)) for layer in job.layers}
        self.angles = {
            layer.index: getattr(getattr(layer, "cam_operation_config", None), "lead_angle", RAMP_ANGLE)
            for layer in job.layers
        }
        self.fallback = by_id[job.tools[0].id] if job.tools else None
        self.outputs = [MaterialOutput("Initial material", -1, state.surface(), state.resolution, state.heights.copy())]
        self.warnings = []
        self.spindle, self.last_op, self.last_layer = False, None, -1
        self.intended = CAM_CUT_FEATURES | {"plunge", "lead_in", "lead_out"}
        # A swept flat cutter has the same geometry for every CAM strategy.
        self.detail = HybridStock.for_height_state(state)
        self.profiles = {}
        self.plane, self.incremental_centres = "G17", True
        self.floors, self.tip_levels = set(), set()
        self.rows = []  # every cutting sweep in order, for the material at the playback position
        # Parts of the tool above its flutes that met material: what -> [lines, deepest mm, first (line, X, Y, Z)]
        self.holder = {}
        self.holder_parts = {}  # id of a tool's values: its holder_parts
        self.note = None  # a line for the log about how the outputs are drawn

    def warn(self, text):
        if len(self.warnings) < 100 and text not in self.warnings:
            self.warnings.append(text)

    def snapshot(self, label):
        """Record the material as it stands as the output of the operation ``label``."""
        state = self.state
        if self.detail is None:
            positions = state.surface(LIVE_DISPLAY_CELLS)  # as fine as the material at the playback position
        else:
            levels = []
            for candidates in (sorted(self.floors), sorted(self.tip_levels - self.floors)):
                count = min(len(candidates), HYBRID_DISPLAY_LEVELS - len(levels))
                levels.extend(candidates[k] for k in np.linspace(0, len(candidates) - 1, count, dtype=int))
            positions = surface(self.detail, levels, HYBRID_SECTION_TOLERANCE, state.tabs)
        self.outputs.append(MaterialOutput(label, self.last_layer, positions, state.resolution, state.heights.copy()))

    # --------------------------------------------------------------------- run
    def run(self, log=None):
        """Replay the program: (warnings, material outputs). Leaves ``job.material_live`` set."""
        state = self.state
        if state.coarsened:
            self.warn(
                f"Material grid coarsened from {state.requested:g} to {state.resolution:g} mm by the global cell "
                "limit; raise it in Settings for finer checks."
            )
        for i, line in enumerate(self.program.lines):
            self.modal(line)
            if self.sim.motion[i] and self.sim.moved[i]:
                self.move(i, line)
        if self.last_op is not None:
            self.snapshot(self.last_op)
        self.warnings.extend(self.holder_report())
        job = self.job
        job.holder_lines = sorted({i for record in self.holder.values() for i in record[0]})
        job.material_live = LiveMaterial(
            self.stock,
            pref(job, "stock_resolution"),
            min(pref(job, "stock_max_cells"), LIVE_MAX_CELLS),
            state.tabs,
            np.asarray(self.rows, np.float64).reshape(-1, 8),
        )
        if log and self.note:
            log(self.note)
        if log:
            log(
                f"  current material: {state.nx} x {state.ny} cells, {state.resolution:g} mm, "
                f"{len(self.outputs) - 1} operation outputs"
            )
        return self.warnings, self.outputs

    def modal(self, line):
        """Follow the operation, spindle, arc plane and arc-centre mode a line sets."""
        if line.op and line.op != self.last_op:
            if self.last_op is not None:
                self.snapshot(self.last_op)
            self.last_op = line.op
        if line.op:
            self.last_layer = max(self.last_layer, line.layer)
        if line.cmd in ("M3", "M4"):
            self.spindle = line.params.get("S", 1) > 0
        elif line.cmd == "M5":
            self.spindle = False
        if line.cmd in ("G17", "G18", "G19"):
            self.plane = line.cmd
        if line.cmd in ("G90.1", "G91.1"):
            self.incremental_centres = line.cmd == "G91.1"

    def move(self, i, line):
        """One motion: check it against the material, then remove what it cuts."""
        sim, state = self.sim, self.state
        tool = (self.layer_tools.get(line.layer) if line.op else None) or self.tools.get(
            int(sim.tool[i]), self.fallback
        )
        if tool is None:
            return
        radius = float(tool.get("diameter", 0)) / 2
        if 2 * radius < 2 * state.resolution:
            self.warn(
                "Tool diameter is below twice the material grid resolution; small contacts/removal may be missed. "
                "Use a finer grid."
            )
        a = np.array([sim.px[i], sim.py[i], sim.pz[i]])
        b = np.array([sim.x[i], sim.y[i], sim.z[i]])
        self.check(i, line, tool, a, b, radius)
        self.check_holder(i, tool, a, b)
        command = sim.motion_cmd[i]
        cutting = self.spindle and line.feature in self.intended and line.op
        if command == "G1" and cutting:
            # The planner removed material along its exact sub-moves; the program's coordinates are
            # rounded to 0.001 mm and its collinear sub-moves merged. Removing a hair wider keeps a
            # grid cell at the very edge of a cut from standing here when the planner cut it.
            state.cut(a, b, radius + CLEARANCE_MARGIN)
        if command in ("G1", "G2", "G3") and cutting and min(a[2], b[2]) < self.stock.top:
            self.record(i, line, tool, a, b, radius)

    # ------------------------------------------------------------------ checks
    def check(self, i, line, tool, a, b, radius):
        """Warn where the move meets a tab, the table, material on a rapid, or material it should not cut."""
        sim, state = self.sim, self.state
        contact = state.contact(a, b, radius)
        up = np.linalg.norm(a[:2] - b[:2]) < 1e-6 and b[2] > a[2]
        label = f"Line {i + 1}"
        if not up and state.tab_contact(a, b, radius):
            self.warn(f"{label}: cutter motion intersects a protected holding tab.")
        if min(a[2], b[2]) < state.bottom - 1e-3:
            self.warn(f"{label}: motion below material bottom; table/spoilboard risk.")
        if sim.motion_cmd[i] == "G0" and contact and not up:
            self.warn(f"{label}: rapid motion contacts CURRENT remaining material (grid {state.resolution:g} mm).")
        elif sim.motion_cmd[i] in ("G1", "G2", "G3") and contact and not up:
            if line.feature not in self.intended or not line.op:
                self.warn(f"{label}: unclassified feed contacts current material.")
            if not self.spindle:
                self.warn(f"{label}: material contact with spindle stopped.")
        if contact and line.feature in ("plunge", "lead_in") and b[2] < a[2]:
            self.check_entry(label, line, tool, a, b, radius)

    def check_holder(self, i, tool, a, b):
        """Record where the shank, the chuck or the spindle meets the material as it stands before the move."""
        if min(a[2], b[2]) >= self.stock.top:
            return
        key = id(tool)
        if key not in self.holder_parts:
            parts = holder_parts(tool, self.job.machine)
            reach = (min((p[1] for p in parts), default=0.0), max((p[2] for p in parts), default=0.0))
            self.holder_parts[key] = parts, reach
        parts, (lowest, widest) = self.holder_parts[key]
        if not parts:
            return
        # Most moves: nothing near them stands as high as the lowest part, within the widest. One look decides.
        region = self.state._box(a, b, widest)
        if region is None or float(self.state.heights[region].max()) <= min(a[2], b[2]) + lowest + HOLDER_TOLERANCE:
            return
        for what, height, width, note in parts:
            depth = part_contact(self.state, a, b, height, width)
            if depth > HOLDER_TOLERANCE:
                record = self.holder.setdefault(what, [[], 0.0, (i, *b), note, height, width])
                record[0].append(i)
                if depth > record[1]:
                    record[1] = depth
                break  # one part is enough to flag the move; the lowest is the first to meet material

    def holder_report(self):
        """Warnings for the parts of the tool that met material, one per part, naming the first line."""
        names = {
            "shank": (
                "the shank above the flutes",
                "Use a tool with longer flutes, or clear the material beside the wall first",
            ),
            "chuck": ("the chuck", "Extend the tool's stickout (and enter it), or clear around the cut first"),
            "spindle": ("the spindle body", "Extend the tool's stickout, or cut less deep"),
        }
        out = []
        for what, (lines, deepest, (first, x, y, z), note, height, width) in self.holder.items():
            part, advice = names[what]
            out.append(
                f"Line {first + 1}: {part} ({2 * width:g} mm across, from {height:g} mm above the tip{note}) meets the "
                f"material on {len(lines):,} move(s), first near X{x:.2f} Y{y:.2f} with the tip at Z{z:.2f}, up to "
                f"{deepest:.2f} mm into it. {advice}. These moves are shown as Collision in Preview."
            )
        return out

    def check_entry(self, label, line, tool, a, b, radius):
        """Warn where a plunge, or a ramp steeper than its lead-in angle, goes deeper into stock than the tool may."""
        horizontal = float(np.linalg.norm(b[:2] - a[:2]))
        drop = float(a[2] - b[2])
        angle = self.angles.get(line.layer, RAMP_ANGLE) if line.feature == "lead_in" else RAMP_ANGLE
        if horizontal > 1e-6 and drop <= horizontal * lead_slope(angle) + 1e-6:
            # A ramped entry within the ramp angle: the tool tip descends gradually; walls beside it are side cutting.
            return
        # Plunge (or over-steep ramp): material under the tool that this move itself descends
        # through. Material above the move's start height is side contact, not axial entry.
        doc = float(tool.get("max_doc", 0) or 0)
        uncleared = min(self.state.height_at(b[:2], radius), float(a[2])) - b[2]
        if doc > 0 and uncleared > doc + self.state.resolution:
            kind = "plunge" if horizontal <= 1e-6 else f"ramp steeper than {angle:g}°"
            self.warn(
                f"{label}: estimated uncleared entry depth {uncleared:g} mm ({kind}) exceeds tool depth/pass "
                f"{doc:g}; verify prior clearing."
            )

    # ----------------------------------------------------------------- removal
    def record(self, i, line, tool, a, b, radius):
        """Record the sweeps of a cutting move: as rows for the live material, and in the detail stock."""
        sim = self.sim
        arc = sim.motion_cmd[i] in ("G2", "G3")
        key = tool.get("type", "endmill"), radius, tool.get("vangle", 0)
        if key not in self.profiles:
            self.profiles[key] = profile(tool, radius)
        bands = self.profiles[key]
        if not arc:
            chords = [(a, b, 0.0)]
        elif self.plane == "G17" and self.incremental_centres:
            chords = arc_segments(a, b, line.params, sim.motion_cmd[i] == "G2", sim.scale[i])
        else:
            chords = None
        for start, end, error in chords or ():
            for h, r in bands or [(0.0, radius)]:
                if r > error:
                    self.rows.append((i, *start[:2], start[2] + h, *end[:2], end[2] + h, r - error + CLEARANCE_MARGIN))
        if self.detail is None:
            return
        if not bands or chords is None:
            self.detail = None
            self.warn("Material Preview uses the grid: cutter profile or arc format not modeled.")
            return
        if len(self.rows) > HYBRID_MAX_SWEEPS:
            # Sectioning every sweep of a very long program for the picture costs minutes: the grid is drawn.
            self.detail = None
            self.note = (
                f"  material after each operation is drawn from the {self.state.resolution:g} mm grid: the program "
                f"has more than {HYBRID_MAX_SWEEPS:,} cutting moves (the material at the playback position is "
                "unaffected)"
            )
            return
        for start, end, error in chords:
            for h, r in bands:
                zmin = min(start[2], end[2]) + h
                if r <= error or zmin >= self.stock.top:
                    continue
                self.detail.cut((*start[:2], start[2] + h), (*end[:2], end[2] + h), r - error)
                (self.floors if start[2] == end[2] else self.tip_levels).add(float(zmin))
