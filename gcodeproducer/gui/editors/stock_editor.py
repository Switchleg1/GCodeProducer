"""CAM stock controls, hosted in the same UI slot as FDM Support."""

from .editors_constants import STOCK_FIELDS, STOCK_SHAPE_CHOICES, STOCK_ROUND_FIELDS, STOCK_INFO, STOCK_ROTARY_INFO
import math
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QVBoxLayout,
    QWidget,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QLabel,
    QComboBox,
)
from gcodeproducer.gui.controls import NumberBox
from .section import Section
from gcodeproducer.core.cam.cam_constants import MATERIALS
from gcodeproducer.gui.editors.cam_tabs_editor import CAMTabsEditor


class StockEditor(QWidget):
    """Two collapsible panes: Material / stock and Holding tabs."""

    changed = pyqtSignal()
    autoRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.stock = None
        self.rotary = ""  # 4-axis work: 'a' or 'b', the axis the stock turns about
        self.fields = {}
        self.labels = {key: label for key, label, *_ in STOCK_FIELDS}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(3)
        self.section = Section("Material / stock", key="model.material_stock")
        outer.addWidget(self.section)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        self.section.body.addLayout(form)
        self.name = QLineEdit()
        self.name.editingFinished.connect(self._edit)
        self.name.textEdited.connect(self._edit)
        form.addRow("Material description", self.name)

        self.category = QComboBox()
        for key, label, _, _ in MATERIALS:
            self.category.addItem(label, key)
        self.category.currentIndexChanged.connect(self._edit)
        form.addRow("Machining material", self.category)
        self.shape = QComboBox()
        for label, key in STOCK_SHAPE_CHOICES:
            self.shape.addItem(label, key)
        self.shape.setToolTip(
            "4-axis work: a rectangular block, or a round bar lying along the turning axis. Either turns "
            "about the middle of its cross-section."
        )
        self.shape.currentIndexChanged.connect(self._edit)
        form.addRow("Shape", self.shape)
        self.form = form
        for key, label, lo, hi, unit in STOCK_FIELDS:
            sb = NumberBox(lo, hi, unit=unit, tracking=False)
            sb.valueChanged.connect(self._edit)
            self.fields[key] = sb
            form.addRow(label, sb)
        self.auto = QPushButton("Auto — fit material to part")
        self.auto.clicked.connect(self.autoRequested)
        form.addRow(self.auto)
        self.info = QLabel(STOCK_INFO)
        self.info.setWordWrap(True)
        form.addRow(self.info)
        self.size_info = QLabel("")
        self.size_info.setWordWrap(True)
        form.addRow(self.size_info)

        self.tabs = CAMTabsEditor()
        outer.addWidget(self.tabs)
        self._layout_rows()

    def set_rotary(self, axis):
        """Show the stock for 4-axis work turning about ``axis`` ('a' or 'b'), or for three-axis work ('')."""
        if axis != self.rotary:
            self.rotary = axis
            self._layout_rows()
            self._summary()
        self.tabs.set_rotary(axis)

    def round_bar(self):
        """The (diameter field, field hidden because it is the diameter too) of a round bar, or None."""
        if self.stock is None or not self.rotary or self.stock.shape != "cylinder":
            return None
        return STOCK_ROUND_FIELDS[self.rotary]

    def _layout_rows(self):
        """Rows and labels for the shape shown: a round bar has one Diameter in place of its two thicknesses."""
        bar = self.round_bar()
        self.form.setRowVisible(self.shape, bool(self.rotary))
        for key, box in self.fields.items():
            self.form.setRowVisible(box, bar is None or key != bar[1])
            self.form.labelForField(box).setText("Diameter" if bar is not None and key == bar[0] else self.labels[key])
        self.info.setText(STOCK_ROTARY_INFO if self.rotary else STOCK_INFO)

    def set_stock(self, stock):
        self.stock = stock
        self.name.setText(stock.material)
        self.category.blockSignals(True)
        self.category.setCurrentIndex(self.category.findData(stock.category))
        self.category.blockSignals(False)
        self.shape.blockSignals(True)
        self.shape.setCurrentIndex(self.shape.findData(stock.shape))
        self.shape.blockSignals(False)
        self._show_sizes()
        self._layout_rows()
        self._summary()

    def _show_sizes(self):
        for key, sb in self.fields.items():
            sb.blockSignals(True)
            sb.setValue(getattr(self.stock, key))
            sb.blockSignals(False)

    def _summary(self):
        s = self.stock
        if s and s.allocated:
            volume = s.width * s.depth * s.height / 1000
            if self.round_bar() is not None:
                volume *= math.pi / 4
            self.size_info.setText(f"{volume:g} cm³ • {volume * s.density:g} g • bottom Z{s.top - s.height:g}")
        else:
            self.size_info.setText("No material allocated — use Auto or enter dimensions.")

    def _edit(self, *_):
        if self.stock is None:
            return
        self.stock.material = self.name.text()
        self.stock.category = self.category.currentData()
        for key, sb in self.fields.items():
            setattr(self.stock, key, sb.value())
        if self.rotary:
            self.stock.shape = self.shape.currentData()
        bar = self.round_bar()
        if bar is not None:
            # A round bar is as thick in Z as across: its middle (the turning axis) stays where it was.
            middle = self.stock.top - self.stock.height / 2
            self.stock.height = getattr(self.stock, bar[0])
            self.stock.top = middle + self.stock.height / 2
            self._show_sizes()
        self._layout_rows()
        self._summary()
        self.changed.emit()
