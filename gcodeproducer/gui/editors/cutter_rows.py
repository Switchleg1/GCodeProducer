"""CutterRows — the rows of the Operation pane that belong to a cutter.

Start and End Z, the depth of cut, spindle speed and feeds, the cutting
direction, the leads, the stepover, the roughing clearance and the engagement
feeds: what a cutter needs and a beam does not. Owned by the CAM editor, which
shows them for cutter work (OPERATION_ROWS: "cutter") and asks them to load
and store an operation.
"""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout
from PyQt6.QtWidgets import QWidget

from gcodeproducer.core.cam.cam_constants import LEAD_ANGLE_RANGE, LEAD_MODES, LEAD_OUT_ANGLE_RANGE, RAMP_ANGLE
from gcodeproducer.core.cam.operation import Operation
from gcodeproducer.gui.controls import NumberBox

from .editors_constants import (
    CUT_DIRECTIONS,
    CUTTER_TIPS,
    DEPTH_ROWS,
    DEPTH_SOURCES,
    ENGAGEMENT_CONTROLS,
    MACHINE_FEED_DEFAULTS,
    RATE_FIELDS,
    SECTION_BODY_MARGINS,
)
from .lead_arcs import LeadArcs
from .section import Section


def spin(lo, hi, value, unit=""):
    """A number box of the Operation pane."""
    return NumberBox(lo, hi, value, unit=unit)


