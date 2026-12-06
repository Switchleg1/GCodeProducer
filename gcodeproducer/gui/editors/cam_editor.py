"""Tool-change tree and operation-owned geometry / depth references."""

from __future__ import annotations

from operator import attrgetter

from .section import Section
from .work_rows import WorkRows
from .cutter_rows import CutterRows
from .editors_constants import NEW_OPERATIONS, OPERATION_ENABLED, OPERATION_ROWS
from .editors_constants import (
    PICK_MODES,
    SECTION_BODY_MARGINS,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QPushButton,
    QComboBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QCheckBox,
    QFrame,
)
from gcodeproducer.core.cam.cam_setup import CAMSetup
from gcodeproducer.core.cam.depth import Depth
from gcodeproducer.core.cam.operation import Operation
from gcodeproducer.core.cam.tool_group import ToolGroup
from gcodeproducer.core.cam.work_offers import strategies, strategy_choices
from gcodeproducer.core.cam.cam_constants import (
    KINDS,
    KIND_LABELS,
    PROFILE_SIDE_LABELS,
    AREA_KINDS,
)
from gcodeproducer.core.settings.settings_constants import DEFAULTS
from gcodeproducer.gui.controls import NumberBox


class CAMEditor(QWidget):
    """The CAM setup pane: the tree of tool changes and operations, and the form of the selected operation."""

    changed = pyqtSignal()
    selectionChanged = pyqtSignal()
    pickModeChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup = CAMSetup()
        self.tools = []
        self.defaults = {}  # global "default operation settings" (core.app_settings)
        self.last_pick = None
        self._loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        saved = QLabel("CAM setup — automatically saved per model")
        saved.setWordWrap(True)
        layout.addWidget(saved)
        self._build_tool_tree(layout)
        (form,) = self._build_operation_form()
        self._build_selection_rows(form)
        self.cutter = CutterRows(self)  # the rows of a cutter (not of a beam)
        self.cutter.build_depths(form)
        self.cutter.build_cutting(form)
        self.cutter.build_leads(form)
        self._build_area_rows()
        self._build_option_rows(form)
        self.cutter.build_feeds(form)
        self._row_widgets = self._rows()
        self._finish_layout(form, layout)

    def _build_tool_tree(self, layout):
        tools = Section("Tool changes & operations", key="cam.tool_changes")
        layout.addWidget(tools)
        row = QHBoxLayout()
        self.tool_combo = QComboBox()
        row.addWidget(self.tool_combo, 1)
        add = QPushButton("Add tool change")
        add.clicked.connect(self.add_tool)
        row.addWidget(add)
        tools.body.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Tool changes / operations"])
        self.tree.setMinimumHeight(130)
        self.tree.currentItemChanged.connect(self._selected)
        tools.body.addWidget(self.tree)
        row = QHBoxLayout()
        self.kind = QComboBox()
        for k in KINDS:
            self.kind.addItem(KIND_LABELS[k], k)
        row.addWidget(self.kind)
        add_op = QPushButton("Add operation")
        add_op.clicked.connect(self.add_operation)
        row.addWidget(add_op)
        for text, callback in (("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1)), ("Delete", self.delete)):
            b = QPushButton(text)
            b.setFixedWidth(60 if text == "Delete" else 28)
            b.clicked.connect(callback)
            row.addWidget(b)
        tools.body.addLayout(row)

    def _build_operation_form(self):
        self.details = QFrame()
        self.operation_form = form = QFormLayout(self.details)
        form.setContentsMargins(*SECTION_BODY_MARGINS)
        # Narrow docks: long labels put their field on the next line instead of forcing a scrollbar.
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.details_section = Section("Operation", self.details, key="cam.operation")
        self.name = QLineEdit()
        self.name.editingFinished.connect(self._edit)
        self.name.textEdited.connect(self._edit)
        form.addRow("Name", self.name)
        self.enabled = QCheckBox("Enabled")
        self.enabled.toggled.connect(self._edit)
        form.addRow(self.enabled)
        return (form,)

    def _build_selection_rows(self, form):
        self.geom_label = QLabel("No geometry selected")
        self.geom_label.setWordWrap(True)
        form.addRow(self.geom_label)
        self.pick_source = QComboBox()
        self.pick_source.addItem("Part + material + references", "both")
        self.pick_source.addItem("Part only", "part")
        self.pick_source.addItem("Material only", "stock")
        self.pick_source.addItem("Reference geometry only", "reference")
        self.pick_source.setToolTip(
            "By default pick part, material and drawn reference boundaries together. "
            "Use Reference geometry only to disambiguate overlapping outlines. "
            "The other choices are optional picking filters; neither clears existing selections. "
            "For an outside pocket, a horizontal material edge defines the blank rim and selected "
            "part rims or face footprints are retained inner boundaries."
        )
        self.pick_source.currentIndexChanged.connect(self._pick_source_changed)
        form.addRow("Pick from", self.pick_source)
        self.selections = QTreeWidget()
        self.selections.setHeaderLabels(["Selection", "Use for machining"])
        self.selections.setRootIsDecorated(False)
        self.selections.setMaximumHeight(150)
        self.selections.setToolTip(
            "Purpose is per selection. Uncheck an edge/face to keep it only as a height reference. "
            "Select its row, then use it for Start Z or End Z below."
        )
        self.selections.itemChanged.connect(self._selection_purpose_changed)
        self.selections.currentItemChanged.connect(
            lambda *_: self.b_remove_ref.setEnabled(self.selections.currentItem() is not None)
        )
        form.addRow(self.selections)  # full width: one row per picked reference
        # Actions for the list sit directly under it, as in every pane.
        row = QHBoxLayout()
        self.pick = QComboBox()
        for label, mode in PICK_MODES:
            self.pick.addItem(label, mode)
        self.pick.currentIndexChanged.connect(self._pick_changed)
        row.addWidget(self.pick, 1)
        self.b_remove_ref = QPushButton("Remove")
        self.b_remove_ref.setToolTip("Remove the selected reference from this operation (machining and height-only)")
        self.b_remove_ref.setEnabled(False)
        self.b_remove_ref.clicked.connect(self.remove_selected_reference)
        row.addWidget(self.b_remove_ref)
        clear = QPushButton("Clear geometry")
        clear.setToolTip(
            "Remove every machining reference of this operation (height-only references and Start/End links stay)"
        )
        clear.clicked.connect(self.clear_geometry)
        row.addWidget(clear)
        form.addRow(row)
        self.pick_status = QLabel("Click geometry to add/remove it from this operation.")
        self.pick_status.setWordWrap(True)
        form.addRow(self.pick_status)

    def _build_area_rows(self):
        self.area_order = QComboBox()
        self.area_order.addItem("Each area to full depth", "area")
        self.area_order.addItem("Each depth across all areas", "depth")
        self.area_order.setToolTip(
            "Separate pocket regions are areas; all contours around a pocket and its islands stay together. "
            "Finish one area before moving to the next, or visit all areas at each depth. "
            "Default for new operations comes from Settings → Default operation settings."
        )
        self.side = QComboBox()
        self.side.setToolTip(
            "Profile: which side of the selected edge the cutter runs on. Outside / Inside: beside a "
            "closed edge, a cutter radius plus the roughing clearance away. Middle: on the edge itself "
            "(a slot along it, or an engraving); open edges, such as a drawn line, need Middle. "
            "Every side takes the tool's Profile depth per pass: for Middle, where the cutter's whole "
            "width is in the material, check it or unlock the depth of cut."
        )
        for label, k in PROFILE_SIDE_LABELS:
            self.side.addItem(label, k)
        self.overcut = self.spin(0, 1000, 0, "mm")
        self.overcut.setToolTip(
            "Pocket: extend the removal region outward into stock that is not part of the model "
            "at the sampled pass depths, within the material boundary limit. "
            "Use this to overlap the next operation and avoid leaving a thin wall."
        )
        self.material_limit = self.spin(-1000, 1000, 0, "mm")
        self.material_limit.setToolTip(
            "Pocket / Contour, where the region reaches the blank edge: how far the cutter's outer edge may go "
            "relative to that edge. 0 touches it, -1 leaves 1 mm of material, +1 passes 1 mm beyond. "
            "Default comes from Settings → Default operation settings."
        )
        self.strategy = QComboBox()
        self.strategy.setPlaceholderText("Choose a cutting strategy")

    def _build_option_rows(self, form):
        for label, w in (
            ("Area order", self.area_order),
            ("Stepover", self.cutter.stepover),
            ("Profile side", self.side),
            ("Roughing clearance", self.cutter.stock),
            ("Overcut", self.overcut),
            ("Material boundary", self.material_limit),
            ("Cutting strategy", self.strategy),
        ):
            form.addRow(label, w)
            if isinstance(w, QComboBox):
                w.currentIndexChanged.connect(self._edit)
            elif w not in (self.cutter.stepover, self.cutter.stock):  # (those report to the editor themselves)
                w.valueChanged.connect(self._edit)
        self.stay_down = QCheckBox("Stay down between contours")
        self.stay_down.setToolTip(
            "Use short cutting-feed links inside the cutter-clearance region. Retract when no direct safe link exists. "
            "Contour cut one way (Climb/Conventional): come back along the line just cut instead of "
            "lifting back to the start of the next (off by default). Contour spiral: where it "
            "runs into the edge of the area, walk along the edge to where it comes back in. Contour "
            "wall-parallel contours (the shape of the area's walls, from its centre out): step straight "
            "across to the next contour."
        )
        self.stay_down.toggled.connect(self._edit)
        form.addRow(self.stay_down)
        self.limit_by_model = QCheckBox("Limit by the model surface")
        self.limit_by_model.setToolTip(
            "Checked: the pocket stops at the model. Each depth clears only what stands free of "
            "the model above it, so the part cannot be cut into, and the selection may have "
            "sloped edges. Unchecked: the selected shape is cut straight down to End Z whatever "
            "the model is (a flat selection is needed), the same at every depth."
        )
        self.limit_by_model.toggled.connect(self._limit_toggled)
        form.addRow(self.limit_by_model)
        self.follow_surface = QCheckBox("Follow the surface within each depth")
        self.follow_surface.setToolTip(
            "Pocket limited by the model surface: each depth also works the area up to the depth above, riding up the "
            "model surface instead of stopping at it, so slopes are not left as steps."
        )
        self.follow_surface.toggled.connect(self._edit)
        form.addRow(self.follow_surface)
        self.work = WorkRows(self, form)  # the rows of 4-axis and of laser work

    def _rows(self):
        """The widgets of the form by the names OPERATION_ROWS and OPERATION_ENABLED use."""
        cutter = self.cutter
        return {
            "area_order": [self.area_order],
            "side": [self.side],
            "overcut": [self.overcut],
            "limit_by_model": [self.limit_by_model],
            "follow_surface": [self.follow_surface],
            "stay_down": [self.stay_down],
            "cutter": cutter.rows(),
            "selection_depths": [cutter.b_selection_depths],
            "rotary": [self.work.rotary_row],
            "laser": [self.work.laser_row],
            "material_limit": [self.material_limit],
            "stepover": [cutter.stepover],
            "direction": [cutter.direction_override],
            "feeds": list(cutter.feed_controls.values()),
        }

    def show_rows(self, op):
        """Show, hide, enable and grey the rows of the form for ``op`` (or none), as the tables say."""
        work = self.setup.work
        for name, (works, kinds, flag) in OPERATION_ROWS.items():
            shown = op is not None and work in works and (kinds is None or op.kind in kinds)
            shown = shown and (flag is None or bool(getattr(op, flag)))
            for widget in self._row_widgets[name]:
                self.operation_form.setRowVisible(widget, shown)
        for name, uses in OPERATION_ENABLED.items():
            on = op is not None and any(op.kind == kind and strategy in (None, op.strategy) for kind, strategy in uses)
            for widget in self._row_widgets[name]:
                widget.setEnabled(on)
        if op is not None:
            self.cutter.direction.setEnabled(
                self.cutter.direction_override.isEnabled() and self.cutter.direction_override.isChecked()
            )

    def _finish_layout(self, form, layout):
        layout.addWidget(self.details_section)
        warning = QLabel(
            "Approximate 2.5D / 3-axis checks only; no holder or fixture simulation. "
            "Verify clearance and air-cut before machining."
        )
        warning.setWordWrap(True)
        layout.addWidget(warning)
        for combo in self.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        for label in self.details.findChildren(QLabel):
            label.setWordWrap(True)
        # Wrapped QLabel size hints can reserve a needlessly narrow label column
        # despite spare room before the field. Keep these short labels intact;
        # WrapLongRows can still move their fields below them in a narrow dock.
        for field in (self.cutter.stock, self.material_limit):
            form.labelForField(field).setWordWrap(False)
        self.rebuild()

    def _pick_changed(self, *_):
        mode = self.pick.currentData()
        if mode and self.pick_source.currentData() in ("stock", "reference"):
            mode = self.pick_source.currentData() + "_" + mode
        self.pickModeChanged.emit(mode)

    def _pick_source_changed(self, *_):
        if not self.pick.currentData() and self.operation() is not None:
            self.pick.setCurrentIndex(self.pick.findData("face"))
        else:
            self._pick_changed()

    @staticmethod
    def spin(lo, hi, value, unit=""):
        return NumberBox(lo, hi, value, unit=unit)

    def set_tools(self, tools):
        self.tools = list(tools)
        self.tool_combo.clear()
        for t in tools:
            self.tool_combo.addItem(f"T{t.get('tool_number', 1)} — {t.name}", t.id)
        self.rebuild()

    def set_setup(self, setup):
        self.setup = setup
        self.work.prepare(setup)
        self.last_pick = None
        self.pick.setCurrentIndex(0)
        self.pick_source.blockSignals(True)
        self.pick_source.setCurrentIndex(self.pick_source.findData("both"))
        self.pick_source.blockSignals(False)
        if setup.mode.turning:  # 4-axis work: Contour first (Pocket holds one angle)
            self.kind.setCurrentIndex(self.kind.findData("contour"))
        first = next(((gi, 0) for gi, g in enumerate(setup.groups) if g.operations), (None, None))
        self.rebuild(first)

    def indices(self):
        item = self.tree.currentItem()
        return item.data(0, Qt.ItemDataRole.UserRole) if item else (None, None)

    def operation(self):
        g, o = self.indices()
        return self.setup.groups[g].operations[o] if g is not None and o is not None else None

    def rebuild(self, select=None):
        select = select if select is not None else self.indices()
        self.tree.blockSignals(True)
        self.tree.clear()
        tools = {t.id: t for t in self.tools}
        for gi, group in enumerate(self.setup.groups):
            tool = tools.get(group.tool_id)
            title = f"T{tool.get('tool_number', 1)} — {tool.name}" if tool else f"Missing tool: {group.tool_id}"
            root = QTreeWidgetItem([title])
            root.setData(0, Qt.ItemDataRole.UserRole, (gi, None))
            self.tree.addTopLevelItem(root)
            if select == (gi, None):
                self.tree.setCurrentItem(root)
            for oi, op in enumerate(group.operations):
                item = QTreeWidgetItem(
                    [f"{KIND_LABELS.get(op.kind, op.kind.title())}: {op.name}" + (" (off)" if not op.enabled else "")]
                )
                item.setData(0, Qt.ItemDataRole.UserRole, (gi, oi))
                root.addChild(item)
                if select == (gi, oi):
                    self.tree.setCurrentItem(item)
            root.setExpanded(True)
        self.tree.blockSignals(False)
        self._selected()

    def add_tool(self):
        tool_id = self.tool_combo.currentData()
        if not tool_id:
            return
        self.setup.groups.append(ToolGroup(tool_id))
        self.rebuild((len(self.setup.groups) - 1, None))
        self.changed.emit()

    def add_operation(self):
        gi, _ = self.indices()
        if gi is None:
            return
        kind = self.kind.currentData()
        tool = next((t for t in self.tools if t.id == self.setup.groups[gi].tool_id), None)
        op = Operation(
            kind=kind,  # named after its kind, with the kind's first cutting strategy
            auto_stepdown=True,
            stepdown=float(tool.get("max_doc", 1) or 1) if tool else 1,
            area_order=self.defaults.get("default_area_order", DEFAULTS["default_area_order"]),
            material_limit=float(self.defaults.get("default_material_limit", DEFAULTS["default_material_limit"])),
            overcut=float(self.defaults.get("default_overcut", DEFAULTS["default_overcut"]))
            if kind == "pocket"
            else 0.0,
        )
        if kind in AREA_KINDS:
            op.start = Depth("selection", extreme="max")
            op.end = Depth("selection", extreme="min")
        op.strategy = next(iter(strategies(self.setup.work, kind)), None)  # the first this kind of work offers
        for works, kinds, values in NEW_OPERATIONS:
            if self.setup.work in works and kinds in (None, kind):
                for name, value in values.items():  # ("laser.passes": a setting of the operation's laser group)
                    *group, field = name.split(".")
                    setattr(attrgetter(".".join(group))(op) if group else op, field, value)
        self.setup.groups[gi].operations.append(op)
        self.rebuild((gi, len(self.setup.groups[gi].operations) - 1))
        self.changed.emit()

    def delete(self):
        gi, oi = self.indices()
        if gi is None:
            return
        if oi is None:
            del self.setup.groups[gi]
        else:
            del self.setup.groups[gi].operations[oi]
        self.rebuild((None, None))
        self.changed.emit()

    def move(self, delta):
        gi, oi = self.indices()
        if gi is None:
            return
        seq, i = (self.setup.groups, gi) if oi is None else (self.setup.groups[gi].operations, oi)
        j = i + delta
        if 0 <= j < len(seq):
            seq[i], seq[j] = seq[j], seq[i]
            self.rebuild((j, None) if oi is None else (gi, j))
            self.changed.emit()

    def _selected(self, *_):
        self._loading = True
        op = self.operation()
        self.pick.setCurrentIndex(self.pick.findData("face") if op is not None else 0)
        self._pick_changed()
        self.last_pick = None
        self._refresh_selections()
        self.details.setEnabled(op is not None)
        choices = strategy_choices(self.setup.work, op.kind, self.setup.rotary) if op else ()
        if choices and op.strategy not in [value for _, value in choices]:
            op.strategy = choices[0][1]  # shown in another kind of work than it was made in: that work's first
        self.operation_form.setRowVisible(self.strategy, bool(choices))
        self.strategy.clear()
        for label, value in choices:
            self.strategy.addItem(label, value)
        if op:
            self.name.setText(op.name)
            self.enabled.setChecked(op.enabled)
            self.geom_label.setText(f"{len(op.geometry)} geometry references")
            self.pick_status.setText(
                "Pick part, material or drawn reference boundaries. For an outside pocket, select an inner rim and a "
                "material edge."
            )
            self.cutter.load(op)
            self.area_order.setCurrentIndex(self.area_order.findData(op.area_order))
            self.side.setCurrentIndex(self.side.findData(op.side))
            self.overcut.setValue(op.overcut)
            self.material_limit.setValue(op.material_limit)
            self.strategy.setCurrentIndex(max(0, self.strategy.findData(op.strategy)) if choices else -1)
            # (Contour keeps its own flag, off by default: the saved clearing flag was never its choice.)
            self.stay_down.setChecked(op.stay_down_lines if op.kind == "contour" else op.stay_down)
            self.limit_by_model.setChecked(op.limit_by_model)
            self.follow_surface.setChecked(op.follow_surface)
            self.strategy.setEnabled(bool(choices))
        self.work.show(op)
        self.show_rows(op)
        self._loading = False
        self.selectionChanged.emit()

    def _limit_toggled(self, checked):
        """Limit by the model surface: Follow the surface belongs to it and shows only with it (OPERATION_ROWS)."""
        self._edit()

    def _edit(self, *_):
        if self._loading:
            return
        op = self.operation()
        if not op:
            return
        op.name, op.enabled = self.name.text(), self.enabled.isChecked()
        self.cutter.store(op)
        op.area_order = self.area_order.currentData()
        if op.kind == "profile" and self.side.currentData() is not None:
            op.side = self.side.currentData()
        op.overcut = self.overcut.value()
        op.material_limit = self.material_limit.value()
        if self.strategy.count() and self.strategy.currentData() is not None:
            op.strategy = self.strategy.currentData()
        if op.kind == "contour":
            op.stay_down_lines = self.stay_down.isChecked()
        else:
            op.stay_down = self.stay_down.isChecked()
        if op.kind == "pocket":
            op.limit_by_model = self.limit_by_model.isChecked()
        op.follow_surface = self.follow_surface.isChecked()
        self.work.store(op)
        self.show_rows(op)
        item = self.tree.currentItem()
        item.setText(
            0, f"{KIND_LABELS.get(op.kind, op.kind.title())}: {op.name}" + (" (off)" if not op.enabled else "")
        )
        self.changed.emit()

    def _refresh_selections(self, selected=None):
        op = self.operation()
        current = self.selections.currentItem()
        if selected is None and current is not None:
            selected = current.data(0, Qt.ItemDataRole.UserRole)
        refs = [] if op is None else list(op.geometry) + list(op.height_references)
        if op is not None:
            for depth in (op.start, op.end):
                if depth.source == "geometry" and depth.reference is not None and depth.reference not in refs:
                    refs.append(depth.reference)
        self.selections.blockSignals(True)
        self.selections.clear()
        for ref in refs:
            machining = ref in op.geometry
            label = ref.kind.replace("stock_", "material ") + " " + ", ".join(map(str, ref.indices))
            if ref.kind == "drawing":
                shape = next((s for s in self.setup.reference_shapes if [s.id] == ref.indices), None)
                label = "Reference: " + (shape.name or shape.kind if shape is not None else "missing")
            item = QTreeWidgetItem([label, "Machining" if machining else "Height only"])
            item.setData(0, Qt.ItemDataRole.UserRole, ref)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(1, Qt.CheckState.Checked if machining else Qt.CheckState.Unchecked)
            self.selections.addTopLevelItem(item)
            if ref == selected:
                self.selections.setCurrentItem(item)
        self.selections.resizeColumnToContents(0)
        self.selections.blockSignals(False)
        self.b_remove_ref.setEnabled(self.selections.currentItem() is not None)

    def _selection_purpose_changed(self, item, column):
        op = self.operation()
        if self._loading or op is None or column != 1:
            return
        ref = item.data(0, Qt.ItemDataRole.UserRole)
        if item.checkState(1) == Qt.CheckState.Checked:
            if ref not in op.geometry:
                op.geometry.append(ref)
            if ref in op.height_references:
                op.height_references.remove(ref)
        else:
            if ref in op.geometry:
                op.geometry.remove(ref)
            if ref not in op.height_references:
                op.height_references.append(ref)
        self.selections.blockSignals(True)
        item.setText(1, "Machining" if ref in op.geometry else "Height only")
        self.selections.blockSignals(False)
        self.geom_label.setText(f"{len(op.geometry)} geometry references")
        self.changed.emit()

    def accept_pick(self, result):
        op = self.operation()
        if not op:
            return
        if result is None:
            self.pick_status.setText(
                "Nothing selectable here. Click a visible face or switch to Select edges and click near a rim."
            )
            return
        if "error" in result:
            self.pick_status.setText(result["error"])
            return
        self.last_pick = result
        ref = result["reference"]
        if ref in op.geometry:
            op.geometry.remove(ref)
        elif ref in op.height_references:
            op.height_references.remove(ref)
        else:
            op.geometry.append(ref)
        self._refresh_selections(ref)
        self.geom_label.setText(f"{len(op.geometry)} geometry references")
        self.pick_status.setText(
            f"Picked {ref.kind.replace('stock_', 'material ')}: Z {result['z_min']:.3f} … {result['z_max']:.3f} mm"
        )
        self.changed.emit()

    def use_depth(self, key):
        op = self.operation()
        item = self.selections.currentItem()
        ref = (
            item.data(0, Qt.ItemDataRole.UserRole)
            if item is not None
            else (self.last_pick["reference"] if self.last_pick else None)
        )
        if op and ref is not None:
            source, val, extreme = self.cutter.depth_controls[key]
            setattr(op, key, Depth("geometry", 0, ref, extreme.currentData()))
            self._loading = True
            source.setCurrentIndex(source.findData("geometry"))
            val.setValue(0)
            self._loading = False
            self._refresh_selections(ref)
            self.changed.emit()

    def use_selection_depths(self):
        op = self.operation()
        if op is None or op.kind not in AREA_KINDS:
            return
        op.start, op.end = Depth("selection", extreme="max"), Depth("selection", extreme="min")
        self._loading = True
        self.cutter.load_depths(op)
        self._loading = False
        self.changed.emit()

    def remove_selected_reference(self):
        """Drop the selected row's reference from the operation.

        A reference that still defines Start or End Z is kept (it cannot silently
        change the depth); unlink the depth first.
        """
        op = self.operation()
        item = self.selections.currentItem()
        if op is None or item is None:
            return
        ref = item.data(0, Qt.ItemDataRole.UserRole)
        linked = [
            name for name, d in (("Start", op.start), ("End", op.end)) if d.source == "geometry" and d.reference == ref
        ]
        if linked:
            self.pick_status.setText(
                f"This reference defines {' and '.join(linked)} Z. Choose another depth source first, then remove it."
            )
            return
        if ref in op.geometry:
            op.geometry.remove(ref)
        if ref in op.height_references:
            op.height_references.remove(ref)
        self._refresh_selections()
        self.geom_label.setText(f"{len(op.geometry)} geometry references")
        self.pick_status.setText("Reference removed from this operation.")
        self.changed.emit()

    def clear_geometry(self):
        op = self.operation()
        if op:
            op.geometry.clear()
            self._refresh_selections()
            self.geom_label.setText("No geometry selected")
            self.changed.emit()
