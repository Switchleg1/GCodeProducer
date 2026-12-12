"""WindowDocks — builds the main window: the central views, the docks and their panes, the toolbar and the menus."""

from __future__ import annotations

from .application_constants import (
    SCALE_RANGE,
    SHOW_OPTIONS,
    ROTATION_BUTTONS,
    ACTION_BUTTON_HEIGHT,
    ACTION_BUTTON_STRETCH,
)
from gcodeproducer.gui.application.application_constants import (
    WORKFLOW_CHOICES,
    SIDE_CHOICES,
    FLIP_CHOICES,
    ROTARY_AXIS_CHOICES,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction, QActionGroup, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from gcodeproducer import __version__
from gcodeproducer.core.cam.cam_setup import CAMSetup
from gcodeproducer.gui.editors.section import Section
from gcodeproducer.gui.messages.messages_panel import MessagesPanel
from gcodeproducer.gui.rendering.model_viewer import ModelViewer
from gcodeproducer.gui.editors.process_editor import ProcessEditor
from gcodeproducer.gui.rendering.rendering_constants import CAMERA_VIEW_KEYS, CAMERA_VIEWS, COLOR_BY, COLOR_MODES
from gcodeproducer.gui.rendering.gcode_viewer import GCodeViewer
from gcodeproducer.gui.inspection.gcode_text_panel import GCodeTextPanel
from gcodeproducer.gui.editors.widgets import small_button
from gcodeproducer.gui.controls import FittedStack, NumberBox, labelled
from gcodeproducer.gui.inspection.playback_bar import PlaybackBar
from gcodeproducer.gui.editors.stock_editor import StockEditor
from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor
from gcodeproducer.gui.editors.infill_modifier_editor import InfillModifierEditor
from gcodeproducer.gui.editors.cam_editor import CAMEditor


class WindowDocks:
    """Builds the main window: the central views, the docks and their panes, the toolbar and the menus.

    Owned by the main window (``window.docks``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window

    # UI construction
    def _build_central(self):
        # ---- mode switch (shared actions: toolbar, View menu, Ctrl+1 / Ctrl+2)
        self.w.act_prepare = QAction("Prepare", self.w)
        self.w.act_prepare.setToolTip("Place the model: position, rotation, scale, support (Ctrl+1)")
        self.w.act_prepare.setShortcut(QKeySequence("Ctrl+1"))
        self.w.act_preview = QAction("Preview", self.w)
        self.w.act_preview.setToolTip("The sliced tool path (Ctrl+2)")
        self.w.act_preview.setShortcut(QKeySequence("Ctrl+2"))
        grp = QActionGroup(self.w)
        for a, mode in ((self.w.act_prepare, "prepare"), (self.w.act_preview, "preview")):
            a.setCheckable(True)
            grp.addAction(a)
            a.triggered.connect(lambda _=False, m=mode: self.w.set_mode(m))
        self.w.act_prepare.setChecked(True)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(0)
        for a in (self.w.act_prepare, self.w.act_preview):
            b = QToolButton()
            b.setDefaultAction(a)
            b.setObjectName("modeButton")
            b.setMinimumWidth(110)
            bar.addWidget(b)
        bar.addSpacing(12)
        self.w.stale_lbl = QLabel("")
        self.w.stale_lbl.setStyleSheet("color:#e0a030;")
        bar.addWidget(self.w.stale_lbl)
        bar.addStretch(1)

        # ---- prepare page: build plate + model
        self.w.model_viewer = ModelViewer(self.w.camera)
        self.w.state.changed.connect(self.w.inspection._on_view_state)
        self.w.model_viewer.glError.connect(lambda m: self.w.notify("opengl", "error", "OpenGL", m))
        self.w.model_viewer.moved.connect(self.w.placing._on_model_dragged)
        self.w.model_viewer.modelPicked.connect(self.w.plate._select_plate_model)
        self.w.model_viewer.moveFinished.connect(self.w.placing._save_placement)
        self.w.model_viewer.stockDragged.connect(self.w.picking._on_stock_dragged)
        self.w.model_viewer.stockReleased.connect(self.w.picking._on_stock_released)
        self.w.model_viewer.faceClicked.connect(self.w.placing._on_face_clicked)
        self.w.model_viewer.facePickRequested.connect(self.w.placing._pick_placement_face)
        self.w.model_viewer.blockPressed.connect(self.w.supports._on_block_pressed)
        self.w.model_viewer.blockDragged.connect(self.w.supports._on_block_dragged)
        self.w.model_viewer.blockReleased.connect(self.w.supports._on_block_released)
        self.w.model_viewer.blockDeleteRequested.connect(self.w.supports.remove_block)
        self.w.model_viewer.placeBlockClicked.connect(self.w.supports._on_place_block_click)
        self.w.model_viewer.placeBlockHovered.connect(self.w.supports._on_place_block_hover)
        self.w.model_viewer.placeModeExited.connect(self.w.supports._end_block_tools)

        # ---- preview page: sliced tool path
        self.w.viewer = GCodeViewer(self.w.camera, self.w.state, "")
        self.w.viewer.set_tool_style(self.w.preferences)
        self.w.model_viewer.block_preview.set_colors(self.w.preferences)
        self.w.viewer.glError.connect(lambda m: self.w.notify("opengl", "error", "OpenGL", m))
        self.w.viewer.lineSelected.connect(self.w.inspection._on_viewer_pick)

        self.w.layer_slider = QSlider(Qt.Orientation.Vertical)
        self.w.layer_slider.setRange(0, 0)
        self.w.layer_slider.setToolTip("Top visible layer (PgUp / PgDn)")
        self.w.layer_slider.valueChanged.connect(self.w.inspection._on_layer_slider)
        self.w.layer_lbl = QLabel("-")
        self.w.layer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.w.layer_lbl.setFixedWidth(84)  # fixed: the view area must not change width
        lv = QVBoxLayout()
        lv.addWidget(self.w.layer_lbl)
        lv.addWidget(self.w.layer_slider, 1, Qt.AlignmentFlag.AlignHCenter)

        # Preview playback (shared by FDM and CAM): cursor, layer range, transport

        self.w.playback = PlaybackBar()
        self.w.playback.cursorChanged.connect(self.w.inspection._on_cursor)
        self.w.playback.headChanged.connect(self.w.inspection._on_head)
        self.w.playback.layersChanged.connect(self.w.inspection._on_layers)
        self.w.line_slider = self.w.playback.layer_line_slider  # position within the top layer
        self.w.single_layer = self.w.playback.single_layer
        self.w.lbl_in_layer = self.w.playback.lbl_in_layer
        bottom = QHBoxLayout()
        bottom.addWidget(self.w.playback)

        # both views share one area (and one camera): the layer controls sit outside
        # it, so Prepare and Preview have exactly the same size and framing; the
        # controls are disabled in Prepare
        self.w.stack = QStackedWidget()
        self.w.stack.addWidget(self.w.model_viewer)
        self.w.stack.addWidget(self.w.viewer)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(self.w.stack, 1)
        top.addLayout(lv)

        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(4, 4, 4, 4)
        v.addLayout(bar)
        v.addLayout(top, 1)
        v.addLayout(bottom)
        self.w.setCentralWidget(central)

    def _dock(self, title, widget, area, name):
        d = QDockWidget(title, self.w)
        d.setObjectName(name)
        d.setWidget(widget)
        self.w.addDockWidget(area, d)
        return d

    def _build_docks(self):
        # ------------------------------------------- model dock (setup, placement, support)
        mw = QWidget()
        pl = QVBoxLayout(mw)

        setup = Section("Setup", key="model.setup")
        self.w.setup_form = QFormLayout()
        self.w.setup_form.setContentsMargins(0, 0, 0, 0)
        setup.body.addLayout(self.w.setup_form)
        self.w.cb_workflow = QComboBox()
        for label, choice in WORKFLOW_CHOICES:
            self.w.cb_workflow.addItem(label, choice)
        self.w.cb_workflow.currentIndexChanged.connect(self.w._on_workflow)
        self.w.setup_form.addRow("Workflow", self.w.cb_workflow)
        # Two-sided machining: which side is shown, planned and exported, and how the stock is turned.
        self.w.cb_side = QComboBox()
        for label, side in SIDE_CHOICES:
            self.w.cb_side.addItem(label, side)
        self.w.cb_side.setToolTip(
            "Two-sided machining: the side shown, planned, sliced and exported. Each side has its "
            "own tool groups and operations; the stock, holding tabs and reference shapes are "
            "shared. Side B shows the model as it lies once the stock is turned over."
        )
        self.w.cb_side.currentIndexChanged.connect(self.w.plate._on_side)
        self.w.setup_form.addRow("Side", self.w.cb_side)
        self.w.cb_flip = QComboBox()
        for label, axis in FLIP_CHOICES:
            self.w.cb_flip.addItem(label, axis)
        self.w.cb_flip.setToolTip(
            "How the stock is turned over for Side B. It goes back in the same place on the table, "
            "its old top face on the bed, turned about this axis through its centre."
        )
        self.w.cb_flip.currentIndexChanged.connect(self.w.plate._on_side)
        self.w.setup_form.addRow("Turn the stock about", self.w.cb_flip)
        # 4-axis work: which axis the stock turns about.
        self.w.cb_rotary = QComboBox()
        for label, axis in ROTARY_AXIS_CHOICES:
            self.w.cb_rotary.addItem(label, axis)
        self.w.cb_rotary.setToolTip(
            "4-axis work: the axis the stock turns about, and the word written for it in the program. The "
            "axis runs through the middle of the stock, along X (A) or along Y (B), and is marked by a "
            "circle on each end of the stock."
        )
        self.w.cb_rotary.currentIndexChanged.connect(self.w.plate._on_rotary)
        self.w.setup_form.addRow("Turning axis", self.w.cb_rotary)
        self.w.cb_machine = QComboBox()
        self.w.cb_machine.currentIndexChanged.connect(self.w._on_machine)
        self.w.setup_form.addRow("Machine", self._with_edit(self.w.cb_machine, "machine"))
        self.w.cons_rows: dict = {}  # kind -> (label, row widget, combo)
        for kind in ("material", "nozzle", "tool"):
            cb = QComboBox()
            cb.currentIndexChanged.connect(lambda _i: (self.w._save_selection(), self.w.slicing._set_stale()))
            row = self._with_edit(cb, kind)
            lab = QLabel(kind.capitalize())
            self.w.setup_form.addRow(lab, row)
            self.w.cons_rows[kind] = (lab, row, cb)
        pl.addWidget(setup)

        pl.addWidget(self._build_model_box())
        self._build_model_slots(mw, pl)
        pl, pw = self._build_process_dock()
        self._build_cam_editors(pl, pw)
        self._build_view_dock()
        self._build_text_docks()

    def _build_model_slots(self, mw, pl):
        # A single movable slot: FDM support / CAM material always stay together.
        self.w.model_options = FittedStack()
        self.w.model_options.addWidget(self._build_support_box())

        self.w.stock_editor = StockEditor()
        self.w.stock_editor.changed.connect(self.w.picking._stock_changed)
        self.w.stock_editor.autoRequested.connect(self.w.picking._auto_stock)
        self.w.model_options.addWidget(self.w.stock_editor)
        self.w.model_options.currentChanged.connect(self._fit_model_options)
        pl.addWidget(self.w.model_options)
        self.w.modifier_editor = InfillModifierEditor()  # FDM: under Support
        self.w.modifier_editor.modeRequested.connect(self.w.picking._modifier_mode)
        self.w.modifier_editor.changed.connect(self.w.picking._modifiers_changed)
        self.w.modifier_editor.previewChanged.connect(self.w.model_viewer.set_reference_preview)
        self.w.modifier_editor.shapesChanged.connect(self.w.model_viewer.set_modifiers)
        pl.addWidget(self.w.modifier_editor)
        # CAM construction geometry: model-owned, below the support / material panes.

        self.w.reference_editor = ReferenceGeometryEditor(CAMSetup())
        self.w.reference_editor.confirm = lambda _parent, text: self.w.notify(
            "delete_reference",
            "warning",
            "Delete reference geometry",
            text,
            question=True,
            record=False,
            default_no=True,
        )
        pl.addWidget(self.w.reference_editor)
        pl.addStretch(1)
        pl.setSpacing(3)
        msc = QScrollArea()
        msc.setWidgetResizable(True)
        msc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        msc.setWidget(mw)
        self.w.dock_prepare = self._dock("Model", msc, Qt.DockWidgetArea.LeftDockWidgetArea, "dock_model")

    def _build_process_dock(self):
        # ------------------------------------------------- process dock (settings + slice)
        pw = QWidget()
        pl = QVBoxLayout(pw)
        proc = Section("Process", key="process.preset")
        self.w.fdm_process_box = proc
        prl = proc.body
        r1 = QHBoxLayout()
        self.w.cb_process = QComboBox()
        self.w.cb_process.setToolTip("Saved workflow options (layer height, walls, infill, adhesion\u2026)")
        self.w.cb_process.currentIndexChanged.connect(self.w.presets._on_process_combo)
        r1.addWidget(self.w.cb_process, 1)
        self.w.lbl_dirty = QLabel("")
        self.w.lbl_dirty.setStyleSheet("color:#e0a030;font-weight:bold;")
        self.w.lbl_dirty.setToolTip("Unsaved changes")
        r1.addWidget(self.w.lbl_dirty)
        prl.addLayout(r1)
        r2 = QHBoxLayout()
        self.w.b_psave = QPushButton("Save")
        self.w.b_psave.setToolTip("Save changes to the selected process")
        self.w.b_psave.clicked.connect(lambda: self.w.presets.process_save())
        b_psaveas = QPushButton("Save as\u2026")
        b_psaveas.clicked.connect(lambda: self.w.presets.process_save_as())
        self.w.b_prevert = QPushButton("Revert")
        self.w.b_prevert.setToolTip("Discard unsaved changes")
        self.w.b_prevert.clicked.connect(self.w.presets.process_revert)
        more = QToolButton()
        more.setText("More \u25be")
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        mm = QMenu(more)
        mm.addAction("Import process\u2026", self.w.presets.process_import)
        mm.addAction("Export process\u2026", self.w.presets.process_export)
        mm.addSeparator()
        mm.addAction("Rename\u2026", self.w.presets.process_rename)
        mm.addAction("Delete", self.w.presets.process_delete)
        mm.addSeparator()
        mm.addAction("Edit pipeline stages\u2026", self.w.presets.edit_pipeline)
        more.setMenu(mm)
        for b in (self.w.b_psave, b_psaveas, self.w.b_prevert):
            r2.addWidget(b)
        r2.addWidget(more)
        prl.addLayout(r2)
        self.w.process_editor = ProcessEditor()
        self.w.process_editor.changed.connect(self.w.presets._mark_dirty)
        self.w.process_editor.changed.connect(self.w.presets._show_process_overrides)
        self.w.process_editor.seamTargetChanged.connect(self.w.presets._show_seam_target)
        self.w.process_editor.seamPickRequested.connect(self.w.presets._pick_seam_target)
        self.w.model_viewer.seamPicked.connect(self.w.process_editor.set_seam_target)
        prl.addWidget(self.w.process_editor, 1)
        pl.addWidget(proc, 1)
        return pl, pw

    def _build_cam_editors(self, pl, pw):
        self.w.cam_editor = CAMEditor()
        self.w.cam_editor.defaults = self.w.preferences
        self.w.stock_editor.set_stock(self.w.cam_editor.setup.stock)
        self.w.stock_editor.tabs.set_setup(self.w.cam_editor.setup)
        self.w.stock_editor.tabs.changed.connect(self.w.picking._cam_changed)
        self.w.stock_editor.tabs.modeRequested.connect(self.w.picking._cam_pick_mode)
        self.w.cam_editor.setVisible(False)
        self.w.cam_editor.changed.connect(self.w.picking._cam_changed)
        self.w.cam_editor.selectionChanged.connect(self.w.picking._cam_highlight)
        self.w.cam_editor.pickModeChanged.connect(self.w.picking._cam_pick_mode)
        refs = self.w.reference_editor
        refs.set_setup(self.w.cam_editor.setup)
        refs.anchorChanged.connect(self.w.model_viewer.set_reference_anchor)
        refs.previewChanged.connect(self.w.model_viewer.set_reference_preview)
        self.w.model_viewer.camHovered.connect(self.w.picking._hovered)
        refs.modeRequested.connect(self.w.picking._cam_pick_mode)
        # Ignore picks computed from an older outline list (especially deleted/moved shapes).
        refs.changed.connect(lambda: setattr(self.w, "_cam_pick_task", None))
        refs.changed.connect(self.w.picking._cam_changed)
        refs.selectionChanged.connect(self.w.picking._cam_highlight)  # show the shape being edited
        self.w.model_viewer.camPickRequested.connect(self.w.picking._cam_pick)
        self.w.model_viewer.camSelectionExited.connect(self.w.picking._cam_selection_exited)
        self.w.cam_scroll = QScrollArea()
        self.w.cam_scroll.setWidgetResizable(True)
        self.w.cam_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # fit the dock width
        self.w.cam_scroll.setWidget(self.w.cam_editor)
        self.w.cam_scroll.setVisible(False)
        pl.addWidget(self.w.cam_scroll, 1)

        self.w.slice_btn = QPushButton("\u25b6  Slice")
        self.w.slice_btn.setStyleSheet("font-weight:bold;")
        self.w.slice_btn.clicked.connect(self.w.slicing.run_slice)
        self.w.save_btn = QPushButton("Save G-code\u2026")
        self.w.save_btn.clicked.connect(self.w.slicing.save_gcode)
        rb = QHBoxLayout()
        for button, stretch in (
            (self.w.slice_btn, ACTION_BUTTON_STRETCH[0]),
            (self.w.save_btn, ACTION_BUTTON_STRETCH[1]),
        ):
            button.setFixedHeight(ACTION_BUTTON_HEIGHT)  # the same height, 70 / 30 width
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            rb.addWidget(button, stretch)
        pl.addLayout(rb)
        self.w.dock_process = self._dock("Process", pw, Qt.DockWidgetArea.LeftDockWidgetArea, "dock_process")
        self.w.splitDockWidget(self.w.dock_prepare, self.w.dock_process, Qt.Orientation.Vertical)

    def _build_view_dock(self):
        # ------------------------------------------------------- view dock
        vw = QWidget()
        vl = QVBoxLayout(vw)
        form = QFormLayout()
        self.w.color_combo = QComboBox()
        for k, lab in COLOR_MODES:
            if k in COLOR_BY:
                self.w.color_combo.addItem(lab, k)
        self.w.color_combo.currentIndexChanged.connect(self.w.inspection._on_color_mode)
        form.addRow("Color by", self.w.color_combo)
        vl.addLayout(form)
        self.w.legend = QLabel("")
        self.w.legend.setWordWrap(True)
        self.w.legend.setStyleSheet("color:#9aa;")
        vl.addWidget(self.w.legend)
        show = Section("Show", key="view.show")
        sg = show.body
        for attr, lab, what in SHOW_OPTIONS:
            cb = QCheckBox(lab)
            cb.setChecked(getattr(self.w.state, attr))
            cb.toggled.connect(lambda val, a=attr, w=what: self.w.state.set(w, **{a: val}))
            sg.addWidget(cb)
            if attr == "show_material":
                self.w.show_material_cb = cb
        self.w.material_output = QComboBox()
        self.w.material_output.addItem("No calculated material output")
        self.w.material_output.setEnabled(False)
        self.w.material_output.currentIndexChanged.connect(self.w.inspection._on_material_output)
        sg.addWidget(QLabel("Calculated operation output"))
        sg.addWidget(self.w.material_output)
        vl.addWidget(show)
        fbox = Section("Features (click to toggle)", key="view.features")
        fl = fbox.body
        self.w.feature_list = QListWidget()
        self.w.feature_list.itemChanged.connect(self.w.inspection._on_feature_toggled)
        fl.addWidget(self.w.feature_list)
        vl.addWidget(fbox, 1)
        cam = Section("Camera", key="view.camera")
        cl = cam.body
        self.w.ortho_cb = QCheckBox("Orthographic")
        self.w.ortho_cb.toggled.connect(self.w.inspection._on_ortho)
        cl.addWidget(self.w.ortho_cb)
        ch = QHBoxLayout()
        for name in CAMERA_VIEW_KEYS:
            b = QPushButton(name.capitalize())
            b.clicked.connect(lambda _=False, n=name: self.w.camera.set_view(n))
            ch.addWidget(b)
        bf = QPushButton("Fit")
        bf.clicked.connect(self.w.fit_view)
        ch.addWidget(bf)
        cl.addLayout(ch)
        vl.addWidget(cam)
        self.w.dock_view = self._dock("View", vw, Qt.DockWidgetArea.RightDockWidgetArea, "dock_view")

    def _build_text_docks(self):
        # --------------------------------------- g-code / statistics / log
        self.w.text_panel = GCodeTextPanel()
        self.w.text_panel.lineClicked.connect(self.w.inspection._on_text_click)
        self.w.text_panel.lineActivated.connect(self.w.inspection._on_text_activate)
        self.w.dock_text = self._dock("G-code", self.w.text_panel, Qt.DockWidgetArea.RightDockWidgetArea, "dock_text")
        self.w.info_table = QTableWidget(0, 2)
        self.w.info_table.setHorizontalHeaderLabels(["", "Value"])
        self.w.info_table.verticalHeader().setVisible(False)
        self.w.info_table.horizontalHeader().setStretchLastSection(True)
        self.w.dock_info = self._dock(
            "Statistics", self.w.info_table, Qt.DockWidgetArea.RightDockWidgetArea, "dock_info"
        )
        self.w.log_view = QPlainTextEdit()
        self.w.log_view.setReadOnly(True)
        self.w.log_view.setMaximumBlockCount(5000)
        self.w.dock_log = self._dock("Log", self.w.log_view, Qt.DockWidgetArea.RightDockWidgetArea, "dock_log")
        self.w.tabifyDockWidget(self.w.dock_text, self.w.dock_info)
        self.w.tabifyDockWidget(self.w.dock_info, self.w.dock_log)
        self.w.dock_text.raise_()
        self.w.messages = MessagesPanel()
        self.w.dock_messages = self._dock(
            "Messages", self.w.messages, Qt.DockWidgetArea.BottomDockWidgetArea, "dock_messages"
        )
        self.w.messages.summaryChanged.connect(
            lambda text: self.w.dock_messages.setWindowTitle(
                "Messages" + ("" if text == "No messages" else f" \u2014 {text}")
            )
        )

    def _fit_model_options(self, index=None):
        """The shared Support / Material slot sizes to the visible page only (FittedStack), and the page to its own
        rows: never taller, so the dock's spare height goes below it rather than between its rows."""
        for i in range(self.w.model_options.count()):
            page = self.w.model_options.widget(i)
            policy = (
                QSizePolicy.Policy.Maximum if i == self.w.model_options.currentIndex() else QSizePolicy.Policy.Ignored
            )
            page.setSizePolicy(QSizePolicy.Policy.Preferred, policy)
        self.w.model_options.adjustSize()

    def _build_model_box(self) -> QWidget:
        """Model: file, placement (position / rotation / scale) and support."""
        model = Section("Model", key="model.placement")
        ml = model.body
        self.w.model_list = QListWidget()
        self.w.model_list.setMaximumHeight(120)
        self.w.model_list.setToolTip("Select a model to edit its placement and supports")
        self.w.model_list.currentRowChanged.connect(self.w.plate._select_plate_model)
        ml.addWidget(self.w.model_list)
        actions = QHBoxLayout()
        self.w.add_model_button = QPushButton("Add…")
        self.w.delete_model_button = QPushButton("Delete")
        self.w.copy_model_button = QPushButton("Copy")
        for button, callback in (
            (self.w.add_model_button, self.w.plate.import_dialog),
            (self.w.delete_model_button, self.w.plate.delete_plate_model),
            (self.w.copy_model_button, self.w.plate.copy_plate_model),
        ):
            button.clicked.connect(callback)
            button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            actions.addWidget(button, 1)
        ml.addLayout(actions)
        self.w.copy_model_shortcut = QShortcut(QKeySequence("Ctrl+D"), self.w)
        self.w.copy_model_shortcut.activated.connect(self.w.plate.copy_plate_model)
        self.w.plate._refresh_model_list()
        button, g, spin = self._build_placement_grid()
        return self._build_rotation_rows(button, g, ml, model, spin)

    def _build_placement_grid(self):
        self.w.place_box = QWidget()
        g = QGridLayout(self.w.place_box)
        g.setContentsMargins(0, 2, 0, 0)
        g.setHorizontalSpacing(4)
        g.setVerticalSpacing(3)

        def spin(lo, hi, dec, unit, step=1.0, axis=None):
            sb = NumberBox(lo, hi, decimals=dec, unit=unit, step=step, tracking=False)
            sb.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            if axis is not None:
                labelled(axis, sb)  # the axis beside the box, not text in it
            return sb

        # 4 columns: label | three equal fields; buttons get their own rows so a narrow
        # dock never clips them
        for c in (1, 2, 3):
            g.setColumnStretch(c, 1)

        def button(text, tip, slot, checkable=False):
            bt = QPushButton(text)
            bt.setToolTip(tip)
            bt.setCheckable(checkable)
            (bt.toggled if checkable else bt.clicked).connect(slot)
            bt.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            return bt

        # position: X / Y = centre on the bed, Z = height of the lowest point above the bed
        g.addWidget(QLabel("Position"), 0, 0)
        self.w.sp_x = spin(-5000, 5000, 2, "mm", axis="X")
        self.w.sp_y = spin(-5000, 5000, 2, "mm", axis="Y")
        self.w.sp_z = spin(0, 5000, 2, "mm", axis="Z")
        for c, (sb, a, tip) in enumerate(
            (
                (self.w.sp_x, "X", "Model centre X (mm)"),
                (self.w.sp_y, "Y", "Model centre Y (mm)"),
                (
                    self.w.sp_z,
                    "Z",
                    "Height of the model's lowest point above the bed "
                    "(mm); above 0 the model floats and needs support "
                    "underneath",
                ),
            ),
            start=1,
        ):
            sb.setToolTip(tip)
            sb.setMinimumWidth(50)
            g.addWidget(sb.cell, 0, c)
        return button, g, spin

    def _build_rotation_rows(self, button, g, ml, model, spin):
        # rotation: value + rotate -90 / +90 about the world axis
        self.w.sp_rot = {}
        for r, axis in enumerate(("x", "y", "z"), start=1):
            g.addWidget(QLabel(f"Rotate {axis.upper()}"), r, 0)
            sb = spin(-360, 360, 1, "\u00b0", 5.0)
            sb.setWrapping(True)
            self.w.sp_rot[axis] = sb
            g.addWidget(sb, r, 1)
            for c, d in ROTATION_BUTTONS:
                arrow = "\u21ba" if d < 0 else "\u21bb"
                g.addWidget(
                    button(
                        f"{arrow} 90\u00b0",
                        f"Rotate {d:+d}\u00b0 about the {axis.upper()} axis",
                        lambda _=False, a=axis, dd=d: self.w.placing.rotate_model(a, dd),
                    ),
                    r,
                    c,
                )
        # scale
        # scale: one value for the whole model while locked, else one for each of the model's own axes
        g.addWidget(QLabel("Scale"), 4, 0)
        self.w.sp_scale = spin(*SCALE_RANGE, 1, "%", 5.0, axis="X")
        self.w.sp_scale_y = spin(*SCALE_RANGE, 1, "%", 5.0, axis="Y")
        self.w.sp_scale_z = spin(*SCALE_RANGE, 1, "%", 5.0, axis="Z")
        for c, (axis, sb) in enumerate(
            (("x", self.w.sp_scale), ("y", self.w.sp_scale_y), ("z", self.w.sp_scale_z)), start=1
        ):
            sb.setToolTip(
                f"Scale along the model's own {axis.upper()} axis (as it was drawn, before it is rotated). "
                "With Lock scale checked all three change together."
            )
            sb.valueChanged.connect(lambda value, axis=axis: self.w.placing._on_scale_spin(axis, value))
            g.addWidget(sb.cell, 4, c)
        self.w.cb_scale_lock = QCheckBox("Lock scale")
        self.w.cb_scale_lock.setChecked(True)
        self.w.cb_scale_lock.setToolTip(
            "Checked: one scale for the whole model. Unchecked: X, Y and Z are scaled separately, along the "
            "model's own axes, so turning the model afterwards does not change its shape."
        )
        self.w.cb_scale_lock.toggled.connect(self.w.placing._on_scale_lock)
        g.addWidget(self.w.cb_scale_lock, 5, 1)
        self.w.lbl_size = QLabel("")
        self.w.lbl_size.setStyleSheet("color:#9aa;")
        g.addWidget(self.w.lbl_size, 5, 2, 1, 2)
        # where the model stands: on the bed, in the material, its top at Z0 (or down on the bed)
        g.addWidget(button("Center on bed", "Centre the model on the bed (X / Y)", self.w.placing.center_model), 6, 1)
        self.w.b_center_material = button(
            "Center in material",
            "Centre the model in the CAM material (X / Y); needs material with a size (CAM setup: Stock)",
            self.w.placing.center_in_material,
        )
        g.addWidget(self.w.b_center_material, 6, 2)
        self.w.b_drop = button("Drop to bed", "Put the model back on the bed (Z = 0)", self.w.placing.drop_model)
        g.addWidget(self.w.b_drop, 6, 3)
        # orientation helpers
        g.addWidget(button("Lay flat", "Rest the largest flat face on the bed", self.w.placing.lay_flat), 7, 1)
        self.w.b_face = button(
            "Place on face",
            "Ctrl+L, then click a face: down on the FDM bed / up at the CAM surface",
            self.w.placing._on_place_on_face,
            checkable=True,
        )
        g.addWidget(self.w.b_face, 7, 2)
        g.addWidget(
            button("Reset", "Reset rotation, scale and Z and centre the model", self.w.placing.reset_placement), 7, 3
        )
        fields = (
            (self.w.sp_x, "x"),
            (self.w.sp_y, "y"),
            (self.w.sp_z, "z"),
            *((spinbox, "r" + axis) for axis, spinbox in self.w.sp_rot.items()),
        )
        for spinbox, field in fields:
            spinbox.valueChanged.connect(lambda value, field=field: self.w.placing._on_placement_spin(field, value))
        ml.addWidget(self.w.place_box)

        self.w.place_box.setEnabled(False)
        return model

    def _build_support_box(self) -> QWidget:
        """Support: mode + overhang angle (process settings) and the manual support blocks."""
        box = Section("Support", key="model.support")
        self.w.support_box = box
        v = box.body
        row = QHBoxLayout()
        self.w.cb_support = QComboBox()
        self.w.cb_support.addItem("None", "none")
        self.w.cb_support.addItem("Touching build plate", "buildplate")
        self.w.cb_support.addItem("Everywhere", "everywhere")
        self.w.cb_support.addItem("Manual blocks", "blocks")
        self.w.cb_support.setToolTip(
            "Process setting (Support section). Manual blocks: support only inside the support blocks below"
        )
        self.w.cb_support.currentIndexChanged.connect(self.w.supports._on_support_combo)
        row.addWidget(self.w.cb_support, 1)
        self.w.sp_overhang = NumberBox(
            0,
            89,
            decimals=0,
            unit="\u00b0",
            tracking=False,
            tooltip="Overhang angle (from vertical) that needs support",
        )
        self.w.sp_overhang.valueChanged.connect(self.w.supports._on_overhang_spin)
        row.addWidget(self.w.sp_overhang)
        self.w.cb_show_over = QCheckBox("Show")
        self.w.cb_show_over.setToolTip("Highlight overhangs that need support in red")
        self.w.cb_show_over.setChecked(True)
        self.w.cb_show_over.toggled.connect(lambda _v: self.w._update_scene())
        row.addWidget(self.w.cb_show_over)
        v.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Extend past edge"))
        self.w.sp_extend = NumberBox(0, 20, decimals=2, step=0.1, unit="mm", tracking=False)
        self.w.sp_extend.setToolTip(
            "How far the support reaches past the model's edges (and into holes too large "
            "to fill) so the perimeters along every edge sit on support. 0 = stop at the "
            "edge. Process setting (Support section)."
        )
        self.w.sp_extend.valueChanged.connect(self.w.supports._on_extend_spin)
        row.addWidget(self.w.sp_extend)
        row.addSpacing(8)
        row.addWidget(QLabel("Fill holes \u2264"))
        self.w.sp_fill_holes = NumberBox(0, 100000, decimals=0, step=10, unit="mm\u00b2", special="off", tracking=False)
        self.w.sp_fill_holes.setToolTip(
            "Off: holes are edges like the outside of the model (support stops "
            "'Extend past edge' into them). Otherwise holes up to this area are "
            "treated as solid and supported right across. Process setting."
        )
        self.w.sp_fill_holes.valueChanged.connect(self.w.supports._on_fill_holes_spin)
        row.addWidget(self.w.sp_fill_holes)
        row.addStretch(1)
        v.addLayout(row)
        (bl,) = self._build_block_tools()
        self._build_block_list(bl)
        return self._finish_support_box(bl, box, v)

    def _build_block_tools(self):
        # ---- manual support blocks
        self.w.blocks_box = QWidget()
        bl = QVBoxLayout(self.w.blocks_box)
        bl.setContentsMargins(0, 2, 0, 0)
        r1 = QHBoxLayout()
        b_gen = QPushButton("Auto-generate")
        self.w.b_gen_blocks = b_gen
        b_gen.setToolTip("Replace the blocks with automatic support, tiled with blocks of the Block size")
        b_gen.clicked.connect(lambda: self.w.supports.generate_blocks())
        self.w.cb_gen_everywhere = QCheckBox("Allow on model")
        self.w.cb_gen_everywhere.setToolTip(
            "Auto-generate support that may stand on the model (otherwise only from the build plate)"
        )
        r1.addWidget(b_gen)
        r1.addWidget(self.w.cb_gen_everywhere)
        r1.addStretch(1)
        bl.addLayout(r1)
        # pick and place: click the model / bed to drop a block of this size there
        rp = QHBoxLayout()
        self.w.b_place_block = QPushButton("Place blocks")
        self.w.b_place_block.setCheckable(True)
        self.w.b_place_block.setToolTip(
            "Click the bed or a surface of the model in the Prepare view to place a "
            "block that fills the gap up to the model above (Esc = done)"
        )
        self.w.b_place_block.toggled.connect(self.w.supports._on_place_block_mode)
        rp.addWidget(self.w.b_place_block, 1)
        self.w.b_remove_block = QPushButton("Remove blocks")
        self.w.b_remove_block.setCheckable(True)
        self.w.b_remove_block.setToolTip("Click support blocks in the Prepare view to delete them (Esc = done)")
        self.w.b_remove_block.toggled.connect(self.w.supports._on_remove_block_mode)
        rp.addWidget(self.w.b_remove_block, 1)
        bl.addLayout(rp)
        return (bl,)

    def _build_block_list(self, bl):
        rp = QHBoxLayout()
        rp.addWidget(QLabel("Block size"))
        self.w.sp_place_size = NumberBox(0.5, 500, decimals=1, step=1.0, unit="mm")
        self.w.sp_place_size.setToolTip(
            "Width and depth of the blocks placed by clicking and of the tiles Auto-generate covers the support with"
        )
        self.w.sp_place_size.setValue(float(self.w.settings.value("place_block_size", 5.0)))
        self.w.sp_place_size.valueChanged.connect(lambda v: self.w.settings.setValue("place_block_size", v))
        rp.addWidget(self.w.sp_place_size)
        rp.addStretch(1)
        bl.addLayout(rp)
        self.w.lst_blocks = QListWidget()
        self.w.lst_blocks.setMaximumHeight(90)
        self.w.lst_blocks.currentRowChanged.connect(self.w.supports._on_block_row)
        bl.insertWidget(0, self.w.lst_blocks)  # list first, its actions directly under it (as in every pane)
        r2 = QHBoxLayout()
        for text, tip, fn in (
            ("+ Add", "Add a block under the model", self.w.supports.add_block),
            ("Delete selected", "Delete the selected block (Delete key)", self.w.supports.remove_block),
            ("Clear", "Remove all blocks", self.w.supports.clear_blocks),
        ):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            r2.addWidget(b)
        bl.insertLayout(1, r2)
        self.w.block_edit = QWidget()
        ge = QGridLayout(self.w.block_edit)
        ge.setContentsMargins(0, 0, 0, 0)
        ge.setHorizontalSpacing(4)
        ge.addWidget(QLabel("Position"), 0, 0)
        ge.addWidget(QLabel("Size"), 1, 0)
        self.w.sp_block = {}
        tips = {
            "cx": "Block centre X",
            "cy": "Block centre Y",
            "z0": "Block bottom Z",
            "w": "Width (X)",
            "d": "Depth (Y)",
            "h": "Height (Z)",
        }
        for k, (key, label, lo) in enumerate(
            (("cx", "X", -5000), ("cy", "Y", -5000), ("z0", "Z", 0), ("w", "W", 0.1), ("d", "D", 0.1), ("h", "H", 0.1))
        ):
            sb = NumberBox(lo, 5000, decimals=2, unit="mm", tracking=False, tooltip=tips[key])
            sb.valueChanged.connect(self.w.supports._on_block_spin)
            self.w.sp_block[key] = sb
            ge.addWidget(labelled(label, sb), k // 3, 1 + k % 3)
        bl.addWidget(self.w.block_edit)

    def _finish_support_box(self, bl, box, v):
        self.w.lbl_blocks_hint = QLabel("")
        self.w.lbl_blocks_hint.setWordWrap(True)
        self.w.lbl_blocks_hint.setStyleSheet("color:#9aa;")
        bl.addWidget(self.w.lbl_blocks_hint)
        v.addWidget(self.w.blocks_box)
        return box

    def _with_edit(self, combo, kind) -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(combo, 1)
        b = small_button("\u270e", f"Edit {kind} library")
        b.clicked.connect(lambda _=False, k=kind, c=combo: self.w.edit_libraries(k, c.currentData()))
        h.addWidget(b)
        return w

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setObjectName("toolbar_main")
        self.w.addToolBar(tb)
        self.w.act_import = self._act("Import model\u2026", self.w.plate.import_dialog, QKeySequence.StandardKey.Open)
        self.w.act_slice = self._act("Slice", self.w.slicing.run_slice, "Ctrl+R")
        self.w.act_save = self._act("Save G-code\u2026", self.w.slicing.save_gcode, QKeySequence.StandardKey.Save)
        self.w.act_libs = self._act("Libraries\u2026", lambda: self.w.edit_libraries("machine"))
        self.w.act_settings = self._act("Settings\u2026", self.w.edit_settings, "Ctrl+,")
        for a in (self.w.act_import, self.w.act_slice, self.w.act_save):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.w.act_prepare)
        tb.addAction(self.w.act_preview)
        tb.addSeparator()
        tb.addAction(self.w.act_libs)
        tb.addSeparator()
        views = QToolButton(tb)
        views.setText("Camera views")
        views.setToolTip("Choose a camera orientation or fit the current view")
        views.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(views)
        for name, key in CAMERA_VIEWS:
            menu.addAction(self._act(name, lambda _=False, k=key: self.w.camera.set_view(k)))
        menu.addSeparator()
        menu.addAction(self._act("Fit", self.w.fit_view))
        views.setMenu(menu)
        tb.addWidget(views)

    def _act(self, text, slot, shortcut=None):
        a = QAction(text, self.w)
        if shortcut is not None:
            a.setShortcut(QKeySequence(shortcut))
        a.triggered.connect(slot)
        return a

    def _build_menu(self):
        m = self.w.menuBar().addMenu("&File")
        m.addAction(self.w.act_import)
        self.w.recent_menu = m.addMenu("Recent models")
        m.addSeparator()
        m.addAction(self.w.act_save)
        m.addSeparator()
        self.w.act_process_import = self._act("Import process\u2026", self.w.presets.process_import)
        self.w.act_process_export = self._act("Export process\u2026", self.w.presets.process_export)
        m.addAction(self.w.act_process_import)
        m.addAction(self.w.act_process_export)
        m.addSeparator()
        m.addAction(self._act("Import work session…", self.w.import_work_session))
        m.addAction(self._act("Export work session…", self.w.export_work_session))
        m.addSeparator()
        m.addAction(self.w.act_libs)
        m.addAction(self.w.act_settings)
        m.addSeparator()
        m.addAction(self._act("Exit", self.w.close, "Ctrl+Q"))
        self.w.edit_menu = self.w.menuBar().addMenu("&Edit")
        self.w.act_place_face = self._act("Place on face", lambda: self.w.b_face.toggle(), "Ctrl+L")
        p = self.w.menuBar().addMenu("&Process")
        self.w.process_menu = p
        p.addAction(self._act("Save", lambda: self.w.presets.process_save()))
        p.addAction(self._act("Save as\u2026", lambda: self.w.presets.process_save_as()))
        p.addAction(self._act("Revert", self.w.presets.process_revert))
        p.addAction(self._act("Rename\u2026", self.w.presets.process_rename))
        p.addAction(self._act("Delete", self.w.presets.process_delete))
        p.addSeparator()
        p.addAction(self._act("Edit pipeline stages\u2026", self.w.presets.edit_pipeline))
        v = self.w.menuBar().addMenu("&View")
        v.addAction(self.w.act_prepare)
        v.addAction(self.w.act_preview)
        v.addSeparator()
        for d in (
            self.w.dock_prepare,
            self.w.dock_process,
            self.w.dock_view,
            self.w.dock_text,
            self.w.dock_info,
            self.w.dock_log,
            self.w.dock_messages,
        ):
            v.addAction(d.toggleViewAction())
        h = self.w.menuBar().addMenu("&Help")
        h.addAction(self._act("Controls", self.w._show_help))
        h.addAction(
            self._act(
                "About",
                lambda: QMessageBox.about(
                    self.w,
                    "GCodeProducer",
                    f"GCodeProducer {__version__}\nSlicer / CAM: produces G-code from models.\n"
                    "Licensed under the GNU GPL v3.",
                ),
            )
        )