class CutterRows:
    """The cutter's rows of the Operation pane (see the module): built into the editor's form in the places the
    editor asks, loaded from and stored into an operation."""

    def __init__(self, editor):
        self.editor = editor
        edited = editor._edit
        self.stepover = spin(0.1, 100, 40, "%")
        self.stepover.setToolTip(CUTTER_TIPS["stepover"])
        self.stock = spin(0, 100, 0, "mm")
        self.stock.setToolTip(CUTTER_TIPS["stock"])
        for box in (self.stepover, self.stock):
            box.valueChanged.connect(edited)

    # ----------------------------------------------------------------- building
    def build_depths(self, form):
        """Start Z and End Z, what they come to, and Use selection depths."""
        editor = self.editor
        self.depth_controls = {}
        for key, title in DEPTH_ROWS:
            source = QComboBox()
            for label, value in DEPTH_SOURCES:
                source.addItem(label, value)
            value = spin(-10000, 10000, 0, "mm")
            extreme = QComboBox()
            extreme.addItem("Maximum Z", "max")
            extreme.addItem("Minimum Z", "min")
            use = QPushButton("Use selected reference")
            use.setToolTip(CUTTER_TIPS["use_reference"])
            use.clicked.connect(lambda _=False, k=key: editor.use_depth(k))
            source.currentIndexChanged.connect(editor._edit)
            value.valueChanged.connect(editor._edit)
            extreme.currentIndexChanged.connect(editor._edit)
            box = QWidget()
            column = QVBoxLayout(box)
            column.setContentsMargins(0, 0, 0, 0)
            column.addWidget(source)
            row = QHBoxLayout()
            row.addWidget(value, 1)
            row.addWidget(extreme, 1)
            column.addLayout(row)
            column.addWidget(use)
            form.addRow(title, box)
            self.depth_controls[key] = (source, value, extreme)
        self.depth_summary = QLabel("")
        self.depth_summary.setWordWrap(True)
        form.addRow(self.depth_summary)
        self.b_selection_depths = QPushButton("Use selection depths")
        self.b_selection_depths.setToolTip(CUTTER_TIPS["selection_depths"])
        self.b_selection_depths.clicked.connect(editor.use_selection_depths)
        form.addRow(self.b_selection_depths)

    def build_cutting(self, form):
        """The spindle speed and feeds (each unlocked or calculated), the depth of cut and the cutting direction."""
        edited, defaults = self.editor._edit, Operation()
        self.doc_override = QCheckBox("Unlock depth of cut")
        self.doc_override.setToolTip(CUTTER_TIPS["depth_of_cut"])
        self.doc_override.toggled.connect(edited)
        self.stepdown = spin(0.001, 1000, 1, "mm/pass")
        self.stepdown.setToolTip(CUTTER_TIPS["depth_of_cut"])
        self.stepdown.valueChanged.connect(edited)
        self.cutting_summary = QLabel("")
        self.cutting_summary.setWordWrap(True)
        form.addRow(self.cutting_summary)
        self.rate_controls = {}
        for key, (label, maximum, _flag, unit) in RATE_FIELDS.items():
            unlock = QCheckBox("Unlock " + label)
            unlock.toggled.connect(edited)
            value = spin(1, maximum, getattr(defaults, key), unit)
            value.setDecimals(0 if unit == "rpm" else 1)  # whole rpm; feeds to 0.1 mm/min
            value.valueChanged.connect(edited)
            form.addRow(unlock, value)
            self.rate_controls[key] = (unlock, value)
            if key == "feed":
                form.addRow(self.doc_override, self.stepdown)
        self.direction_override = QCheckBox("Unlock cutting direction")
        self.direction_override.setToolTip(CUTTER_TIPS["direction_override"])
        self.direction_override.toggled.connect(edited)
        self.direction = QComboBox()
        self.direction.setPlaceholderText("Machine default")
        self.direction.setToolTip(CUTTER_TIPS["direction"])
        for label, key in CUT_DIRECTIONS:
            self.direction.addItem(label, key)
        self.direction.currentIndexChanged.connect(edited)
        form.addRow(self.direction_override, self.direction)

    def build_leads(self, form):
        """Lead-in and Lead-out (each with its Arc box), the lead length and the two angles."""
        edited = self.editor._edit
        self.lead_in, self.lead_out = QComboBox(), QComboBox()
        for box, tip in ((self.lead_in, "lead_in"), (self.lead_out, "lead_out")):
            for label, key in LEAD_MODES:
                box.addItem(label, key)
            box.currentIndexChanged.connect(edited)
            box.setToolTip(CUTTER_TIPS[tip])
        form.addRow("Lead-in", self.lead_in)
        form.addRow("Lead-out", self.lead_out)
        self.lead_arcs = LeadArcs((self.lead_in, self.lead_out), form, edited)  # an Arc box beside each
        self.lead_length = spin(0, 1000, 0, "mm")
        self.lead_length.setSpecialValueText("Auto length")
        self.lead_angle = spin(*LEAD_ANGLE_RANGE, RAMP_ANGLE, "\u00b0")
        self.lead_angle.setToolTip(CUTTER_TIPS["lead_angle"])
        self.lead_out_angle = spin(*LEAD_OUT_ANGLE_RANGE, RAMP_ANGLE, "\u00b0")
        self.lead_out_angle.setToolTip(CUTTER_TIPS["lead_out_angle"])
        for label, box in (
            ("Lead length", self.lead_length),
            ("Lead-in angle", self.lead_angle),
            ("Lead-out angle", self.lead_out_angle),
        ):
            box.valueChanged.connect(edited)
            form.addRow(label, box)

    def build_feeds(self, form):
        """The engagement feeds, folded away in a section of their own."""
        self.feed_controls = {}
        body = QFrame()
        feeds = QFormLayout(body)
        feeds.setContentsMargins(*SECTION_BODY_MARGINS)
        self.feeds_section = Section(
            "Engagement feeds (% of tool feed)", body, expanded=False, key="cam.engagement_feeds", level=1
        )
        for key, label in ENGAGEMENT_CONTROLS:
            box = spin(0, 300, 0, "%")
            box.setDecimals(0)
            machine = key in MACHINE_FEED_DEFAULTS
            box.setSpecialValueText("Machine default" if machine else "Tool default")
            box.setToolTip(
                CUTTER_TIPS.get(key, "")
                + f"0 inherits the {'machine' if machine else 'tool'} default. "
                + CUTTER_TIPS["engagement_feed"]
            )
            box.valueChanged.connect(self.editor._edit)
            self.feed_controls[key] = box
            feeds.addRow(label, box)
        note = QLabel(CUTTER_TIPS["engagement_note"])
        note.setWordWrap(True)
        feeds.addRow(note)
        form.addRow(self.feeds_section)

    def rows(self):
        """Every row of the form that is the cutter's (shown for cutter work only)."""
        rows = [source.parentWidget() for source, _, _ in self.depth_controls.values()]
        rows += [self.depth_summary, self.cutting_summary, self.doc_override, self.direction_override]
        rows += [unlock for unlock, _ in self.rate_controls.values()]
        rows += [*self.lead_arcs.rows, self.lead_length, self.lead_angle, self.lead_out_angle]
        return [*rows, self.stepover, self.stock, self.feeds_section]

    # ------------------------------------------------------------ load, store
    def load_depths(self, op):
        """Show ``op``'s Start and End Z."""
        for key, (source, value, extreme) in self.depth_controls.items():
            depth = getattr(op, key)
            source.setCurrentIndex(source.findData(depth.source))
            value.setValue(depth.value)
            extreme.setCurrentIndex(extreme.findData(depth.extreme))

    def load(self, op):
        """Show ``op`` in the cutter's rows."""
        self.depth_summary.setText("")
        self.load_depths(op)
        self.doc_override.setChecked(not op.auto_stepdown)
        self.stepdown.setValue(op.stepdown)
        self.stepdown.setEnabled(not op.auto_stepdown)
        for key, (unlock, value) in self.rate_controls.items():
            unlock.setChecked(getattr(op, RATE_FIELDS[key][2]))
            value.setValue(getattr(op, key))
            value.setEnabled(unlock.isChecked())
        self.lead_in.setCurrentIndex(self.lead_in.findData(Operation.lead_mode(op.lead_in)))
        self.lead_out.setCurrentIndex(self.lead_out.findData(Operation.lead_mode(op.lead_out)))
        self.lead_arcs.load(op)
        self.lead_length.setValue(op.lead_length)
        self.lead_angle.setValue(op.lead_angle)
        self.lead_out_angle.setValue(op.lead_out_angle)
        self.stepover.setValue(op.stepover)
        self.stock.setValue(op.stock)
        self.direction_override.setChecked(op.cut_direction != "machine")
        self.direction.setCurrentIndex(self.direction.findData(op.cut_direction))
        for key, box in self.feed_controls.items():
            box.setValue(getattr(op, key))

    def store(self, op):
        """Write the cutter's rows into ``op``."""
        for key, (source, value, extreme) in self.depth_controls.items():
            depth = getattr(op, key)
            depth.source, depth.value, depth.extreme = source.currentData(), value.value(), extreme.currentData()
        op.auto_stepdown = not self.doc_override.isChecked()
        self.stepdown.setEnabled(not op.auto_stepdown)
        op.stepdown, op.stepover, op.stock = self.stepdown.value(), self.stepover.value(), self.stock.value()
        for key, (unlock, value) in self.rate_controls.items():
            setattr(op, RATE_FIELDS[key][2], unlock.isChecked())
            setattr(op, key, value.value())
            value.setEnabled(unlock.isChecked())
        op.lead_in, op.lead_out = self.lead_in.currentData() or "every", self.lead_out.currentData() or "every"
        self.lead_arcs.store(op)
        op.lead_length, op.lead_angle = self.lead_length.value(), self.lead_angle.value()
        op.lead_out_angle = self.lead_out_angle.value()
        if self.direction_override.isChecked() and self.direction.currentIndex() < 0:
            self.direction.blockSignals(True)
            self.direction.setCurrentIndex(0)
            self.direction.blockSignals(False)
        op.cut_direction = self.direction.currentData() if self.direction_override.isChecked() else "machine"
        for key, box in self.feed_controls.items():
            setattr(op, key, box.value())

    # ------------------------------------------------------- calculated values
    def set_calculated(self, values):
        """Show the values the planner works out (spindle, feeds, depth of cut, direction) where not unlocked."""
        if not self.direction_override.isChecked() and "cut_direction" in values:
            self.direction.blockSignals(True)
            self.direction.setCurrentIndex(self.direction.findData(values["cut_direction"]))
            self.direction.blockSignals(False)
        for key, (unlock, value) in self.rate_controls.items():
            if not unlock.isChecked() and key in values:
                value.blockSignals(True)
                value.setValue(values[key])
                value.blockSignals(False)
        if not self.doc_override.isChecked() and "stepdown" in values:
            self.stepdown.blockSignals(True)
            self.stepdown.setValue(values["stepdown"])
            self.stepdown.blockSignals(False)

    def override_fields(self):
        """The operation's number boxes by field name (operation attribute), for value warnings."""
        fields = {"stepdown": self.stepdown, "stepover": self.stepover, "end": self.depth_controls["end"][1]}
        fields.update({key: value for key, (_unlock, value) in self.rate_controls.items()})
        fields.update(self.feed_controls)
        return fields

    def show_overrides(self, messages, skip=()):
        """Warn on every field whose value is not used as entered (see value_overrides); clear the rest.

        ``skip``: fields left as they are (End Z is judged with the resolved depths, which only the
        background planning result has).
        """
        for key, box in self.override_fields().items():
            if key not in skip:
                box.set_warning(messages.get(key))
