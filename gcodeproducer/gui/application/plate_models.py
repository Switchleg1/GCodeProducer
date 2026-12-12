"""PlateModels — the models on the plate: opening, the model list, copies and deletion, and each model saved state."""

from __future__ import annotations

from gcodeproducer.gui.application.application_constants import MODEL_FILTER
import copy
import hashlib
import json
import os
import gcodeproducer.core.workflows as wf
from pathlib import Path
from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import (
    QFileDialog,
    QListWidgetItem,
)
from gcodeproducer.core.jobs.placement import Placement, bed_rect, bed_xy
from gcodeproducer.core.fdm.model_support import ModelSupport
from gcodeproducer.core.cam.cam_setup import CAMSetup
from gcodeproducer.core.fdm.support_block import SupportBlock
from gcodeproducer.core.fdm.infill_modifier import InfillModifier
from gcodeproducer.core.jobs.session import find_importer, load_mesh
from gcodeproducer.gui.dialogs.height_map_dialog import HeightMapDialog
from gcodeproducer.importers.image_importer import ImageImporter
from gcodeproducer.core.fdm.plate_model import PlateModel
from gcodeproducer.core.cam.assembly import fingerprint
from gcodeproducer.core.fdm.plate import free_position
from gcodeproducer.core.cam.assembly import remove_model_references
from gcodeproducer.core.cam.assembly import assembly_fingerprint


