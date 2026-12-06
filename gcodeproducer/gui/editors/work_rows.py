"""WorkRows — the rows of the Operation pane that belong to a kind of work: 4-axis, and laser.

Owned by the CAM editor: the RotaryRow of a 4-axis Contour or Pocket, and
the LaserRow of laser work (which the editor shows instead of the cutter's
rows: OPERATION_ROWS). It keeps the one tool group of a laser setup, the
beam, and fills the list of operation kinds with those the setup's kind of
work has (KINDS_OF).
"""

from __future__ import annotations

from gcodeproducer.core.cam.cam_constants import KIND_LABELS, KINDS_OF
from gcodeproducer.core.cam.tool_group import ToolGroup
from gcodeproducer.core.laser.laser_constants import LASER_TOOL_ID

from .laser_row import LaserRow
from .rotary_row import RotaryRow


class WorkRows:
    """The 4-axis and laser rows of the CAM editor's Operation pane, and its list of operation kinds."""

    def __init__(self, editor, form):
        self.editor, self.form = editor, form
        self.rotary_row = RotaryRow()  # 4-axis: Contour edges first and reach; Pocket held angle
        self.laser_row = LaserRow()
        for row in (self.rotary_row, self.laser_row):
            row.changed.connect(editor._edit)
            form.addRow(row)
        self._kinds = None

    def prepare(self, setup):
        """When a setup is shown: laser work has one tool group, the beam, and the laser's operation kinds."""
        laser = setup.mode.laser
        if laser and not setup.groups:
            setup.groups.append(ToolGroup(LASER_TOOL_ID))
        kinds = KINDS_OF[setup.work]
        if kinds != self._kinds:
            self._kinds = kinds
            combo = self.editor.kind
            combo.clear()
            for kind in kinds:
                combo.addItem(KIND_LABELS[kind], kind)

    def show(self, op):
        """Load ``op`` (or none) into the rows of its kind of work (which of them show is the editor's: the
        OPERATION_ROWS table)."""
        setup = self.editor.setup
        self.rotary_row.show_for(op if not setup.mode.laser else None, setup.rotary)
        if op is None:
            return
        self.rotary_row.load(op)
        if setup.mode.laser:
            self.laser_row.load(op)

    def store(self, op):
        """Write the rows shown into ``op`` (after the editor's own fields)."""
        self.rotary_row.store(op)
        if self.editor.setup.mode.laser:
            self.laser_row.store(op)
