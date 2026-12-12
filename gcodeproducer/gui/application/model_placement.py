"""ModelPlacement — placement of the selected model: the position and rotation controls, dragging, and place-on-face."""

from __future__ import annotations

import copy
import json
import gcodeproducer.core.workflows as wf
from PyQt6.QtCore import QSignalBlocker
from gcodeproducer.core.jobs.placement import Placement


class ModelPlacement:
    """Placement of the selected model: the position and rotation controls, dragging, and place-on-face.

    Owned by the main window (``window.placing``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window

    def _save_placement(self):
        self.w.plate._remember_plate_model()
        if 0 <= self.w.plate_row < len(self.w.plate_models):
            if not self.w.plate_models[self.w.plate_row].persistent:
                return
        if self.w.model_path:
            self.w.settings.setValue(
                self.w.plate._model_key(
                    "placement_cam" if self.w.workflow == wf.CAM else "placement", self.w.model_path
                ),
                json.dumps(self.w.placement.to_dict()),
            )
            self.w.settings.setValue(
                self.w.plate._model_key("blocks", self.w.model_path), json.dumps([b.to_dict() for b in self.w.blocks])
            )
            self.w.settings.setValue(
                self.w.plate._model_key("support", self.w.model_path), json.dumps(self.w.model_support.to_dict())
            )
            self.w.settings.setValue(
                self.w.plate._model_key("modifiers", self.w.model_path),
                json.dumps([m.to_dict() for m in self.w.modifiers]),
            )

    def _sync_placement_controls(self):
        self.w.sp_z.blockSignals(True)
        self.w.sp_z.setMinimum(-5000 if self.w.workflow == wf.CAM else 0)
        self.w.sp_z.setToolTip(
            "Model TOP Z; normally 0, with the part below the material surface"
            if self.w.workflow == wf.CAM
            else "Height of the model's lowest point above the bed (mm)"
        )
        self.w.sp_z.blockSignals(False)
        self.w.b_drop.setText("Top to Z0" if self.w.workflow == wf.CAM else "Drop to bed")
        self.sync_center_in_material()
        pl = self.w.placement
        vals = (
            (self.w.sp_x, pl.x if pl.x is not None else self.w.plate._auto_xy()[0]),
            (self.w.sp_y, pl.y if pl.y is not None else self.w.plate._auto_xy()[1]),
            (self.w.sp_z, pl.z),
            (self.w.sp_rot["x"], pl.rx),
            (self.w.sp_rot["y"], pl.ry),
            (self.w.sp_rot["z"], pl.rz),
            (self.w.sp_scale, pl.scale),
            (self.w.sp_scale_y, pl.scale if pl.scale_lock else pl.scale_y),
            (self.w.sp_scale_z, pl.scale if pl.scale_lock else pl.scale_z),
        )
        for sb, v in vals:
            sb.blockSignals(True)
            sb.setValue(v)
            sb.blockSignals(False)
        with QSignalBlocker(self.w.cb_scale_lock):
            self.w.cb_scale_lock.setChecked(pl.scale_lock)

    def _on_placement_spin(self, field, value):
        # Do not round the untouched coordinates to the displayed precision.
        setattr(self.w.placement, field, value)
        self._placement_changed()

    def _on_scale_spin(self, axis, value):
        """A scale box was edited: that axis, or all three while the lock is on."""
        self.w.placement.set_scale(axis, value)
        self._sync_placement_controls()
        self._placement_changed()

    def _on_scale_lock(self, on):
        """Lock scale was switched: locking gives Y and Z the scale of X."""
        self.w.placement.lock_scale(on)
        self._sync_placement_controls()
        self._placement_changed()

    def _follow_model(self):
        """Keep the support blocks and infill modifiers attached to the model: they move, turn and scale with it.

        Each block is taken from where it was last set (SupportBlock.follow),
        so going back to an earlier placement gives the earlier blocks again.
        """
        old, new = self.w._pl_prev, self.w.placement
        attached = [*self.w.blocks, *self.w.modifiers]
        if old is not None and attached and self.w.mesh is not None and old != new:
            auto = self.w.plate._auto_xy()
            before, now = old.frame(self.w.mesh, auto), new.frame(self.w.mesh, auto)
            for item in attached:
                item.follow(before, now)
            self.w.supports._refresh_block_list(keep=True)
            self.w.modifier_editor.refresh()
        self.w._pl_prev = copy.deepcopy(new)

    def _placement_changed(self):
        self._follow_model()
        self._save_placement()
        self.w._update_scene()
        self.w.slicing._set_stale()
        if self.w.mode != "prepare":
            self.w.set_mode("prepare")

    def _on_model_dragged(self, x, y):
        self.w.placement.x, self.w.placement.y = round(x, 2), round(y, 2)
        self._follow_model()
        self._sync_placement_controls()
        self.w._update_scene()
        self.w.slicing._set_stale()

    def center_model(self):
        self.w.placement.x, self.w.placement.y = self.w.plate._auto_xy()
        self._sync_placement_controls()
        self._placement_changed()

    def sync_center_in_material(self):
        """Center in material is offered where there is CAM material with a size."""
        stock = self.w.cam_editor.setup.stock
        self.w.b_center_material.setEnabled(self.w.workflow == wf.CAM and stock is not None and stock.allocated)

    def center_in_material(self):
        """Centre the model in the CAM material (X / Y), where it has a size."""
        stock = self.w.cam_editor.setup.stock if self.w.workflow == wf.CAM else None
        if stock is None or not stock.allocated:
            return
        self.w.placement.x, self.w.placement.y = stock.x + stock.width / 2, stock.y + stock.depth / 2
        self._sync_placement_controls()
        self._placement_changed()

    def drop_model(self):
        self.w.placement.z = 0.0
        self._sync_placement_controls()
        self._placement_changed()

    def rotate_model(self, axis, degrees):
        self.w.placement.rotate_by(axis, degrees)
        self._sync_placement_controls()
        self._placement_changed()

    def lay_flat(self):
        if self.w.mesh is None:
            return
        self.w.placement.lay_flat(self.w.mesh)
        self._sync_placement_controls()
        self._placement_changed()

    def reset_placement(self):
        x, y = self.w.plate._auto_xy()
        self.w.placement = Placement(x=x, y=y, z_anchor="top" if self.w.workflow == wf.CAM else "bottom")
        self._sync_placement_controls()
        self._placement_changed()

    def _on_place_on_face(self, on):
        if on:
            self.w.model_viewer.set_seam_pick(False)
        if on and self.w.mode != "prepare":
            self.w.set_mode("prepare")
        self.w._face_task = None
        if on:
            self.w.picking._cam_pick_mode("")
            self.w.cam_editor.pick.setCurrentIndex(0)
            self.w.supports._end_block_tools()
            self.w.model_viewer.setFocus()
            self.w.statusBar().showMessage("Click a model face to place flat; Esc cancels", 6000)
        self.w.model_viewer.set_place_on_face(on)

    def _pick_placement_face(self, ray):
        if self.w.placed is not None and self.w._worker is None:
            self.w._face_task = self.w.compute.submit("placement_face", (self.w.placed, *ray))

    def _on_face_clicked(self, normal):
        self.w._face_task = None
        if normal is not None:
            cam = self.w.workflow == wf.CAM
            self.w.placement.place_on_face(normal, upward=cam)
            self.w.placement.drop = True
            self.w.placement.z_anchor = "top" if cam else "bottom"
            stock = self.w.cam_editor.setup.stock
            self.w.placement.z = stock.top if cam and stock.allocated else 0.0
            self._sync_placement_controls()
            self._placement_changed()
        self.w.b_face.setChecked(False)
        if hasattr(self.w, "history"):
            self.w.history.schedule()
