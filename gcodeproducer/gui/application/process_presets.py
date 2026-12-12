"""ProcessPresets — select, save, rename, import and export process presets, and the dirty marker."""

from __future__ import annotations

import gcodeproducer.core.workflows as wf
from PyQt6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QMessageBox,
)
from gcodeproducer.core.pipeline.slice_pipeline import SlicePipeline
from gcodeproducer.core.libraries.process_preset import ProcessPreset
from gcodeproducer.gui.editors.pipeline_dialog import PipelineDialog
from gcodeproducer.core.fdm.value_overrides import process_overrides
from gcodeproducer.stages.fdm.fdm_emit import FDMEmit


class ProcessPresets:
    """Process presets of the active workflow: select, save, rename, import and export, and the dirty marker.

    Owned by the main window (``window.presets``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window

    def _show_process_overrides(self):
        """Orange process settings the selected machine caps (FDM speeds, acceleration)."""

        editor = getattr(self.w, "process_editor", None)
        if editor is None:
            return
        machine = self.w._machine()
        step = editor.pipeline.step("fdm_emit") if editor.pipeline is not None else None
        if step is None or machine is None or self.w.workflow != wf.FDM:
            editor.show_overrides({})
            return

        editor.show_overrides(process_overrides(FDMEmit.resolve(step.params), machine))

    # process (workflow options)
    def _preset_pipeline(self, w) -> SlicePipeline:
        pid = self.w.process_id[w]
        if pid:
            try:
                return self.w.libset.processes.get(pid).slice_pipeline()
            except KeyError:
                pass
        return SlicePipeline.default(w)

    def _reload_processes(self):
        self.w._loading = True
        self.w.cb_process.clear()
        for p in sorted(self.w.libset.processes.all(self.w.workflow), key=lambda p: p.name.lower()):
            self.w.cb_process.addItem(p.name, p.id)
        session_name = self.w.session_process_names.get(self.w.workflow)
        if session_name:
            self.w.cb_process.insertItem(0, f"{session_name} (session)", None)
        if self.w.cb_process.count() == 0:
            self.w.cb_process.addItem("(default \u2014 not saved)", None)
        i = self.w.cb_process.findData(self.w.process_id[self.w.workflow])
        self.w.cb_process.setCurrentIndex(max(0, i))
        self.w._loading = False
        self.w.process_id[self.w.workflow] = self.w.cb_process.currentData()

    def _on_process_combo(self, _i=0):
        if self.w._loading:
            return
        new = self.w.cb_process.currentData()
        if new == self.w.process_id[self.w.workflow]:
            return
        if not self._confirm_discard():
            self.w._loading = True
            self.w.cb_process.setCurrentIndex(max(0, self.w.cb_process.findData(self.w.process_id[self.w.workflow])))
            self.w._loading = False
            return
        self.select_process(new)

    def report_left_out(self, pipeline):
        """Tell the user (Messages and the log) of settings saved in a process that are no longer read."""
        notes = pipeline.left_out()
        if notes:
            self.w.messages.add("warning", "\n".join(notes), "Saved process settings not read")
            for note in notes:
                self.w.log(note)

    def select_process(self, pid):
        """Load a saved process into the editor (discarding unsaved edits)."""
        self.w.process_id[self.w.workflow] = pid
        self.w.pipelines[self.w.workflow] = self._preset_pipeline(self.w.workflow)
        self.report_left_out(self.w.pipelines[self.w.workflow])
        self.w.dirty[self.w.workflow] = False
        self.w._loading = True
        self.w.cb_process.setCurrentIndex(max(0, self.w.cb_process.findData(pid)))
        self.w._loading = False
        self.w.process_editor.set_pipeline(self.w.pipelines[self.w.workflow])
        self._show_process_overrides()
        self._update_dirty()
        self.w.slicing._set_stale()

    def _confirm_discard(self) -> bool:
        if not self.w.dirty[self.w.workflow]:
            return True
        r = QMessageBox.question(
            self.w,
            "Unsaved process changes",
            "The current process has unsaved changes. Save them first?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
        )
        if r == QMessageBox.StandardButton.Save:
            return self.process_save()
        return r == QMessageBox.StandardButton.Discard

    def _show_seam_target(self, xy):
        self.w.model_viewer.set_seam_target(xy if self.w.workflow == wf.FDM else None)

    def _pick_seam_target(self):
        if self.w.workflow != wf.FDM or self.w.model_viewer.seam_target is None:
            return
        self.w.set_mode("prepare")
        self.w.b_face.setChecked(False)
        self.w.supports._end_block_tools()
        self.w.model_viewer.set_seam_pick(True)
        self.w.model_viewer.setFocus()

    def _mark_dirty(self):
        self.w.dirty[self.w.workflow] = True
        self._update_dirty()
        self.w.slicing._set_stale()

    def _update_dirty(self):
        d = self.w.dirty[self.w.workflow]
        self.w.lbl_dirty.setText("\u25cf modified" if d else "")
        self.w.b_prevert.setEnabled(d)

    def _current_preset(self):
        pid = self.w.process_id[self.w.workflow]
        try:
            return self.w.libset.processes.get(pid) if pid else None
        except KeyError:
            return None

    def process_save(self) -> bool:
        preset = self._current_preset()
        if preset is None:
            return self.process_save_as()
        preset.set_pipeline(self.w.pipelines[self.w.workflow])
        self.w.libset.processes.save_all()
        self.w.dirty[self.w.workflow] = False
        self._update_dirty()
        self.w.statusBar().showMessage(f"Saved process '{preset.name}'", 4000)
        return True

    def process_save_as(self, *, name: str | None = None) -> bool:
        if name is None:
            cur = self._current_preset()
            name, ok = QInputDialog.getText(
                self.w, "Save process as", "Name:", text=(cur.name + " copy") if cur else ""
            )
            if not ok or not name.strip():
                return False
        preset = ProcessPreset(name.strip(), self.w.workflow, pipeline=self.w.pipelines[self.w.workflow].to_dict())
        self._add_preset(preset)
        return True

    def _add_preset(self, preset: ProcessPreset):
        base, n = preset.id, 2
        while preset.id in self.w.libset.processes.ids():
            preset.id = f"{base}-{n}"
            n += 1
        self.w.libset.processes.add(preset)
        self.w.libset.processes.save_all()
        self.w.process_id[self.w.workflow] = preset.id
        self.w.dirty[self.w.workflow] = False
        self._reload_processes()
        self._update_dirty()
        self.w.statusBar().showMessage(f"Saved process '{preset.name}'", 4000)

    def process_revert(self):
        self.select_process(self.w.process_id[self.w.workflow])

    def process_rename(self):
        preset = self._current_preset()
        if preset is None:
            return
        name, ok = QInputDialog.getText(self.w, "Rename process", "Name:", text=preset.name)
        if ok and name.strip():
            preset.name = name.strip()
            self.w.libset.processes.save_all()
            self._reload_processes()

    def process_delete(self):
        preset = self._current_preset()
        if preset is None:
            return
        if (
            QMessageBox.question(self.w, "Delete process", f"Delete process '{preset.name}'?")
            != QMessageBox.StandardButton.Yes
        ):
            return
        self.w.libset.processes.remove(preset.id)
        rest = self.w.libset.processes.all(self.w.workflow)
        self.w.process_id[self.w.workflow] = rest[0].id if rest else None
        self._reload_processes()
        self.select_process(self.w.process_id[self.w.workflow])

    def process_import(self):
        path, _ = QFileDialog.getOpenFileName(self.w, "Import process", "", "Process (*.json)")
        if not path:
            return
        try:
            preset = ProcessPreset.import_file(path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.w.notify("import_failed", "error", "Import failed", str(exc))
            return
        if not self._confirm_discard():
            return
        if preset.workflow != self.w.workflow:
            self.w.cb_workflow.setCurrentIndex(self.w.cb_workflow.findData(preset.workflow))
        self._add_preset(preset)
        self.select_process(preset.id)
        self.w.log(f"Imported process '{preset.name}' from {path}")

    def process_export(self):
        cur = self._current_preset()
        name = cur.name if cur else "process"
        path, _ = QFileDialog.getSaveFileName(self.w, "Export process", f"{name}.json", "Process (*.json)")
        if path:
            ProcessPreset(name, self.w.workflow, pipeline=self.w.pipelines[self.w.workflow].to_dict()).export_file(path)
            self.w.statusBar().showMessage(f"Exported process to {path}", 4000)

    def edit_pipeline(self):
        dlg = PipelineDialog(self.w.pipelines[self.w.workflow], self.w)
        if dlg.exec():
            self.w.pipelines[self.w.workflow] = dlg.pipeline
            self.w.process_editor.set_pipeline(dlg.pipeline)
            self._show_process_overrides()
            self._mark_dirty()
