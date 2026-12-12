"""GCodeProducer main window.

Window layout:

* toolbar             import / slice / save, Prepare / Preview switch, camera views
* left dock  Prepare  Setup (workflow, machine, consumables) -> Model (placement,
                      support) -> Process (load / save / edit the workflow options) -> Slice
* centre              two views sharing one camera:
                      Prepare - the build plate with the model to place
                      Preview - the sliced tool path, layer slider, in-layer slider
* right docks         View (colours, visibility, features, camera) and tabbed
                      G-code / Statistics / Log
"""

from __future__ import annotations

from .application_constants import (
    LIVE_MATERIAL_INTERVAL_MS,
)
from gcodeproducer.core.settings.settings_constants import DISPLAY_ONLY
from gcodeproducer.gui.application.application_constants import SESSION_SUFFIX, WORK_SESSION_FILTER, WORK_SESSION_KEY
from gcodeproducer.core.cam.four_axis.axis import RotaryAxis
from gcodeproducer.core.cam.cam_constants import ROTARY_AXES
import copy
import dataclasses
import json
import os
import time
import numpy as np
import gcodeproducer.core.settings.preferences as app_settings
import gcodeproducer.core.libraries.defaults as defaults
import gcodeproducer.core.plugins.discovery as plugins
import gcodeproducer.core.workflows as wf
from pathlib import Path
from PyQt6.QtCore import QSettings, Qt, QTimer
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
)
from gcodeproducer import __version__
from gcodeproducer.core.pipeline.slice_pipeline import SlicePipeline
from gcodeproducer.core.jobs.placement import Placement, bed_rect, fits
from gcodeproducer.gui.rendering.rendering_constants import COLOR_MODE_WORK
from gcodeproducer.core.laser.beam import LaserBeam
from gcodeproducer.core.fdm.model_support import ModelSupport
from gcodeproducer.core.libraries.library_set import LibrarySet
from gcodeproducer.gui.rendering.camera import Camera
from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog
from gcodeproducer.gui.dialogs.settings_dialog import SettingsDialog
from gcodeproducer.gui.messages.popup import show_message
from gcodeproducer.gui.rendering.view_state import ViewState
from gcodeproducer.gui.runtime.compute_service import ComputeService
from gcodeproducer.gui.history.edit_history import EditHistory
from gcodeproducer.gui.history.window_state import WindowState
from .work_session import restore
from PyQt6.QtCore import QIODevice, QSaveFile
from .work_session import capture
from gcodeproducer.core.fdm.plate import reanchor_models
from gcodeproducer.core.cam.cam_constants import WORK_MODES
from gcodeproducer.core.cam.work_offers import mode_of
from gcodeproducer.core.cam.two_sided import side_mesh
from gcodeproducer.core.fdm.plate import combine_meshes
from gcodeproducer.gui.history.history_constants import SHORTCUTS
from gcodeproducer.gui.application.window_docks import WindowDocks
from gcodeproducer.gui.application.preview_inspection import PreviewInspection
from gcodeproducer.gui.application.slicing import Slicing
from gcodeproducer.gui.application.support_blocks import SupportBlocks
from gcodeproducer.gui.application.cam_picking import CamPicking
from gcodeproducer.gui.application.model_placement import ModelPlacement
from gcodeproducer.gui.application.plate_models import PlateModels
from gcodeproducer.gui.application.process_presets import ProcessPresets
from gcodeproducer.gui.application.session_keeper import SessionKeeper
from gcodeproducer.gui.application.view_meshes import ViewMeshes


