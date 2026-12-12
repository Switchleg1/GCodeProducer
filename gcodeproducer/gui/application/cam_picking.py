"""CamPicking — cAM stock and geometry picking in the Prepare view: pick modes, clicks and the selection highlight."""

from __future__ import annotations

import copy
import json
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.cam.registration_pins import recentre
from gcodeproducer.core.cam.cutting import resolve_cutting
from dataclasses import asdict
from gcodeproducer.core.cam.value_overrides import operation_overrides
from gcodeproducer.gui.editors.editors_constants import MODIFIER_MODE


class CamPicking:
    """CAM stock and geometry picking in the Prepare view: pick modes, clicks and the selection highlight.

    Owned by the main window (``window.picking``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window
        self._stock_start = None  # where the material was when an Alt+drag began

    # --------------------------------------------------------------- CAM
    def _stock_changed(self):

        if recentre(self.w.cam_editor.setup):  # registration pins stay centred on the stock
            self.w.reference_editor.refresh()
        self._cam_changed()
        self.w._update_scene()

    def _on_stock_dragged(self, dx, dy):
        """Alt+drag in Prepare: move the material in X and Y by (dx, dy) from where it was when pressed."""
        stock = self.w.cam_editor.setup.stock
        if self._stock_start is None:
            self._stock_start = stock.x, stock.y
        stock.x, stock.y = round(self._stock_start[0] + dx, 2), round(self._stock_start[1] + dy, 2)
        self.w.stock_editor.set_stock(stock)
        self.w._update_scene()
        self.w.slicing._set_stale()

    def _on_stock_released(self):
        if self._stock_start is not None:
            self._stock_start = None
            self._stock_changed()

    def _auto_stock(self):
        if self.w.placed is None:
            return
        setup = self.w.cam_editor.setup
        setup.stock.auto(self.w._upright, setup.rotary)  # (Side B shows the model turned over inside it)
        self.w.stock_editor.set_stock(self.w.cam_editor.setup.stock)
        self._stock_changed()

    def _cam_changed(self):
        self._cam_highlight()
        self.w.placing.sync_center_in_material()  # (the material may have been given a size, or lost it)
        if self.w.workflow == wf.CAM and self.w.model_path and len(self.w.plate_models) == 1:
            self.w.settings.setValue(
                self.w.plate._model_key("cam", self.w.model_path), json.dumps(self.w.cam_editor.setup.to_dict())
            )
        self.w.slicing._set_stale()

    def _cam_selection_exited(self):
        self.w.modifier_editor.end_mode()
        self.w.stock_editor.tabs.end_mode()
        self.w.reference_editor.end_mode()
        self.w.cam_editor.pick.setCurrentIndex(0)
        self.w.model_viewer.set_cam_mode("")

    def _modifier_mode(self, mode):
        """Model > Infill modifiers asks for the view's drawing tool (or to leave it)."""
        if mode:
            self.w.supports._end_block_tools()
            self.w.b_face.setChecked(False)
            self.w.set_mode("prepare")
        self.w.model_viewer.set_cam_mode(mode if self.w.workflow == wf.FDM else "")

    def _modifiers_changed(self):
        """An infill modifier was drawn, edited or deleted: model state, saved with the model."""
        self.w.placing._save_placement()
        self.w.slicing._set_stale()

    def _hovered(self, payload):
        """The mouse moved with a drawing tool on: the pane that owns the tool shows what a click would make."""
        if self.w.placed is None:
            return
        if payload[0] == MODIFIER_MODE:
            self.w.modifier_editor.hover_ray(payload[1], payload[2])
        else:
            self.w.reference_editor.hover_ray(payload[1], payload[2])

    def _cam_pick_mode(self, mode):
        self.w._cam_pick_task = None
        if not mode.startswith("sketch_"):
            self.w.reference_editor.end_mode()
        else:
            self.w.cam_editor.pick.blockSignals(True)
            self.w.cam_editor.pick.setCurrentIndex(0)
            self.w.cam_editor.pick.blockSignals(False)
        if not mode.startswith("tab"):
            self.w.stock_editor.tabs.end_mode()
        else:
            self.w.cam_editor.pick.blockSignals(True)
            self.w.cam_editor.pick.setCurrentIndex(0)
            self.w.cam_editor.pick.blockSignals(False)
        if mode and self.w.workflow == wf.CAM:
            if mode.startswith("stock_") or (
                mode in ("face", "edge") and self.w.cam_editor.pick_source.currentData() == "both"
            ):
                self.w.show_material_cb.setChecked(True)
            self.w.b_face.setChecked(False)
            self.w.b_place_block.setChecked(False)
            self.w.b_remove_block.setChecked(False)
            self.w.set_mode("prepare")
        self.w.model_viewer.set_cam_mode(mode if self.w.workflow == wf.CAM else "")

    def _cam_pick(self, payload):
        if payload[0] == MODIFIER_MODE:
            if self.w.workflow == wf.FDM and self.w._worker is None:
                self.w.modifier_editor.accept_ray(payload[1], payload[2])
            return
        if self.w.workflow != wf.CAM or self.w._worker is not None:
            return
        if payload[0].startswith("sketch_"):
            if self.w.placed is None:
                self.w.reference_editor.status.setText("Import a model before drawing reference geometry.")
            else:
                self.w.reference_editor.accept_ray(payload[1], payload[2])
            return
        if self.w.placed is None:
            return
        self.w._cam_pick_operation = self.w.cam_editor.operation()
        self.w._cam_pick_kind = payload[0]
        if payload[0].startswith("tab"):
            self.w._cam_pick_task = self.w.compute.submit(
                "cam_tab_pick", (self.w.assembly, copy.deepcopy(self.w.cam_editor.setup), *payload)
            )
        else:
            if self.w.cam_editor.pick_source.currentData() == "both" and payload[0] in ("face", "edge"):
                payload = ("mixed_" + payload[0], *payload[1:])
            self.w._cam_pick_task = self.w.compute.submit(
                "cam_pick",
                (
                    self.w.assembly,
                    *payload,
                    copy.deepcopy(self.w.cam_editor.setup.stock),
                    copy.deepcopy(self.w.cam_editor.setup.reference_shapes),
                ),
            )

    def _cam_highlight(self):
        self.w.stock_editor.tabs.set_setup(self.w.cam_editor.setup)
        if self.w.workflow != wf.CAM or self.w.placed is None:
            self.w.model_viewer.set_reference_geometry()
        if self.w.workflow != wf.CAM:
            self.w.model_viewer.set_tab_bounds([])
            self.w.viewer.set_tab_bounds([])
        # Scalar rate calculation is cheap; do not leave locked rate fields stale
        # while a large topology task is running in the compute process.
        if self.w.workflow == wf.CAM:
            op = self.w.cam_editor.operation()
            gi, _ = self.w.cam_editor.indices()
            tool = (
                next((t for t in self.w.cam_editor.tools if t.id == self.w.cam_editor.setup.groups[gi].tool_id), None)
                if gi is not None
                else None
            )
            if op and tool and self.w._machine():
                try:
                    data = resolve_cutting(self.w._machine(), tool, self.w.cam_editor.setup.stock, op)
                    self.w.cam_editor.cutter.cutting_summary.setText(data.summary())
                    self.w.cam_editor.cutter.set_calculated(asdict(data))
                    self.w.cam_editor.cutter.show_overrides(
                        operation_overrides(self.w._machine(), tool, self.w.cam_editor.setup.stock, op), skip=("end",)
                    )
                except ValueError as exc:
                    self.w.cam_editor.cutter.cutting_summary.setText(str(exc))
        self.w._cam_highlight_task = None
        self.w._cam_highlight_timer.stop()
        self.w.model_viewer.set_cam_selection()
        if self.w.workflow == wf.CAM and self.w.placed is not None:
            self.w._cam_highlight_timer.start()

    def _submit_cam_highlight(self):
        if self.w.workflow != wf.CAM or self.w.placed is None or self.w._worker is not None:
            return
        op = self.w.cam_editor.operation()
        context = None
        if op:
            gi, _ = self.w.cam_editor.indices()
            tool = next(
                (t for t in self.w.cam_editor.tools if t.id == self.w.cam_editor.setup.groups[gi].tool_id), None
            )
            context = {"tool": tool, "machine": self.w._machine()} if tool and self.w._machine() else None
        self.w._cam_highlight_task = self.w.compute.submit(
            "cam_highlight",
            (
                self.w.assembly,
                copy.deepcopy(op),
                copy.deepcopy(self.w.cam_editor.setup.stock),
                copy.deepcopy(context),
                copy.deepcopy(self.w.cam_editor.setup.tabs),
                copy.deepcopy(self.w.cam_editor.setup.reference_shapes),
                self.w.reference_editor.current().id if self.w.reference_editor.current() else None,
                self.w.cam_editor.setup.rotary,
            ),
        )
