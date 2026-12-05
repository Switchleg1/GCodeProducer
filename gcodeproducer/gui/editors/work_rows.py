"""WorkRows — the rows of the Operation pane that belong to a kind of work: 4-axis, and laser.

Owned by the CAM editor. For 4-axis work it shows the RotaryRow of a Contour
or a Pocket. For laser work it shows the LaserRow instead of everything that
belongs to a cutter (depths from Start to End, spindle and feeds, cutting
direction, leads, stepover, roughing clearance, limit by the model), offers
only the laser's operation kinds and strategies, and keeps the one tool
group of a laser setup: the beam.
"""

from __future__ import annotations

from gcodeproducer.core.cam.cam_constants import KIND_LABELS, KINDS
from gcodeproducer.core.cam.tool_group import ToolGroup
from gcodeproducer.core.laser.laser_constants import (
    LASER_KINDS,
    LASER_ROTARY_STRATEGIES,
    LASER_STRATEGIES,
    LASER_TOOL_ID,
)

from .editors_constants import ROTARY_KINDS
from .laser_row import LaserRow
from .rotary_row import RotaryRow


class WorkRows:
    """The 4-axis and laser rows of the CAM editor's Operation pane, and what laser work hides of it."""

    def __init__(self, editor, form):
        self.editor, self.form = editor, form
        self.rotary_row = RotaryRow()  # 4-axis: Contour edges first and reach; Pocket held angle
        self.laser_row = LaserRow()
        for row in (self.rotary_row, self.laser_row):
            row.changed.connect(editor._edit)
            form.addRow(row)
        self._kinds = None

    def cutter_rows(self):
        """The rows of the form that belong to a cutter: hidden in laser work."""
        e = self.editor
        rows = [source.parentWidget() for source, _, _ in e.depth_controls.values()]
        rows += [e.depth_summary, e.b_selection_depths, e.cutting_summary, e.doc_override, e.direction_override]
        rows += [unlock for unlock, _ in e.rate_controls.values()]
        rows += [e.lead_in, e.lead_out, e.lead_length, e.lead_angle, e.lead_out_angle, e.stepover, e.stock]
        return [*rows, e.feeds_section]

    def prepare(self, setup):
        """When a setup is shown: laser work has one tool group, the beam, and the laser's operation kinds."""
        laser = bool(setup.laser)
        if laser and not setup.groups:
            setup.groups.append(ToolGroup(LASER_TOOL_ID))
        kinds = (("contour",) if setup.rotary else LASER_KINDS) if laser else KINDS
        if kinds != self._kinds:
            self._kinds = kinds
            combo = self.editor.kind
            combo.clear()
            for kind in kinds:
                combo.addItem(KIND_LABELS[kind], kind)

    def new(self, op, setup):
        """A new operation in a laser setup starts as laser work: a fixed depth of cut, lines along X."""
        if not setup.laser:
            return
        op.auto_stepdown, op.stepdown, op.limit_by_model = False, 0.1, False
        if op.kind in LASER_STRATEGIES:
            op.strategy = LASER_STRATEGIES[op.kind][0][1]
        if op.kind == "contour" and setup.rotary:
            op.strategy = LASER_ROTARY_STRATEGIES[setup.rotary][0][1]
        if op.kind == "contour":
            op.laser_passes = 0  # as many as the model needs
        if op.kind == "profile":
            op.side = "middle"  # on the line: an engraving

    def show(self, op):
        """Show the rows of ``op`` (or of none) for the setup's kind of work."""
        e, form = self.editor, self.form
        setup = e.setup
        laser, rotary = bool(setup.laser), getattr(setup, "rotary", "")
        form.setRowVisible(self.rotary_row, op is not None and op.kind in ROTARY_KINDS and bool(rotary) and not laser)
        self.rotary_row.show_for(op if not laser else None, rotary)
        form.setRowVisible(self.laser_row, laser and op is not None)
        for row in self.cutter_rows():
            form.setRowVisible(row, not laser)
        if op is None:
            return
        self.rotary_row.load(op)
        if not laser:
            return
        for row in (e.limit_by_model, e.follow_surface, e.stay_down):
            form.setRowVisible(row, False)
        choices = LASER_STRATEGIES.get(op.kind, ())
        if rotary:  # Laser 4D: a Contour's lines along or around the turning axis
            choices = LASER_ROTARY_STRATEGIES[rotary] if op.kind == "contour" else ()
        form.setRowVisible(e.strategy, bool(choices))
        e.strategy.clear()
        for label, value in choices:
            e.strategy.addItem(label, value)
        e.strategy.setCurrentIndex(max(0, e.strategy.findData(op.strategy)) if choices else -1)
        e.strategy.setEnabled(bool(choices))
        self.laser_row.load(op)

    def store(self, op):
        """Write the rows shown into ``op`` (after the editor's own fields)."""
        self.rotary_row.store(op)
        if self.editor.setup.laser:
            self.laser_row.store(op)
            if op.kind in LASER_STRATEGIES and self.editor.strategy.currentData() is not None:
                op.strategy = self.editor.strategy.currentData()