class MainWindow(QMainWindow):
    """The application window.

    It owns the widgets and the state of the work; what is done with them lives in the classes it
    creates first thing (docks, presets, plate, placing, picking, supports, slicing, inspection).
    """

    def __init__(self, *, resume_session=True):
        super().__init__()
        self.session_keeper = SessionKeeper(self)
        self.view_meshes = ViewMeshes(self)
        # The parts of the window, each in its own class; they share the window's widgets and state.
        self.presets = ProcessPresets(self)
        self.plate = PlateModels(self)
        self.placing = ModelPlacement(self)
        self.picking = CamPicking(self)
        self.supports = SupportBlocks(self)
        self.slicing = Slicing(self)
        self.inspection = PreviewInspection(self)
        self.docks = WindowDocks(self)
        self.setWindowTitle(f"GCodeProducer {__version__}")
        self.resize(1600, 950)
        self.setAcceptDrops(True)
        self.settings = QSettings("GCodeProducer", os.environ.get("GCODEPRODUCER_SETTINGS", "GCodeProducer"))

        self.libset = LibrarySet().load()
        self._library_skipped = self.libset.unreadable()
        self.preferences = app_settings.load(self.libset.root)
        defaults.seed(self.libset)
        self.workflow = wf.FDM
        self.pipelines = {w: SlicePipeline.default(w) for w in wf.ALL}
        self.process_id = {w: None for w in wf.ALL}
        self.session_process_names = {}
        self.dirty = {w: False for w in wf.ALL}
        self.work_mode = None  # the kind of work of the CAM workflow chosen (cam_constants.WORK_MODES); None for FDM
        self.mesh = None
        self.model_path = None
        self.plate_models = []
        self.plate_row = -1
        self.placement = Placement()
        self.placed = None  # placement applied to the mesh (what gets sliced)
        self._pl_prev = None  # last placement (to move support blocks with the model)
        self.blocks: list = []  # manual support blocks (belong to the model, like placement)
        self.model_support = ModelSupport()  # Model > Support (belongs to the model, not the process)
        self.modifiers: list = []  # Model > Infill modifiers (InfillModifier; belong to the model)
        self.sel_block = -1
        self._block_origin = None
        self.mode = "prepare"
        self.stale = False  # preview no longer matches model / settings
        self.program = None
        self.tp = None
        self._fitted_for = None
        self._loading = False
        self._worker = None  # id of the running slice task (None = idle)
        self._cam_pick_task = None
        self._cam_highlight_task = None
        self._cam_pick_operation = None
        self._face_task = None
        self._blocks_task = None  # id of the running Auto-generate task
        self._filament_mm = 0.0
        self.cam_warnings = []
        self.material_results = []
        self.material_live = None  # LiveMaterial of the last slice: the material at any program line
        self.preview_tools = None  # tools by layer for the tool drawn at the playback position
        self._tool_shown = None
        self._live_head = None
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.setInterval(LIVE_MATERIAL_INTERVAL_MS)
        self._live_timer.timeout.connect(self.inspection._update_live_material)
        self.compute = ComputeService(self)  # slicing etc. run in a separate process
        self.compute.log.connect(self.slicing._on_compute_log)
        self.compute.progressed.connect(self.slicing._on_compute_progress)
        self.compute.done.connect(self.slicing._on_compute_done)
        self.compute.failed.connect(self.slicing._on_compute_failed)

        self._cam_highlight_timer = QTimer(self)
        self._cam_highlight_timer.setSingleShot(True)
        self._cam_highlight_timer.setInterval(180)
        self._cam_highlight_timer.timeout.connect(self.picking._submit_cam_highlight)
        self._build_window(resume_session)

    def _build_window(self, resume_session):
        self.camera = Camera()
        self.state = ViewState()
        self.docks._build_central()
        self.docks._build_docks()
        self.docks._build_toolbar()
        self.docks._build_menu()
        self.status_line = QLabel("")
        self.status_line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_line.setMinimumWidth(0)
        self.progress = self.messages.progress
        self.statusBar().addWidget(self.status_line, 1)
        self.messages.attach_status_bar(self.statusBar())
        for key, fn in (
            ("PgUp", lambda: self.inspection.step_layer(1)),
            ("PgDown", lambda: self.inspection.step_layer(-1)),
            ("Home", lambda: self.inspection.step_layer(-(10**6))),
            ("End", lambda: self.inspection.step_layer(10**6)),
        ):
            QShortcut(QKeySequence(key), self, activated=fn)
        # Playback keys act in the Preview view and its playback bar only (not in text fields elsewhere).
        for widget in (self.viewer, self.playback):
            for key, fn in (
                ("Space", self.playback.toggle_play),
                ("Left", lambda: self.playback.step_line(-1)),
                ("Right", lambda: self.playback.step_line(1)),
            ):
                QShortcut(
                    QKeySequence(key), widget, activated=fn, context=Qt.ShortcutContext.WidgetWithChildrenShortcut
                )

        self._restore(resume_session=resume_session)
        for e in plugins.load_errors():
            self.log(f"Plugin load error: {e}")
        for file, error in self._library_skipped:
            self.messages.add("warning", f"{file}: {error}", "Library file skipped (could not be read)")
            self.log(f"Library file skipped: {file}: {error}")
        self.slicing._update_enabled()

        self._history_state = WindowState(self)
        self.history = EditHistory(
            self, self._history_state.capture, self._history_state.restore, restore_widgets=False
        )
        self.edit_menu.addAction(self.history.undo_action)
        self.edit_menu.addAction(self.history.redo_action)
        self.edit_menu.addSeparator()
        self.edit_menu.addAction(self.act_place_face)
        self.camera.changed.connect(self.history.schedule)
        self.menuBar().triggered.connect(self.history.schedule)
        self.history.changed.connect(lambda: self._history_state.prune(self.history))

    def edit_settings(self):
        dlg = SettingsDialog(self.preferences, self)
        if dlg.exec():
            new = dlg.result_values()
            changed = any(
                new.get(key) != self.preferences.get(key)
                for key in new
                if key not in DISPLAY_ONLY and key != "messages"
            )
            fdm_changed = any(
                new.get(key) != self.preferences.get(key)
                for key in ("fdm_travel_simplification", "fdm_min_segment_length", "fdm_max_deviation")
            )
            redraw = any(new.get(key) != self.preferences.get(key) for key in ("view_reduce", "view_max_triangles"))
            self.preferences = new
            self.cam_editor.defaults = new
            if redraw:
                self._update_scene()
            self.viewer.set_tool_style(new)
            self.model_viewer.block_preview.set_colors(new)
            try:
                app_settings.save(new, self.libset.root)
            except OSError as exc:
                self.notify("settings_save_failed", "error", "Settings", f"Could not save settings: {exc}")
            if (self.workflow == wf.CAM and changed) or (self.workflow == wf.FDM and fdm_changed):
                self.slicing._set_stale()

    # persistence
    def _restore(self, *, resume_session=True):
        s = self.settings
        if s.value("geometry") is not None:
            self.restoreGeometry(s.value("geometry"))
        if s.value("windowState") is not None:
            self.restoreState(s.value("windowState"))
            if not s.value("messagesDockPlaced"):
                # Saved layouts predating the Messages dock: keep it at the bottom, a few lines tall.
                QTimer.singleShot(0, lambda: self.resizeDocks([self.dock_messages], [110], Qt.Orientation.Vertical))
        else:
            QTimer.singleShot(0, self._default_dock_sizes)
        for w in wf.ALL:
            pid = s.value(f"process/{w}") or None
            if pid and pid in self.libset.processes.ids():
                self.process_id[w] = pid
            elif self.libset.processes.all(w):
                self.process_id[w] = self.libset.processes.all(w)[0].id
            self.pipelines[w] = self.presets._preset_pipeline(w)
            work = s.value(f"working/{w}")  # unsaved edits survive a restart
            if work:
                try:
                    self.pipelines[w] = SlicePipeline.from_dict(json.loads(work)).ensure_defaults()
                    self.dirty[w] = True
                except (ValueError, TypeError, KeyError) as exc:
                    self.log(f"Unsaved {w} process edits of the last run could not be read ({exc}).")
            self.presets.report_left_out(self.pipelines[w])
        w = s.value("workflow") or wf.FDM
        turning = str(s.value("cam_rotary", "") or "")
        if w == wf.CAM:
            two, laser = (str(s.value(key, "")).lower() in ("true", "1") for key in ("cam_two_sided", "cam_laser"))
            w = mode_of(laser and not two, turning in ROTARY_AXES and not two, two).key
        self._loading = True
        if turning in ROTARY_AXES:
            self.cb_rotary.setCurrentIndex(self.cb_rotary.findData(turning))
        self.cb_workflow.setCurrentIndex(max(0, self.cb_workflow.findData(w)))
        self._loading = False
        self._on_workflow()
        self._refresh_recent()
        default = s.value(WORK_SESSION_KEY) if resume_session else None
        if default:
            try:
                left_out = self._restore_work_session(json.loads(default), skip_missing=True)
                self._restored_work_session = True
            except (ValueError, TypeError, KeyError, OSError, AttributeError) as exc:
                left_out = [f"Could not restore the last work session: {exc}"]
            if left_out:
                # Not a pop-up while the window is still being built: the Messages panel and the log.
                self.session_keeper.keep(default)
                left_out.append("The stored session is kept as it was until you change something.")
                self.messages.add("warning", "\n".join(left_out), "Work session not read in full")
                for line in left_out:
                    self.log(line)

    def _restore_work_session(self, data, **options):
        """Replace the workspace by a saved session; returns what could not be read (sentences)."""
        self.session_keeper.release()
        return list(restore(self, data, **options))

    def import_work_session(self):
        if self._worker is not None:
            self.statusBar().showMessage("Wait for slicing to finish or cancel it before importing a session.", 5000)
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import work session", "", WORK_SESSION_FILTER)
        if path:
            self.open_work_session(path)

    def open_work_session(self, path):
        """Replace the workspace by the session saved in ``path`` (imported, or dropped on the window), after
        offering to save the one there is (Settings > Messages)."""
        if self._worker is not None:
            self.statusBar().showMessage("Wait for slicing to finish or cancel it before opening a session.", 5000)
            return
        if self.plate_models:
            save = self.notify(
                "session_save_first",
                "info",
                "Open work session",
                f"Save the current work session before opening {Path(path).name}?\n\nNo opens it without saving; "
                "the current models, setup and placements are replaced.",
                question=True,
                record=False,
                cancel=True,
            )
            if save is None or (save and not self.export_work_session()):
                return  # cancelled, or the save was not made
        try:
            source = Path(path)
            left_out = self._restore_work_session(json.loads(source.read_text(encoding="utf-8")), base=source.parent)
            self.statusBar().showMessage(f"Opened work session {source.name}", 5000)
            if left_out:
                self.notify("setup_left_out", "warning", "Work session not read in full", "\n".join(left_out))
        except (ValueError, TypeError, KeyError, OSError, AttributeError) as exc:
            self.notify("session_import_failed", "error", "Work session import failed", str(exc))

    def export_work_session(self):
        """Save the work session to a file the user picks: whether it was saved."""
        path, _ = QFileDialog.getSaveFileName(self, "Export work session", "workspace.gcpsession", WORK_SESSION_FILTER)
        if not path:
            return False
        if not Path(path).suffix:
            path += ".gcpsession"
        data = json.dumps(capture(self), indent=2).encode("utf-8")
        output = QSaveFile(path)
        if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
            self.notify("session_export_failed", "error", "Work session export failed", output.errorString())
            return False
        self.statusBar().showMessage(f"Exported work session {Path(path).name}", 5000)
        return True

    def _default_dock_sizes(self):
        if getattr(self, "_restored_work_session", False):
            return
        self.resizeDocks([self.dock_messages], [110], Qt.Orientation.Vertical)  # a few lines only
        self.resizeDocks([self.dock_prepare, self.dock_view], [430, 330], Qt.Orientation.Horizontal)
        self.resizeDocks([self.dock_prepare, self.dock_process], [430, 520], Qt.Orientation.Vertical)

    def closeEvent(self, ev):

        for history in self.findChildren(EditHistory):
            history.dispose()
        self._cam_highlight_timer.stop()
        s = self.settings

        s.setValue(WORK_SESSION_KEY, self.session_keeper.to_store())
        s.setValue("geometry", self.saveGeometry())
        s.setValue("windowState", self.saveState())
        s.setValue("messagesDockPlaced", True)
        s.setValue("workflow", self.workflow)
        mode = self.work_mode
        s.setValue("cam_two_sided", bool(mode and mode.two_sided))
        s.setValue("cam_laser", self.laser)
        s.setValue("cam_rotary", self.cb_rotary.currentData() if mode and mode.turning else "")
        for w in wf.ALL:
            s.setValue(f"process/{w}", self.process_id[w] or "")
            s.setValue(f"working/{w}", json.dumps(self.pipelines[w].to_dict()) if self.dirty[w] else "")
        self._save_selection()
        self.compute.shutdown()
        super().closeEvent(ev)

    def _save_selection(self):
        if self._loading:
            return
        s = self.settings
        mid = self.cb_machine.currentData()
        if mid:
            s.setValue(f"machine/{self.machine_workflow()}", mid)
            for kind, (_l, _r, cb) in self.cons_rows.items():
                if cb.isVisibleTo(self) or cb.count():
                    if cb.currentData():
                        s.setValue(f"consumable/{mid}/{kind}", cb.currentData())

    def _refresh_recent(self):
        self.recent_menu.clear()
        for f in self._recent():
            self.recent_menu.addAction(self.docks._act(f, lambda _=False, f=f: self.plate.open_model(f)))
        self.recent_menu.setEnabled(bool(self._recent()))

    def _recent(self) -> list:
        r = self.settings.value("recent", [])
        if isinstance(r, str):
            r = [r]
        return [x for x in (r or []) if x]

    def _add_recent(self, path):
        r = [path] + [x for x in self._recent() if x != path]
        self.settings.setValue("recent", r[:10])
        self._refresh_recent()

    # setup: workflow / machine / consumables
    def _on_workflow(self, _i=0):
        if self._loading:
            return
        if self.model_path:
            self.placing._save_placement()
        choice = self.cb_workflow.currentData()
        self.work_mode = WORK_MODES.get(choice)
        workflow = wf.CAM if self.work_mode else choice
        if workflow != self.workflow and self.plate_models:
            reanchor_models(self.plate_models, "top" if workflow == wf.CAM else "bottom", self.plate._auto_xy())
        self.workflow = workflow
        if self.material_results:
            self.inspection._reset_material_outputs()
        self.fdm_process_box.setVisible(self.workflow == wf.FDM)
        self.cam_editor.setVisible(self.workflow == wf.CAM)
        self.cam_scroll.setVisible(self.workflow == wf.CAM)
        self.show_material_cb.setEnabled(self.workflow == wf.CAM)
        # Color by: Tool engagement belongs to cutter work, Laser power to laser work (chosen when it starts).
        work = "laser" if self.laser else ("cutter" if self.workflow == wf.CAM else "")
        for mode, only in COLOR_MODE_WORK.items():
            self.color_combo.model().item(self.color_combo.findData(mode)).setEnabled(only == work)
        if self.laser:
            self.color_combo.setCurrentIndex(self.color_combo.findData("power"))
        elif COLOR_MODE_WORK.get(self.color_combo.currentData(), work) != work:
            self.color_combo.setCurrentIndex(0)
        self.picking._cam_pick_mode("")
        self.process_menu.setEnabled(self.workflow == wf.FDM)
        self.act_process_import.setEnabled(self.workflow == wf.FDM)
        self.act_process_export.setEnabled(self.workflow == wf.FDM)
        title = "Laser setup" if self.laser else "CAM setup"
        self.dock_process.setWindowTitle(title if self.workflow == wf.CAM else "Process")
        self._reload_machines()
        if self.plate_models:
            self.plate._activate_plate_model(self.plate_row)
        elif self.mesh is None:
            self.plate._activate_plate_model(-1)
        self.plate._refresh_model_list()
        self.presets._reload_processes()
        self.process_editor.set_pipeline(self.pipelines[self.workflow])
        self.presets._show_process_overrides()
        self.presets._update_dirty()
        self.supports._sync_support_controls()
        if self.workflow == wf.CAM:
            # The Workflow box decides one- or two-sided for the setup now shown (a saved setup keeps
            # both sides' operations either way).
            setup, axis = self.cam_editor.setup, self.cb_rotary.currentData()
            if setup.mode != self.work_mode or (self.work_mode.turning and setup.rotary != axis):
                setup.set_mode(self.work_mode.key, axis)
                self.cam_editor.set_setup(setup)
        self.plate._sync_sides()
        self._update_scene()
        self.slicing._set_stale()
        self.slicing._update_enabled()

    @property
    def laser(self):
        """Whether laser work is chosen (the CAM workflow on a laser machine)."""
        return bool(self.work_mode and self.work_mode.laser)

    def machine_workflow(self):
        """The workflow of the machines offered: those of the kind of work chosen, else the workflow's own."""
        return self.work_mode.machine_workflow if self.work_mode else self.workflow

    def _reload_machines(self, select: str | None = None):
        select = select or self.settings.value(f"machine/{self.machine_workflow()}") or None
        self._loading = True
        self.cb_machine.clear()
        for p in self.libset.machines.all(self.machine_workflow()):
            self.cb_machine.addItem(p.name, p.id)
        i = self.cb_machine.findData(select) if select else -1
        self.cb_machine.setCurrentIndex(max(0, i))
        self._loading = False
        self._on_machine()

    def _on_machine(self, _i=0):
        if self._loading:
            return
        machine = self._machine()
        kinds = [k for k in wf.LIBRARIES[self.machine_workflow()] if k != "machine"]
        self._loading = True
        for kind, (lab, row, cb) in self.cons_rows.items():
            show = kind in kinds and kind != "tool"  # CAM tools belong to the tool-change tree
            self.setup_form.setRowVisible(row, show)
            cb.clear()
            if not show or machine is None:
                continue
            for p in self.libset.consumables_for(machine, kind):
                cb.addItem(p.name, p.id)
            if cb.count() == 0:
                cb.addItem(f"(no {kind} allowed on this machine)", None)
            last = self.settings.value(f"consumable/{machine.id}/{kind}")
            i = cb.findData(last) if last else -1
            cb.setCurrentIndex(max(0, i))
        self._loading = False
        tools = self.libset.consumables_for(machine, "tool") if machine is not None and self.workflow == wf.CAM else []
        if machine is not None and machine.workflow == wf.LASER:
            tools = [LaserBeam(machine).tool()]  # the beam is the tool of every laser operation
        self.cam_editor.set_tools(tools)
        self._save_selection()
        self._update_scene()
        self.slicing._set_stale()
        self.slicing._update_enabled()
        self.presets._show_process_overrides()

    def _machine(self):
        mid = self.cb_machine.currentData()
        try:
            return self.libset.machines.get(mid) if mid else None
        except KeyError:
            return None

    def _consumable(self, kind):
        cb = self.cons_rows[kind][2]
        pid = cb.currentData()
        try:
            return self.libset[kind].get(pid) if pid else None
        except KeyError:
            return None

    def edit_libraries(self, kind="machine", profile_id=None):
        dlg = LibraryDialog(self.libset, self, kind, profile_id)
        if dlg.exec():
            self.libset.save()
        else:  # discard in-memory edits
            procs = self.libset.processes
            self.libset = LibrarySet(self.libset.root).load()
            self.libset.processes = procs
        self._reload_machines(self.cb_machine.currentData())

    # model
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        urls = ev.mimeData().urls()
        paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        sessions = [path for path in paths if Path(path).suffix.lower() == SESSION_SUFFIX]
        if sessions:  # a work session replaces the workspace: the last one dropped, models dropped with it ignored
            self.open_work_session(sessions[-1])
            return
        for path in paths:
            self.plate.open_model(path)

    def _update_scene(self):
        """Re-place the model and refresh the Prepare view (bed, overhangs, bounds, blocks)."""
        machine = self._machine()
        rect = bed_rect(machine, self.workflow) if machine is not None else (0, 0, 220, 220, 250)
        show_blocks = self.supports._support_mode() == "blocks"
        self.model_viewer.set_blocks(self.blocks, self.sel_block, show_blocks)
        stock = self.cam_editor.setup.stock if self.workflow == wf.CAM else None
        axis = RotaryAxis.of(self.cam_editor.setup) if self.workflow == wf.CAM else None
        self.model_viewer.set_stock(stock, axis)
        bed_zero = stock is not None and machine is not None and machine.get("cam_z0_at_bed", False)
        self.viewer.set_bed((*rect[:4], abs(rect[4])) if bed_zero else rect)
        preview_stock = copy.copy(stock) if bed_zero else stock
        if bed_zero:
            preview_stock.top = preview_stock.height
        if bed_zero and axis is not None:  # Preview is in bed coordinates: the axis is half the stock above it
            axis = dataclasses.replace(axis, centre=(axis.centre[0], stock.height / 2))
        self.viewer.set_stock(preview_stock, axis)
        if self.mesh is None:
            self.placed = self.assembly = None
            self.lbl_size.setText("")
            self.model_viewer.set_scene(None, rect, (0, 0))
            return

        turn = (lambda mesh: side_mesh(mesh, self.cam_editor.setup)) if self.workflow == wf.CAM else (lambda mesh: mesh)
        upright = self.placement.apply(self.mesh, self.plate._auto_xy())
        self.placed = turn(upright)  # Side B of a two-sided setup: as it lies turned over
        self._upright = upright  # the stock is fitted to the model as it lies for Side A
        lo, hi = self.placed.bounds
        sz = hi - lo
        inside = fits(self.placed, rect)
        self.lbl_size.setText(f"{sz[0]:.1f} \u00d7 {sz[1]:.1f} \u00d7 {sz[2]:.1f} mm")
        self.lbl_size.setStyleSheet("color:#9aa;" if inside else "color:#f0a040;")
        angle = None
        if self.workflow == wf.FDM and self.cb_show_over.isChecked():
            angle = self.model_support.overhang_angle
        center = tuple(
            v if v is not None else a for v, a in zip((self.placement.x, self.placement.y), self.plate._auto_xy())
        )
        self.assembly = self.placed
        auto = self.plate._auto_xy()
        self.view_meshes.share([model.mesh for model in self.plate_models] or [self.mesh])
        # The picture: a large model is drawn from a reduced copy, placed where the real one is.
        if len(self.plate_models) > 1:
            uprights = [
                upright if i == self.plate_row else model.placement.apply(model.mesh, auto)
                for i, model in enumerate(self.plate_models)
            ]
            meshes = [turn(mesh) for mesh in uprights]
            self.assembly = combine_meshes(meshes)
            self._upright = combine_meshes(uprights)
            drawn = [
                turn(
                    self.view_meshes.placed(
                        model.mesh, self.placement if i == self.plate_row else model.placement, auto
                    )
                )
                for i, model in enumerate(self.plate_models)
            ]
            self.model_viewer.set_scene(
                combine_meshes(drawn),
                rect,
                center,
                angle,
                all(fits(m, rect) for m in meshes),
                model_ends=np.cumsum([len(mesh.triangles) for mesh in drawn]),
                active_model=self.plate_row,
            )
        else:
            drawn = self.view_meshes.drawn(self.mesh)
            shown = (
                self.placed if drawn is self.mesh else turn(self.view_meshes.placed(self.mesh, self.placement, auto))
            )
            self.model_viewer.set_scene(shown, rect, center, angle, inside)
        self._cam_pick_task = None
        self.picking._cam_highlight()

    # ----------------------------------------------------------------- views
    def set_mode(self, mode: str):
        if mode == "preview" and self.program is None:
            mode = "prepare"
        self.mode = mode
        self.plate._update_model_buttons()
        self.stack.setCurrentIndex(0 if mode == "prepare" else 1)
        for w in (self.layer_slider, self.layer_lbl, self.playback):
            w.setEnabled(mode == "preview")
        if mode != "preview":
            self.playback.stop_play()
        (self.act_prepare if mode == "prepare" else self.act_preview).setChecked(True)
        if mode == "preview" and self.b_face.isChecked():
            self.b_face.setChecked(False)
        if mode == "preview":
            self.model_viewer.set_seam_pick(False)
            self.supports._end_block_tools()
        self.slicing._update_stale_label()

    def fit_view(self):
        (self.model_viewer if self.mode == "prepare" else self.viewer).fit()

    def log(self, msg: str):
        self.log_view.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {msg}")
        text = str(msg)
        # Pipeline/compute warnings arrive as log lines ("STOCK WARNING: ...", "LEAD WARNING: ...").
        # CAM job warnings are added once from the result instead, so skip those prefixes here.
        if "WARNING:" in text and hasattr(self, "messages"):
            head, _, body = text.strip().partition("WARNING:")
            if head.strip() not in ("STOCK", "ENGAGEMENT", "REACH", "TOOL", "LEAD", "ADAPTIVE"):
                self.messages.add("warning", body.strip(), head.strip().title())

    def notify(self, key, level, title, text, question=False, record=True, default_no=False, cancel=False):
        """Record in Messages/log, then pop up unless disabled in Settings > Messages (see show_message for
        ``cancel``)."""
        if record:
            self.messages.add(level, text, title)
            self.log_view.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {level.upper()}: {title}: {text}")
        if not app_settings.message_enabled(self.preferences, key):
            first = str(text).splitlines()[0] if text else ""
            self.statusBar().showMessage(f"{title}: {first} (see Messages)", 8000)
            return not cancel
        before = dict(self.preferences.get("messages") or {})
        result = show_message(
            self, self.preferences, key, level, title, text, question=question, default_no=default_no, cancel=cancel
        )
        if self.preferences.get("messages") != before:
            try:
                app_settings.save(self.preferences, self.libset.root)
            except OSError as exc:
                self.messages.add("error", f"Could not save settings: {exc}", "Settings")
        return result

    def _show_help(self):

        QMessageBox.information(
            self,
            "Controls",
            (
                "Mouse\nLeft drag: orbit    Ctrl+left drag on a model in Prepare: move it\n"
                "Right / middle / Shift+left drag: pan    Wheel: zoom\n"
                "Double-click in Preview: select G-code line\n\nKeyboard shortcuts\n"
                + "\n".join(f"{key}: {description}" for key, description in SHORTCUTS)
            ),
        )
