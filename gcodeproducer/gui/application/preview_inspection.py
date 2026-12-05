"""PreviewInspection — layers, the playback cursor, the tool and material at it, features, legend and statistics."""

from __future__ import annotations

import numpy as np
import gcodeproducer.core.workflows as wf
from PyQt6.QtCore import QSignalBlocker, Qt
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QListWidgetItem,
    QTableWidgetItem,
)
from gcodeproducer.core.gcode.gcode_constants import FEATURE_TOOLTIPS, SOLID_KINDS
from gcodeproducer.core.gcode.features import feature_color, feature_label
from gcodeproducer.core.gcode.toolpath import format_duration
from gcodeproducer.core.cam.preview_tool import tool_solids
from gcodeproducer.gui.application.application_constants import LIVE_MATERIAL_BUDGET_S


class PreviewInspection:
    """The Preview: layers, the playback cursor, the tool and the material at it, features, legend and statistics.

    Owned by the main window (``window.inspection``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window

    def _reset_material_outputs(self):
        self.w.material_results = []
        self.w.material_live = None
        self.w.preview_tools = None
        self.w._tool_shown = None
        self.w.viewer.set_tool_solids(None)
        self.w.material_output.blockSignals(True)
        self.w.material_output.clear()
        self.w.material_output.addItem("No calculated material output")
        self.w.material_output.setEnabled(False)
        self.w.material_output.blockSignals(False)
        self.w.viewer.set_material_surface(None)
        self.w.viewer.set_info("")
        self.w.layer_slider.setEnabled(True)
        self.w.playback.setEnabled(True)

    def _on_view_state(self, _what):
        self.w.model_viewer.show_material = self.w.state.show_material
        self.w.model_viewer.update()

    def _on_material_output(self, index):
        if not 0 <= index < len(self.w.material_results):
            self.w.viewer.set_material_surface(None)
            return
        result = self.w.material_results[index]
        if result.live:
            # The material as it stands where the playback is: follows the cursor from here on.
            self.w.layer_slider.setEnabled(True)
            self.w.playback.setEnabled(True)
            self._update_live_material()
            self.w.viewer.set_info(f"{result.label} \u2022 material grid {result.resolution:.3f} mm")
            return
        self.w.viewer.set_material_surface(result.positions)
        last = result.last_layer
        if self.w.program is not None:
            self.w.set_mode("preview")
            if last < 0:
                # -1 means unlimited to the GL shader, not an empty range.
                self.w.state.set("view", layer_min=1, layer_max=0)
                self.w.playback.stop_play()
                self.w.layer_slider.setEnabled(False)
                self.w.playback.setEnabled(False)
                self.w.layer_lbl.setText("Initial stock")
                self.w.viewer.set_cursor(-1)
                self.w.viewer.set_selected(-1)
            else:
                self.w.layer_slider.setEnabled(True)
                self.w.playback.setEnabled(True)
                self.w.layer_slider.setValue(last)
                self._on_layer_slider(last)
        self.w.viewer.set_info(f"{result.label} • calculated material grid {result.resolution:.3f} mm")

    # viewer: layers / cursor
    def _setup_layers(self):
        nl = max(1, self.w.program.num_layers)
        self.w.layer_slider.blockSignals(True)
        self.w.layer_slider.setRange(0, nl - 1)
        self.w.layer_slider.setValue(nl - 1)
        self.w.layer_slider.blockSignals(False)
        self.w.playback.set_program(self.w.program, self.w.tp)

    def _on_layer_slider(self, v):
        self.w.playback.set_layer_max(v)

    def step_layer(self, d):
        if self.w.program is None:
            return
        self.w.playback.step_layer(d)

    def _apply_layers(self):
        self.w.playback.set_layer_max(self.w.playback.layer_max)

    def _on_layers(self, low, high):
        """Playback changed the visible layer range: viewer, vertical slider, label."""
        st = self.w.state
        st.layer_min, st.layer_max = low, high
        with QSignalBlocker(self.w.layer_slider):
            self.w.layer_slider.setValue(high)
        if self.w.program is not None:
            z = self.w.program.layer_z[high] if 0 <= high < len(self.w.program.layer_z) else None
            self.w.layer_lbl.setText(
                f"{high + 1} / {self.w.program.num_layers}" + (f"\nZ {z:.2f}" if z is not None else "")
            )
        st.changed.emit("view")

    def _live_material_shown(self):
        index = self.w.material_output.currentIndex()
        return (
            self.w.material_live is not None
            and 0 <= index < len(self.w.material_results)
            and bool(self.w.material_results[index].live)
        )

    def _update_live_material(self):
        """Show the material as it stands at the playback cursor (and as far along the next move as the tool is)."""
        if not self._live_material_shown() or self.w.program is None:
            return
        live = self.w.material_live
        if (
            live.seek(self.w.playback.cursor, self.w._live_head, LIVE_MATERIAL_BUDGET_S)
            or self.w.viewer.material_positions is None
        ):
            self.w.viewer.set_material_surface(live.surface())
        if live.pending:
            # A long way on from where the material stood (first shown, or a jump): the rest next time,
            # so the window keeps answering and the material is seen being cut up to the cursor.
            self.w._live_timer.start()

    def _on_head(self, xyz):
        self.w.viewer.set_playback_head(xyz)
        self.w._live_head = xyz
        if self._live_material_shown() and not self.w._live_timer.isActive():
            self.w._live_timer.start()

    def _show_tool_at(self, line):
        """Give the viewer the tool that cuts ``line`` (CAM), or none."""
        tool = None
        if self.w.preview_tools and self.w.program is not None and 0 <= line < len(self.w.program.lines):
            tool = (
                self.w.preview_tools["layers"].get(self.w.program.lines[line].layer) or self.w.preview_tools["fallback"]
            )
        key = None if tool is None else tuple(sorted((k, str(v)) for k, v in tool.items()))
        if key == self.w._tool_shown:
            return
        self.w._tool_shown = key

        self.w.viewer.set_tool_solids(None if tool is None else tool_solids(tool, self.w.preview_tools["chuck"]))

    def _on_cursor(self, line):
        self.w.viewer.set_cursor(line)
        self._show_tool_at(line)
        if self._live_material_shown() and not self.w._live_timer.isActive():
            self.w._live_timer.start()
        self.w.text_panel.show_line(line)
        self._update_status(line)

    def _on_viewer_pick(self, line):
        self.w.text_panel.show_line(line)
        self._update_status(line)
        self.w.dock_text.raise_()

    def _on_text_click(self, line):
        self.w.viewer.set_selected(line)
        self._update_status(line)

    def _on_text_activate(self, line):
        if self.w.tp is None:
            return
        self.w.playback.set_layer_max(int(self.w.tp.line_layer[line]), move_cursor=False)
        self.w.playback.set_cursor(line, follow=False)

    def _update_status(self, line):
        if self.w.program is None or not (0 <= line < len(self.w.program.lines)):
            return
        ln = self.w.program.lines[line]
        x, y, z = self.w.tp.line_pos[line] if len(self.w.tp.line_pos) else (0, 0, 0)
        parts = [
            f"Line {line + 1}: {ln.text[:70]}",
            f"layer {ln.layer + 1}",
            feature_label(ln.feature),
            f"X{x:.2f} Y{y:.2f} Z{z:.2f}",
        ]
        f = ln.get("F")
        if f is not None:
            parts.append(f"F{f:g} ({f / 60:.1f} mm/s)")
        self.w.status_line.setText("   |   ".join(parts))

    def _on_ortho(self, v):
        self.w.camera.ortho = v
        self.w.camera.changed.emit()

    # view panel
    def _on_color_mode(self, _i):
        if self.w.color_combo.currentData() is None:
            return
        self.w.state.set("colors", color_mode=self.w.color_combo.currentData())
        self._update_legend()

    def _update_legend(self):
        mode = self.w.state.color_mode
        if mode == "speed" and self.w.tp is not None:
            lo, hi = self.w.state.feed_range(self.w.tp)
            if self.w.workflow == wf.CAM:
                self.w.legend.setText(f"Feed: blue = {lo:.0f} \u2026 red = {hi:.0f} mm/min")
            else:
                self.w.legend.setText(f"Speed: blue = {lo / 60:.0f} \u2026 red = {hi / 60:.0f} mm/s")
        elif mode == "engagement" and self.w.workflow == wf.CAM:
            self.w.legend.setText("Estimated radial engagement: blue = 0%, red = 100%. Full slots are hand-neutral.")
        elif mode == "power":
            self.w.legend.setText(
                "Laser power: blue = off \u2026 red = the operation's Max power. Moves are drawn at the bottom of "
                "what they burn: the pass's depth, or the model where it is above that."
            )
        elif mode == "layer":
            self.w.legend.setText("Layer: blue = first \u2026 red = last")
        else:
            self.w.legend.setText("")

    def _refresh_feature_list(self):
        tp = self.w.tp
        self.w.feature_list.blockSignals(True)
        self.w.feature_list.clear()
        if tp is not None:
            solid = np.isin(tp.kind, SOLID_KINDS)
            present = set(np.unique(tp.feature[solid]).tolist())
            features = [f for k, f in enumerate(tp.feature_names) if k in present]
            if tp.machine == wf.FDM and "bridge" not in features:
                item = QListWidgetItem("Bridge (none in this slice)")
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                item.setToolTip(
                    "No bridge paths were generated. Check Bridging on the selected FDM material and re-slice."
                )
                self.w.feature_list.addItem(item)
            for f in features:
                it = QListWidgetItem(feature_label(f))
                if f in FEATURE_TOOLTIPS:
                    it.setToolTip(FEATURE_TOOLTIPS[f])
                pm = QPixmap(14, 14)
                r, g, b = feature_color(f)
                pm.fill(QColor(int(r * 255), int(g * 255), int(b * 255)))
                it.setIcon(QIcon(pm))
                it.setData(Qt.ItemDataRole.UserRole, f)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(
                    Qt.CheckState.Unchecked if f in self.w.state.hidden_features else Qt.CheckState.Checked
                )
                self.w.feature_list.addItem(it)
        self.w.feature_list.blockSignals(False)

    def _on_feature_toggled(self, it):
        f = it.data(Qt.ItemDataRole.UserRole)
        hidden = set(self.w.state.hidden_features)
        if it.checkState() == Qt.CheckState.Checked:
            hidden.discard(f)
        else:
            hidden.add(f)
        self.w.state.set("colors", hidden_features=hidden)

    def _update_stats(self):
        prog, tp = self.w.program, self.w.tp
        st = tp.stats
        rows = [
            ("Workflow", wf.label(self.w.workflow)),
            ("Machine", self.w.cb_machine.currentText()),
            (
                (
                    "CAM setup",
                    f"{len(self.w.cam_editor.setup.groups)} tool changes, "
                    f"{sum(len(g.operations) for g in self.w.cam_editor.setup.groups)} operations",
                )
                if self.w.workflow == wf.CAM
                else (
                    "Process",
                    self.w.cb_process.currentText() + (" (modified)" if self.w.dirty[self.w.workflow] else ""),
                )
            ),
            ("Layers", str(st.get("layers", prog.num_layers))),
            ("Lines", f"{st.get('lines', len(prog.lines)):,}"),
            (
                "Est. time" if self.w.workflow == wf.FDM else "Est. time (no accel.)",
                format_duration(st.get("est_time_s", 0)),
            ),
        ]
        if self.w.workflow == wf.FDM:
            mat = self.w._consumable("material")
            fil = self.w._filament_mm
            rows.append(("Filament", f"{fil / 1000:.2f} m"))
            if mat is not None:
                d = mat.get("filament_diameter", 1.75)
                grams = fil * np.pi * (d / 2) ** 2 / 1000.0 * mat.get("density", 1.24)
                rows.append(("Filament weight", f"{grams:.1f} g"))
            rows.append(("Retractions", f"{st.get('retractions', 0):,}"))
        rows += [
            ("Print / cut length", f"{st.get('print_length_mm', 0) / 1000:.2f} m"),
            ("Travel length", f"{st.get('travel_length_mm', 0) / 1000:.2f} m"),
            ("Bounds min", ", ".join(f"{v:g}" for v in st.get("bounds_min", []))),
            ("Bounds max", ", ".join(f"{v:g}" for v in st.get("bounds_max", []))),
        ]
        self.w.info_table.setRowCount(len(rows))
        for r, (k, val) in enumerate(rows):
            self.w.info_table.setItem(r, 0, QTableWidgetItem(k))
            self.w.info_table.setItem(r, 1, QTableWidgetItem(val))
        self.w.info_table.resizeColumnsToContents()