class PlateModels:
    """The models on the plate: opening, the model list, copies and deletion, and each model saved state.

    Owned by the main window (``window.plate``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window

    def import_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self.w, "Add models", "", MODEL_FILTER)
        for path in paths:
            self.open_model(path)

    def height_map(self, path: str):
        """Ask for the size of an image's solid and write it as an STL beside the image: the STL's path, or None
        when cancelled."""
        dialog = HeightMapDialog(os.path.basename(path), self.w)
        if dialog.exec() != HeightMapDialog.DialogCode.Accepted:
            return None
        return ImageImporter().convert(path, dialog.options())

    def open_model(self, path: str, *, replace=False):
        if self.w._worker is not None:
            return
        try:
            if ImageImporter.handles(path):  # an image: made into a solid, saved as an STL, and that opened
                path = self.height_map(path)
                if path is None:
                    return
            find_importer(path)
            mesh = load_mesh(path)
        except Exception as exc:  # importers are plug-ins: whatever one raises is shown, not a crash
            self.w.notify("import_failed", "error", "Import failed", str(exc))
            return
        self.w._face_task = None
        self.w.inspection._reset_material_outputs()

        self.w.placing._save_placement()
        if replace:
            self.w.plate_models.clear()
            self.w.plate_row = -1
        pose, blocks, support = self._load_model_state(path)
        model = PlateModel(
            path,
            mesh,
            pose,
            blocks,
            support,
            not any(
                self._model_key("placement", m.path) == self._model_key("placement", path) for m in self.w.plate_models
            ),
            self._load_modifiers(path),
        )
        self._insert_plate_model(model)

    def _load_cam_model(self, path, mesh):

        raw = self.w.settings.value(self._model_key("cam", path))
        try:
            setup = CAMSetup.from_dict(json.loads(raw)) if raw else CAMSetup()
            left_out = setup.left_out()
        except (ValueError, KeyError, TypeError) as exc:
            setup = CAMSetup()
            left_out = [f"The CAM setup saved for this model could not be read ({exc}); it starts empty."]
        if left_out:
            # The stored setup is only replaced when the setup is next changed (CamPicking._cam_changed).
            left_out.append("The stored setup is kept as it was until you change the setup.")
            self.w.notify("setup_left_out", "warning", "Saved CAM setup not read in full", "\n".join(left_out))
        if not raw and self.w.work_mode:  # a model without a saved setup starts as the kind of work chosen
            setup.set_mode(self.w.work_mode.key, self.w.cb_rotary.currentData())
        current = fingerprint(mesh)
        if setup.fingerprint and setup.fingerprint != current:
            self.w.log("CAM geometry changed: cleared old operations to avoid stale geometry references")
            setup = CAMSetup()
        setup.fingerprint = current
        self._show_cam_setup(setup)

    def _on_side(self, _i=0):
        """Show the other side (or turn the stock about the other axis): its operations and the model as it lies."""
        if self.w._loading or getattr(self.w, "_syncing_sides", False):
            return
        setup = self.w.cam_editor.setup
        setup.flip_axis = self.w.cb_flip.currentData()
        if setup.two_sided:
            setup.switch_side(self.w.cb_side.currentData())
        self.w.picking._cam_pick_mode("")
        self.w.cam_editor.set_setup(setup)
        if self.w.material_results:
            self.w.inspection._reset_material_outputs()
        self.w._update_scene()
        self.w.picking._cam_changed()

    def _on_rotary(self, _i=0):
        """4-axis work: the stock turns about the other axis."""
        if self.w._loading or getattr(self.w, "_syncing_sides", False):
            return
        setup = self.w.cam_editor.setup
        if not setup.mode.turning or self.w.workflow != wf.CAM:
            return
        setup.set_rotary(self.w.cb_rotary.currentData())
        self.w.stock_editor.set_rotary(setup.rotary)
        self.w.cam_editor.rebuild(self.w.cam_editor.indices())  # the strategies are named after the axis
        if self.w.material_results:
            self.w.inspection._reset_material_outputs()
        self.w._update_scene()
        self.w.picking._cam_changed()

    def _sync_sides(self):
        """Workflow choice, side controls and the turning axis follow the CAM setup shown."""
        setup = self.w.cam_editor.setup
        cam = self.w.workflow == wf.CAM
        two = cam and setup.mode.two_sided
        turning = setup.rotary if cam else ""
        self.w._syncing_sides = True
        try:
            if cam:
                with QSignalBlocker(self.w.cb_workflow):
                    self.w.cb_workflow.setCurrentIndex(self.w.cb_workflow.findData(setup.mode.key))
                machines = self.w.machine_workflow()
                self.w.work_mode = setup.mode
                if self.w.machine_workflow() != machines:  # the setup shown runs on other machines
                    self.w._reload_machines()
            self.w.cb_side.setCurrentIndex(self.w.cb_side.findData(setup.side))
            self.w.cb_flip.setCurrentIndex(self.w.cb_flip.findData(setup.flip_axis))
            if turning:
                self.w.cb_rotary.setCurrentIndex(self.w.cb_rotary.findData(turning))
        finally:
            self.w._syncing_sides = False
        for box in (self.w.cb_side, self.w.cb_flip):
            self.w.setup_form.setRowVisible(box, two)
        self.w.setup_form.setRowVisible(self.w.cb_rotary, bool(turning))
        self.w.stock_editor.set_rotary(turning)

    def _show_cam_setup(self, setup):
        self.w.cam_editor.set_setup(setup)
        self._sync_sides()
        self.w.reference_editor.set_setup(setup)
        self.w.model_viewer.set_reference_geometry()
        self.w.stock_editor.set_stock(setup.stock)

    def _finish_model_open(self, path):
        self.w._pl_prev = copy.deepcopy(self.w.placement)
        self.w.sel_block = 0 if self.w.blocks else -1
        self.w.supports._refresh_block_list(keep=True)
        self.w.b_face.setChecked(False)
        self.w.place_box.setEnabled(True)
        # a new model invalidates the old tool path
        self.w.program = self.w.tp = None
        self.w.playback.clear()
        self.w.viewer.set_toolpath(None)
        self.w.text_panel.set_program(None)
        self.w.feature_list.clear()
        self.w.stale = False
        self.w.placing._sync_placement_controls()
        self.w.supports._sync_support_controls()
        self.w._update_scene()
        self.w.set_mode("prepare")
        self.w.camera.set_view("iso")
        self.w.model_viewer.fit()
        self.w._add_recent(path)
        self.w.log(f"Loaded {path}")
        self.w.slicing._update_enabled()

    def _refresh_model_list(self):
        with QSignalBlocker(self.w.model_list):
            self.w.model_list.clear()
            for model in self.w.plate_models:
                item = QListWidgetItem(Path(model.path).name + ("" if model.persistent else " (copy)"))
                item.setToolTip(f"{model.path}\n{len(model.mesh.triangles):,} triangles")
                self.w.model_list.addItem(item)
            self.w.model_list.setCurrentRow(self.w.plate_row)
        self._update_model_buttons()

    def _update_model_buttons(self):
        idle = self.w._worker is None
        selected = idle and self.w.plate_row >= 0
        self.w.add_model_button.setEnabled(idle)
        self.w.delete_model_button.setEnabled(selected)
        self.w.copy_model_button.setEnabled(selected)
        self.w.copy_model_shortcut.setEnabled(selected and self.w.mode == "prepare")

    def _remember_plate_model(self):
        if self.w.mesh is not None and 0 <= self.w.plate_row < len(self.w.plate_models):
            model = self.w.plate_models[self.w.plate_row]
            model.placement, model.blocks, model.support = self.w.placement, self.w.blocks, self.w.model_support
            model.modifiers = self.w.modifiers

    def _activate_plate_model(self, row):
        self.w.plate_row = row
        self.w._face_task = self.w._blocks_task = None
        self.w.b_face.setChecked(False)
        self.w.supports._end_block_tools()
        if row >= 0:
            model = self.w.plate_models[row]
            self.w.mesh, self.w.model_path = model.mesh, model.path
            self.w.placement, self.w.blocks, self.w.model_support = model.placement, model.blocks, model.support
            self.w.modifiers = model.modifiers
        else:
            self.w.mesh = self.w.model_path = None
            self.w.placement, self.w.blocks, self.w.model_support = Placement(), [], ModelSupport()
            self.w.modifiers = []
        self.w._pl_prev = copy.deepcopy(self.w.placement)
        self.w.sel_block = 0 if self.w.blocks else -1
        self.w.place_box.setEnabled(self.w.mesh is not None)
        self.w.placing._sync_placement_controls()
        self.w.supports._sync_support_controls()
        self.w.supports._refresh_block_list(keep=True)
        self.w.supports._update_blocks_busy()

    def _select_plate_model(self, row):
        if not 0 <= row < len(self.w.plate_models) or row == self.w.plate_row:
            return
        self._remember_plate_model()
        self._activate_plate_model(row)
        with QSignalBlocker(self.w.model_list):
            self.w.model_list.setCurrentRow(row)
        self.w._update_scene()
        self.w.slicing._update_enabled()

    def _insert_plate_model(self, model):

        first = not self.w.plate_models
        if not first:
            auto = self._auto_xy()
            pose = model.placement
            center = (pose.x if pose.x is not None else auto[0], pose.y if pose.y is not None else auto[1])
            occupied = [m.placement.apply(m.mesh, auto).bounds for m in self.w.plate_models]
            machine = self.w._machine()
            rect = bed_rect(machine, wf.FDM) if machine else self.w.model_viewer.rect
            xy = free_position(pose.apply(model.mesh, auto), center, rect, occupied)
            if xy is None:
                self.w.notify(
                    "plate_full",
                    "warning",
                    "No free plate space",
                    "Move or delete a model to make room, then try again.",
                )
                return False
            pose.x, pose.y = xy
            for block in model.blocks:
                block.translate(xy[0] - center[0], xy[1] - center[1], 0.0)
            for modifier in model.modifiers:
                modifier.box.translate(xy[0] - center[0], xy[1] - center[1], 0.0)
        self.w.plate_models.append(model)
        self._activate_plate_model(len(self.w.plate_models) - 1)
        self._refresh_model_list()
        if first:
            self._load_cam_model(model.path, model.mesh)
            self._finish_model_open(model.path)
        else:
            self._plate_changed(fit=True)
            self.w._add_recent(model.path)
        return True

    def copy_plate_model(self):
        if self.w.plate_row < 0 or self.w._worker is not None:
            return

        self._remember_plate_model()
        model = self.w.plate_models[self.w.plate_row]
        self._insert_plate_model(
            PlateModel(
                model.path,
                model.mesh,
                copy.deepcopy(model.placement),
                copy.deepcopy(model.blocks),
                copy.deepcopy(model.support),
                False,
                copy.deepcopy(model.modifiers),
            )
        )

    def delete_plate_model(self):
        if self.w.plate_row < 0 or self.w._worker is not None:
            return
        self.w.placing._save_placement()
        row = self.w.plate_row

        if not remove_model_references(self.w.cam_editor.setup, self.w.plate_models, row):
            self.w.notify(
                "model_in_use",
                "warning",
                "Model is in use",
                "Remove the CAM selections, linked depths or holding tabs that use this model first.",
            )
            return
        del self.w.plate_models[row]
        self._activate_plate_model(min(row, len(self.w.plate_models) - 1))
        self._refresh_model_list()
        self._plate_changed()

    def _plate_changed(self, fit=False):

        if self.w.plate_models:
            self.w.cam_editor.setup.fingerprint = assembly_fingerprint(self.w.plate_models)
            self.w.cam_editor.rebuild(self.w.cam_editor.indices())
            self.w.picking._cam_changed()
        else:
            self._show_cam_setup(CAMSetup())
        self.w.slicing._set_stale()
        self.w._update_scene()
        self.w.set_mode("prepare")
        if fit:
            self.w.model_viewer.fit()
        self.w.slicing._update_enabled()

    # ------------------------------------------------------------- placement
    def _auto_xy(self):
        return bed_xy(self.w._machine(), self.w.workflow) or (0.0, 0.0)

    def _model_key(self, kind, path) -> str:
        return f"{kind}/" + hashlib.md5(str(Path(path).resolve()).lower().encode()).hexdigest()

    def _load_model_state(self, path):
        """Remembered placement and support blocks of a model (or defaults)."""
        placement, blocks = None, []
        raw = self.w.settings.value(
            self._model_key("placement_cam" if self.w.workflow == wf.CAM else "placement", path)
        )
        if raw:
            try:
                placement = Placement.from_dict(json.loads(raw))
            except (ValueError, TypeError, KeyError) as exc:
                self.w.log(f"Saved placement of {Path(path).name} could not be read ({exc}); placed afresh.")
                placement = None
        if placement is None:
            x, y = self._auto_xy()
            placement = Placement(x=x, y=y, z_anchor="top" if self.w.workflow == wf.CAM else "bottom")
        if self.w.workflow == wf.CAM and placement.z_anchor != "top":
            placement.z_anchor, placement.z = "top", 0.0
        raw = self.w.settings.value(self._model_key("blocks", path))
        if raw:
            try:
                blocks = [SupportBlock.from_dict(d) for d in json.loads(raw)]
            except (ValueError, TypeError, KeyError) as exc:
                self.w.log(f"Saved support blocks of {Path(path).name} could not be read ({exc}); none restored.")
                blocks = []
        model_support = ModelSupport()
        raw = self.w.settings.value(self._model_key("support", path))
        if raw:
            try:
                model_support = ModelSupport.from_dict(json.loads(raw))
            except (ValueError, TypeError, KeyError) as exc:
                self.w.log(f"Saved support settings of {Path(path).name} could not be read ({exc}); defaults used.")
                model_support = ModelSupport()
        return placement, blocks, model_support

    def _load_modifiers(self, path) -> list:
        """The remembered infill modifiers of a model (none when there are none or they cannot be read)."""
        raw = self.w.settings.value(self._model_key("modifiers", path))
        if not raw:
            return []
        try:
            return [InfillModifier.from_dict(d) for d in json.loads(raw)]
        except (ValueError, TypeError, KeyError) as exc:
            self.w.log(f"Saved infill modifiers of {Path(path).name} could not be read ({exc}); none restored.")
            return []
