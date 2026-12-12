"""Model > Infill modifiers (FDM): draw, list and edit the volumes of a model printed with their own infill."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QWidget

from gcodeproducer.core.cam.reference_geometry import plane_point
from gcodeproducer.core.fdm.fdm_constants import INFILL_MODIFIER_SHAPES, INFILL_MODIFIER_SOLID
from gcodeproducer.core.fdm.infill_modifier import InfillModifier, vertical_height
from gcodeproducer.core.fdm.support_block import SupportBlock
from gcodeproducer.gui.controls import NumberBox
from gcodeproducer.gui.controls.labelled import labelled

from .editors_constants import MODIFIER_HINTS, MODIFIER_MIN_SIZE, MODIFIER_MODE
from .section import Section


class InfillModifierEditor(Section):
    """The Infill modifiers pane of the Model dock (FDM), under Support.

    While drawing nothing is selected: Shape and Infill are those of the
    modifiers drawn next. Otherwise they are the selected modifier's.

    *Draw* is a view tool in three clicks: the first corner (or the centre of
    a circle) and the opposite corner (or a rim point) on the drawing plane,
    then the top, found where the mouse passes above the shape. Every number
    of the selected modifier can be typed. The list is the model's own
    (``set_modifiers``), changed in place; ``changed`` says it was.
    """

    changed = pyqtSignal()
    modeRequested = pyqtSignal(str)  # MODIFIER_MODE while drawing, "" when done
    previewChanged = pyqtSignal(object, str)  # line pairs and readout of what a click would make
    shapesChanged = pyqtSignal(object, object)  # line pairs of every modifier, and of the selected one

    def __init__(self, parent=None):
        super().__init__("Infill modifiers", parent=parent, key="model.infill_modifiers")
        self.modifiers: list = []
        self.drawing = False
        self.first = None  # first click (x, y) while drawing
        self.footprint = None  # the box drawn so far (SupportBlock), waiting for its height
        self._loading = False
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        self.body.addLayout(form)
        self.shape = QComboBox()
        for label, key in INFILL_MODIFIER_SHAPES:
            self.shape.addItem(label, key)
        self.shape.setToolTip("The shape drawn next, and the shape of the selected modifier")
        self.shape.currentIndexChanged.connect(self._shape_chosen)
        self.density = NumberBox(
            0,
            INFILL_MODIFIER_SOLID,
            INFILL_MODIFIER_SOLID,
            decimals=0,
            unit="%",
            tracking=False,
            tooltip="Infill inside the volume: 100 % solid, 0 % empty (hollow; walls and the model's own top "
            "and bottom stay), between them sparse infill of the process's pattern at this density.",
        )
        self.density.valueChanged.connect(self._edit)
        shape_row = QHBoxLayout()
        shape_row.addWidget(self.shape, 1)
        shape_row.addWidget(labelled("Infill", self.density), 1)
        form.addRow("Shape", shape_row)
        self.plane = NumberBox(0, 10000, unit="mm", tooltip="Z of the plane the shape is drawn on: its bottom.")
        self.plane.valueChanged.connect(self._cancel_drawing)
        form.addRow("Drawing plane Z", self.plane)
        self.items = QListWidget()
        self.items.setMaximumHeight(90)
        self.items.currentRowChanged.connect(self._selected)
        self.body.addWidget(self.items)
        row = QHBoxLayout()
        self.draw = QPushButton("Draw")
        self.draw.setCheckable(True)
        self.draw.setToolTip("Draw a modifier in the Prepare view (Esc = done)")
        self.draw.toggled.connect(self._toggle)
        row.addWidget(self.draw)
        self.delete = QPushButton("Delete selected")
        self.delete.clicked.connect(self.remove)
        row.addWidget(self.delete)
        self.clear = QPushButton("Clear")
        self.clear.clicked.connect(self.remove_all)
        row.addWidget(self.clear)
        self.body.addLayout(row)
        self.editor = QWidget()
        edit = QFormLayout(self.editor)
        edit.setContentsMargins(0, 0, 0, 0)
        self.fields = {}
        labels = {}
        for title, keys in (
            ("Center", (("x", "X", -10000), ("y", "Y", -10000))),
            ("Size", (("w", "W", MODIFIER_MIN_SIZE), ("d", "D", MODIFIER_MIN_SIZE))),
            ("Z", (("z0", "Bottom", 0), ("h", "Height", MODIFIER_MIN_SIZE))),
        ):
            line = QHBoxLayout()
            for key, label, lo in keys:
                box = NumberBox(lo, 10000, unit="mm", tracking=False)
                box.valueChanged.connect(self._edit)
                self.fields[key] = box
                line.addWidget(labelled(label, box), 1)
            labels[title] = QLabel(title)
            edit.addRow(labels[title], line)
        self.size_label = labels["Size"]
        self.body.addWidget(self.editor)
        self.status = QLabel(MODIFIER_HINTS["idle"])
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self.refresh()

    # -------------------------------------------------------------- state
    def set_modifiers(self, modifiers: list) -> None:
        """Show and edit this model's list (kept, and changed in place)."""
        if modifiers is self.modifiers:
            self.refresh()
            return
        self.end_mode()
        self.modifiers = modifiers
        self.refresh(0 if modifiers else -1)

    def current(self) -> InfillModifier | None:
        row = self.items.currentRow()
        return self.modifiers[row] if 0 <= row < len(self.modifiers) else None

    def refresh(self, row: int | None = None) -> None:
        row = self.items.currentRow() if row is None else row
        self.items.blockSignals(True)
        self.items.clear()
        for k, modifier in enumerate(self.modifiers):
            self.items.addItem(f"{modifier.name or f'Modifier {k + 1}'}: {modifier.summary()}")
        self.items.setCurrentRow(min(row, len(self.modifiers) - 1))
        self.items.blockSignals(False)
        self._selected()

    def _selected(self, *_):
        modifier = self.current()
        self.editor.setEnabled(modifier is not None)
        self.delete.setEnabled(modifier is not None)
        self.clear.setEnabled(bool(self.modifiers))
        self._show()
        if modifier is None:
            return
        self._loading = True
        b = modifier.box
        (cx, cy), (w, d, h) = b.center, b.size
        for key, value in (("x", cx), ("y", cy), ("w", w), ("d", d), ("z0", b.z0), ("h", h)):
            self.fields[key].setValue(value)
        self.shape.setCurrentIndex(self.shape.findData(modifier.shape))
        self.density.setValue(modifier.density)
        self._loading = False
        self._label_size(modifier.shape)

    def _label_size(self, shape):
        circle = shape == "circle"
        self.fields["w"].label.setText("D" if circle else "W")
        self.fields["d"].cell.setVisible(not circle)
        self.size_label.setText("Diameter" if circle else "Size")

    def _show(self):
        current = self.current()
        edges = [m.edges() for m in self.modifiers]
        self.shapesChanged.emit(
            np.vstack(edges) if edges else np.empty((0, 3)), current.edges() if current else np.empty((0, 3))
        )

    # -------------------------------------------------------------- edits
    def _shape_chosen(self, *_):
        self._cancel_drawing()
        self._edit()

    def _edit(self, *_):
        modifier = self.current()
        if self._loading or modifier is None or self.drawing:
            return  # (while drawing, shape and infill are those of the next modifier)
        shape = self.shape.currentData()
        g = {key: box.value() for key, box in self.fields.items()}
        depth = g["w"] if shape == "circle" else g["d"]
        modifier.box.set_geometry(g["x"], g["y"], g["z0"], g["w"], depth, g["h"])
        modifier.shape = shape
        modifier.density = min(INFILL_MODIFIER_SOLID, max(0.0, self.density.value()))
        self.refresh()
        self.changed.emit()

    def remove(self):
        row = self.items.currentRow()
        if 0 <= row < len(self.modifiers):
            del self.modifiers[row]
            self.refresh(min(row, len(self.modifiers) - 1))
            self.changed.emit()

    def remove_all(self):
        if self.modifiers:
            self.modifiers.clear()
            self.refresh(-1)
            self.changed.emit()

    # -------------------------------------------------------------- drawing
    def _toggle(self, on):
        if self._loading:
            return
        if on:
            self.start()
        elif self.drawing:
            self.cancel()

    def start(self):
        self.end_mode()
        self.drawing = True
        self.items.setCurrentRow(-1)  # what is chosen now is for the new modifiers, not the selected one
        self._set_checked(True)
        self._ask()
        self.modeRequested.emit(MODIFIER_MODE)

    def end_mode(self):
        """Stop drawing without asking the view (the caller has already left the tool)."""
        if self.drawing:
            self.status.setText(MODIFIER_HINTS["idle"])
        self.drawing = False
        self.first = self.footprint = None
        self._set_checked(False)
        self.previewChanged.emit((), "")

    def cancel(self):
        self.end_mode()
        self.modeRequested.emit("")

    def _cancel_drawing(self, *_):
        if self.drawing:
            self.first = self.footprint = None
            self._ask()

    def _set_checked(self, on):
        self._loading = True
        self.draw.setChecked(on)
        self._loading = False

    def _ask(self):
        shape = self.shape.currentData()
        step = (
            MODIFIER_HINTS["height"]
            if self.footprint is not None
            else MODIFIER_HINTS["second" if self.first is not None else "first"][shape]
            + f" at Z{self.plane.value():g}."
        )
        self.status.setText(f"{step} {MODIFIER_HINTS['leave']}")

    def _footprint(self, point) -> SupportBlock | None:
        """The box the first click and ``point`` make on the drawing plane, or None when it has no area."""
        (x0, y0), (x1, y1), z = self.first, point[:2], self.plane.value()
        if self.shape.currentData() == "circle":
            r = float(np.hypot(x1 - x0, y1 - y0))
            x0, y0, x1, y1 = x0 - r, y0 - r, x0 + r, y0 + r
        if min(abs(x1 - x0), abs(y1 - y0)) < MODIFIER_MIN_SIZE:
            return None
        return SupportBlock(x0, y0, z, x1, y1, z + MODIFIER_MIN_SIZE)

    def _raised(self, origin, direction) -> InfillModifier | None:
        (cx, cy), box = self.footprint.center, self.footprint
        top = vertical_height(origin, direction, cx, cy)
        if top is None:
            return None
        height = max(MODIFIER_MIN_SIZE, top - box.z0)
        raised = SupportBlock(box.x0, box.y0, box.z0, box.x1, box.y1, box.z0 + height)
        return InfillModifier(raised, self.shape.currentData(), self.density.value())

    def preview(self, origin, direction):
        """(modifier a click here would make or its footprint so far, or None; readout)."""
        if not self.drawing:
            return None, ""
        if self.footprint is not None:
            modifier = self._raised(origin, direction)
            if modifier is None:
                return None, ""
            return modifier, f"Top Z{modifier.box.z1:.3f} \u2022 Height {modifier.box.size[2]:.3f} mm"
        point = plane_point(origin, direction, self.plane.value())
        if point is None:
            return None, ""
        if self.first is None:
            return None, f"X{point[0]:.3f} Y{point[1]:.3f} Z{self.plane.value():g}"
        box = self._footprint(point)
        if box is None:
            return None, "(too small)"
        w, d, _ = box.size
        size = f"Diameter {w:.3f} mm" if self.shape.currentData() == "circle" else f"{w:.3f} \u00d7 {d:.3f} mm"
        return InfillModifier(box, self.shape.currentData(), self.density.value()), size

    def hover_ray(self, origin, direction):
        """Show what a click at this ray would make."""
        modifier, readout = self.preview(origin, direction)
        self.previewChanged.emit(modifier.edges() if modifier is not None else (), readout)

    def accept_ray(self, origin, direction):
        """A click in the view while drawing: the next of the three points."""
        if not self.drawing:
            return
        if self.footprint is not None:
            modifier = self._raised(origin, direction)
            if modifier is None:
                return
            modifier.name = f"Modifier {len(self.modifiers) + 1}"
            self.modifiers.append(modifier)
            self.first = self.footprint = None
            self.previewChanged.emit((), "")
            self.refresh(-1)
            self.status.setText(f"{modifier.summary()}. Draw another, or Esc to finish.")
            self.changed.emit()
            return
        point = plane_point(origin, direction, self.plane.value())
        if point is None:
            self.status.setText(MODIFIER_HINTS["edge_on"])
            return
        if self.first is None:
            self.first = (float(point[0]), float(point[1]))
        else:
            self.footprint = self._footprint(point)
            if self.footprint is None:
                self.status.setText("Too small: click further from the first point.")
                return
        self._ask()
