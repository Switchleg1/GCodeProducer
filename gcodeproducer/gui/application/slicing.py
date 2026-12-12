"""Slicing — slicing in the compute process: starting and cancelling, the result, stale output and saving G-code."""

from __future__ import annotations

import copy
import time
import numpy as np
import gcodeproducer.core.workflows as wf
from pathlib import Path
from PyQt6.QtWidgets import (
    QFileDialog,
)
from gcodeproducer.core.geometry.mesh import Mesh
from gcodeproducer.core.pipeline.slice_pipeline import SlicePipeline
from gcodeproducer.core.jobs.placement import bed_rect, fits
from gcodeproducer.core.jobs.session import build_job
from gcodeproducer.core.gcode.toolpath import format_duration
from gcodeproducer.core.gcode.slice_summary import slice_summary
from gcodeproducer.core.fdm.plate_model import PlateModel
from gcodeproducer.core.fdm.plate import overlapping_bounds
from gcodeproducer.core.fdm.plate_clearance_error import PlateClearanceError
from gcodeproducer.core.fdm.print_order import order_text
from gcodeproducer.core.fdm.sequential import check_placements
import gc
from gcodeproducer.core.cam.material_output import MaterialOutput


class Slicing:
    """Slicing in the compute process: starting and cancelling, the result, stale output and saving G-code.

    Owned by the main window (``window.slicing``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window

    def _set_stale(self):
        self.w._face_task = None
        if hasattr(self.w, "history"):
            self.w.history.schedule()
        if self.w.workflow == wf.CAM and self.w.material_results:
            self.w.inspection._reset_material_outputs()
        if self.w.program is not None and not self.w.stale:
            self.w.stale = True
            self._update_stale_label()

    def _update_stale_label(self):
        if self.w.program is not None and self.w.stale:
            self.w.stale_lbl.setText("\u26a0 Preview is out of date \u2014 press Slice")
        elif self.w.program is None and self.w.mesh is not None:
            self.w.stale_lbl.setText("Press Slice (Ctrl+R) to generate the tool path")
        else:
            self.w.stale_lbl.setText("")

    # slicing
    def _update_enabled(self):
        self.w.plate._update_model_buttons()
        busy = self.w._worker is not None
        ok = self.w.mesh is not None and self.w._machine() is not None
        # while slicing the Slice button cancels
        self.w.slice_btn.setEnabled(ok or busy)
        self.w.slice_btn.setText(
            "\u25a0  Cancel" if busy else ("\u25b6  Generate paths" if self.w.workflow == wf.CAM else "\u25b6  Slice")
        )
        self.w.slice_btn.setToolTip("Stop generation" if busy else "Generate toolpaths (Ctrl+R)")
        self.w.act_slice.setEnabled(ok and not busy)
        self.w.cam_editor.setEnabled(not busy)
        self.w.cb_workflow.setEnabled(not busy)
        self.w.cb_rotary.setEnabled(not busy)
        self.w.cb_machine.setEnabled(not busy)
        self.w.stock_editor.setEnabled(not busy)
        self.w.reference_editor.setEnabled(not busy)
        self.w.modifier_editor.setEnabled(not busy)
        self.w.save_btn.setEnabled(self.w.program is not None and not busy)
        self.w.act_save.setEnabled(self.w.program is not None and not busy)
        self.w.act_preview.setEnabled(self.w.program is not None)
        self.w.act_place_face.setEnabled(self.w.mesh is not None and not busy)
        self._update_stale_label()

    def run_slice(self):
        if self.w._worker is not None:  # the button reads 'Cancel' while slicing
            self.cancel_slice()
            return
        self.w.playback.stop_play()
        if self.w.mesh is None:
            self.w.notify("no_model", "warning", "No model", "Import a model first.")
            return
        machine = self.w._machine()
        if machine is None:
            self.w.notify(
                "no_machine", "warning", "No machine", "Create a machine for this workflow (Libraries\u2026)."
            )
            return
        kw = {}
        if self.w.workflow == wf.FDM:
            kw["material"] = self.w._consumable("material")
            kw["nozzle"] = self.w._consumable("nozzle")
            self.w.plate._remember_plate_model()
            if len(self.w.plate_models) > 1:
                placed_models = [m.placement.apply(m.mesh, self.w.plate._auto_xy()) for m in self.w.plate_models]
                if self.w.pipelines[wf.FDM].print_by_model:
                    try:
                        check_placements(machine, placed_models)
                    except PlateClearanceError as exc:
                        self._clearance_warning(str(exc))
                        return
                elif overlapping_bounds(placed_models) and not self.w.notify(
                    "plate_overlap",
                    "warning",
                    "Models may overlap",
                    "Model bounds overlap. Intersecting models are not merged. Slice anyway?",
                    question=True,
                    default_no=True,
                ):
                    return

                kw["plate_models"] = [
                    PlateModel(
                        m.path,
                        m.mesh,
                        copy.deepcopy(m.placement),
                        copy.deepcopy(m.blocks),
                        copy.deepcopy(m.support),
                        m.persistent,
                        copy.deepcopy(m.modifiers),
                    )
                    for m in self.w.plate_models
                ]
        else:
            kw["tools"] = self.w.libset.consumables_for(machine, "tool")
            kw["cam_setup"] = copy.deepcopy(self.w.cam_editor.setup)
        if self.w.workflow == wf.CAM and len(self.w.plate_models) > 1:
            self.w.plate._remember_plate_model()
            placed_models = [m.placement.apply(m.mesh, self.w.plate._auto_xy()) for m in self.w.plate_models]
            kw["plate_models"] = [copy.copy(m) for m in self.w.plate_models]
            for model in kw["plate_models"]:
                model.placement = copy.deepcopy(model.placement)
        mesh = Mesh(self.w.mesh.vertices.copy(), self.w.mesh.triangles)  # stages may move the mesh
        placed = self.w.placement.apply(mesh, self.w.plate._auto_xy())
        if not all(
            fits(m, bed_rect(machine, self.w.workflow)) for m in (placed_models if "plate_models" in kw else [placed])
        ):
            if not self.w.notify(
                "outside_volume",
                "warning",
                "Outside the build volume",
                "The model does not fit inside the machine's build volume.\nSlice anyway?",
                question=True,
            ):
                return
        try:
            job = build_job(
                self.w.workflow,
                machine,
                mesh=mesh,
                model_path=self.w.model_path,
                placement=copy.deepcopy(self.w.placement),
                support_blocks=copy.deepcopy(self.w.blocks),
                support=copy.deepcopy(self.w.model_support) if self.w.workflow == wf.FDM else None,
                preferences=dict(self.w.preferences),
                **kw,
            )
        except ValueError as exc:
            self.w.notify("cannot_slice", "error", "Cannot slice", str(exc))
            return
        if self.w.workflow == wf.FDM:  # (one model; with several, each model's own come from the plate)
            job.infill_modifiers = copy.deepcopy(self.w.modifiers)
        pipe = (
            SlicePipeline.default(wf.CAM)
            if self.w.workflow == wf.CAM
            else copy.deepcopy(self.w.pipelines[self.w.workflow])
        )
        detail = (
            f"{len(self.w.cam_editor.setup.groups)} tool-change groups"
            if self.w.workflow == wf.CAM
            else f"process '{self.w.cb_process.currentText()}'{' *modified*' if self.w.dirty[self.w.workflow] else ''}"
        )
        self.w.log(f"Slicing {Path(self.w.model_path).name} ({wf.short(self.w.workflow)}, {machine.name}, {detail})")
        self.w._t0 = time.perf_counter()
        self.w._worker = self.w.compute.submit("slice", (job, pipe))
        self.w.progress.setValue(0)
        self.w.progress.setVisible(True)
        self.w.statusBar().showMessage("Slicing\u2026")
        self._update_enabled()

    def cancel_slice(self):
        if self.w._worker is None:
            return
        self.w._worker = None
        self.w._blocks_task = None
        self.w.compute.cancel()
        self.w.progress.setVisible(False)
        self.w.statusBar().showMessage("Slicing cancelled", 4000)
        self.w.log("Slicing cancelled")
        self._update_enabled()
        self.w.supports._update_blocks_busy()

    # ---------------------------------------------------- compute messages
    def _on_compute_log(self, tid, msg):
        if tid in (self.w._worker, self.w._blocks_task):
            self.w.log(msg)

    def _on_compute_progress(self, tid, f):
        if tid == self.w._worker:
            self.w.progress.setValue(int(f * 100))

    def _on_compute_done(self, tid, result):
        if tid == self.w._face_task:
            self.w._face_task = None
            if result is not None and self.w.b_face.isChecked():
                self.w.placing._on_face_clicked(result)
            return
        if tid == self.w._cam_pick_task:
            self.w._cam_pick_task = None
            if self.w.workflow == wf.CAM:
                if getattr(self.w, "_cam_pick_kind", "").startswith("tab"):
                    self.w.stock_editor.tabs.accept_pick(result)
                elif self.w.cam_editor.operation() is self.w._cam_pick_operation:
                    self.w.cam_editor.accept_pick(result)
            return
        if tid == self.w._cam_highlight_task:
            self.w._cam_highlight_task = None
            if self.w.workflow == wf.CAM:
                self.w.model_viewer.set_cam_selection(
                    result["faces"],
                    result["edges"],
                    result.get("stock_faces", []),
                    result.get("stock_edges", []),
                    result.get("reference_edges", []),
                )
                self.w.model_viewer.set_reference_geometry(
                    result.get("reference_geometry", []),
                    result.get("reference_focus", []),
                    result.get("reference_selection_fill", []),
                    result.get("reference_focus_fill", []),
                )
                self.w.model_viewer.set_tab_bounds(result.get("tabs", []))
                bounds = result.get("tabs", [])
                stock = self.w.cam_editor.setup.stock
                if stock.allocated and self.w._machine() and self.w._machine().get("cam_z0_at_bed", False):
                    shift = np.array([0.0, 0.0, stock.height - stock.top])
                    bounds = [(lo + shift, hi + shift) for lo, hi in bounds]
                self.w.viewer.set_tab_bounds(bounds)
                if result.get("tab_error"):
                    self.w.stock_editor.tabs.status.setText(result["tab_error"])
                else:
                    self.w.stock_editor.tabs.status.setText(
                        f"{len(result.get('tabs', []))} enabled holding tabs. "
                        + (
                            "Each is a rod on the turning axis; use Place tabs and click the part to add more."
                            if self.w.stock_editor.tabs.rotary
                            else "Height is measured from stock bottom; use Place tabs and click side walls to add "
                            "more."
                        )
                    )
                self.w.cam_editor.cutter.depth_summary.setText(result["depths"])
                self.w.cam_editor.cutter.cutting_summary.setText(result.get("cutting", ""))
                self.w.cam_editor.cutter.set_calculated(result.get("cutting_values", {}))
                if "overrides" in result:
                    self.w.cam_editor.cutter.show_overrides(result["overrides"])
            return
        if tid == self.w._worker:
            self._slice_done(result)
        elif tid == self.w._blocks_task:
            self.w.supports._blocks_done(result)

    def _on_compute_failed(self, tid, tb):
        if tid == self.w._face_task:
            self.w._face_task = None
            self.w.log(tb)
            self.w.statusBar().showMessage("Face selection failed; see Log", 5000)
            return
        if tid in (self.w._cam_pick_task, self.w._cam_highlight_task):
            self.w._cam_pick_task = self.w._cam_highlight_task = None
            self.w.log(tb)
            self.w.statusBar().showMessage("CAM selection failed; see log", 5000)
            return
        if tid == self.w._worker:
            self._slice_failed(tb)
        elif tid == self.w._blocks_task:
            self.w._blocks_task = None
            self.w.supports._update_blocks_busy()
            self.w.log(tb)
            self.w.notify("auto_generate_failed", "error", "Auto-generate failed", tb.strip().splitlines()[-1])

    def _clearance_warning(self, error):
        """No sequential program was generated; disabling the pop-up does not bypass the check."""
        self._set_stale()
        self._update_enabled()
        self.w.notify("plate_clearance", "warning", "Print by model: clearance", error)

    def _slice_done(self, out):
        self.w.progress.setVisible(False)
        self.w._worker = None
        if out.clearance_error:
            self._clearance_warning(out.clearance_error)
            return
        if out.program is None:
            self.w.log("The pipeline produced no G-code (is an output stage enabled?)")
            self._update_enabled()
            return
        if out.model_order:
            self.w.messages.add("info", order_text(out.model_order), "Print by model")
        warnings = out.warnings
        self.w.cam_warnings = warnings if out.program.machine == wf.CAM else []
        # Prepare already has its setup-frame tabs; the worker returns machine-frame bounds.
        self.w.viewer.set_tab_bounds(out.tab_bounds)
        self.w.program, self.w.tp = out.program, out.toolpath
        self.w._filament_mm = out.filament_mm
        # a big program is ~1M Python objects; Python's periodic full garbage collection
        # would scan them all (~0.2 s UI pauses). Freeze them out of the collector - they
        # hold no reference cycles, so they are still freed when the next slice replaces them.

        gc.freeze()
        tp = self.w.tp
        self.w.viewer.set_toolpath(tp)  # camera unchanged: same view as Prepare
        self.w.text_panel.set_program(self.w.program)
        self.w.stale = False
        self.w.set_mode("preview")
        self.w.inspection._setup_layers()
        self.w.material_results = list(out.material_results or [])
        self.w.material_live = out.material_live
        self.w.preview_tools = out.preview_tools
        self.w._tool_shown = None
        if self.w.material_live is not None and self.w.material_results:
            self.w.material_results.insert(
                0,
                MaterialOutput("At the playback position", -1, None, self.w.material_results[0].resolution, live=True),
            )
        self.w.material_output.blockSignals(True)
        self.w.material_output.clear()
        for result in self.w.material_results:
            self.w.material_output.addItem(result.label)
        if not self.w.material_results:
            self.w.material_output.addItem("No calculated material output")
        self.w.material_output.setCurrentIndex(
            0 if self.w.material_live is not None else max(0, len(self.w.material_results) - 1)
        )
        self.w.material_output.setEnabled(bool(self.w.material_results))
        self.w.material_output.blockSignals(False)
        self.w.inspection._show_tool_at(self.w.playback.cursor if self.w.program is not None else -1)
        self.w.inspection._on_material_output(self.w.material_output.currentIndex())
        self.w.inspection._refresh_feature_list()
        self.w.inspection._update_stats()
        self.w.inspection._update_legend()
        self._update_enabled()
        dt = time.perf_counter() - self.w._t0
        self.w.statusBar().showMessage(
            f"Sliced in {dt:.1f}s \u2014 {self.w.program.num_layers} layers, "
            f"{len(self.w.program.lines):,} lines, "
            f"est. {format_duration(tp.stats.get('est_time_s', 0))}",
            8000,
        )
        summary = slice_summary(self.w.program, tp, dt)
        self.w.messages.add("info", summary, "Slice")
        self.w.log_view.appendPlainText(f"[{time.strftime('%H:%M:%S')}] INFO: Slice: {summary}")

        for warning in self.w.cam_warnings:
            self.w.messages.add("warning", warning, "CAM")
        if self.w.cam_warnings:
            self.w.notify(
                "cam_warnings",
                "warning",
                "CAM material / engagement warnings",
                "\n".join(self.w.cam_warnings[:15])
                + "\n\nFlagged moves are coloured Conflict / Collision in Feature colour mode. Review the toolpath "
                + "and full log before machining; these checks are approximate 2.5D, not a full collision simulation.",
                record=False,
            )

        if warnings and self.w.program.machine == wf.FDM:
            self.w.notify("fdm_mesh_warnings", "warning", "FDM mesh warning", "\n".join(warnings), record=False)

    def _slice_failed(self, tb):
        self.w.progress.setVisible(False)
        self.w._worker = None
        self._update_enabled()
        self.w.log(tb)
        self._update_enabled()
        self.w.notify("slice_failed", "error", "Slice failed", tb.strip().splitlines()[-1])

    def save_gcode(self):
        program = self.w.program
        if program is None:
            return
        is_cam = program.machine == wf.CAM
        if self.w.stale and not self.w.notify(
            "cam_stale_export",
            "warning",
            "Save out-of-date G-code?",
            "The preview was generated before your latest changes. Saving now writes the previous G-code unchanged. "
            "To use or check the current setup, regenerate first. Save the previous G-code anyway?",
            question=True,
            default_no=True,
        ):
            return
        if (
            is_cam
            and self.w.cam_warnings
            and not self.w.notify(
                "cam_warnings_export",
                "warning",
                "Export with CAM warnings?",
                "The generated G-code has CAM warnings. Review the details in Messages. Save it anyway?",
                question=True,
                default_no=True,
            )
        ):
            return
        ext = ".nc" if is_cam else ".gcode"
        base = Path(self.w.model_path).with_suffix(ext) if self.w.model_path else Path("out" + ext)
        if is_cam and self.w.cam_editor.setup.two_sided:
            base = base.with_name(f"{base.stem}_side{self.w.cam_editor.setup.side.upper()}{ext}")
        path, _ = QFileDialog.getSaveFileName(self.w, "Save G-code", str(base), "G-code (*.gcode *.nc *.g *.tap)")
        if path:
            written = program.save(path)
            if len(written) > 1:
                self.w.statusBar().showMessage(f"Saved {len(written)} files, one per tool", 8000)
                self.w.log("Manual tool changes: saved one file per tool, in order:\n  " + "\n  ".join(written))
            else:
                self.w.statusBar().showMessage(f"Saved {path}", 5000)
                self.w.log(f"Saved {path}")
