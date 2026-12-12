"""SupportBlocks — fDM support settings of the model and its manual support blocks."""

from __future__ import annotations

import copy
import gcodeproducer.core.plugins.discovery as plugins
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.fdm.support_block import SupportBlock
from gcodeproducer.core.fdm.vertical_rays import VerticalRays
from gcodeproducer.core.fdm.support import (
    block_at as support_block_at,
    generate_blocks as support_generate,
)


class SupportBlocks:
    """FDM support settings of the model and its manual support blocks.

    Owned by the main window (``window.supports``). The widgets and the state it works on are
    the window's, reached through ``self.w``.
    """

    def __init__(self, window):
        self.w = window
        self._rays = self._rays_for = None  # VerticalRays of the placed model (Place blocks), and that model

    def _support_step(self):
        """The process' support step (printing style only)."""
        return self.w.pipelines[self.w.workflow].step("fdm_support") if self.w.workflow == wf.FDM else None

    def _support_mode(self) -> str:
        return self.w.model_support.mode if self.w.workflow == wf.FDM else "none"

    # --------------------------------------------------------------- support
    def _sync_support_controls(self):
        """Show the model's support settings (they belong to the model, not the process)."""
        ms = self.w.model_support
        self.w.model_options.setCurrentIndex(0 if self.w.workflow == wf.FDM else 1)
        self.w.support_box.setVisible(self.w.workflow == wf.FDM)
        self.w.stock_editor.setVisible(self.w.workflow == wf.CAM)
        self.w.stock_editor.auto.setEnabled(self.w.mesh is not None)
        self.w.reference_editor.setVisible(self.w.workflow == wf.CAM)
        self.w.reference_editor.setEnabled(self.w.mesh is not None)
        self.w.modifier_editor.setVisible(self.w.workflow == wf.FDM)
        self.w.modifier_editor.setEnabled(self.w.mesh is not None)
        self.w.modifier_editor.set_modifiers(self.w.modifiers)
        if self.w.workflow != wf.FDM:
            self.w.modifier_editor.end_mode()
            self.w.model_viewer.set_modifiers()
        self.w.docks._fit_model_options()
        self.w.support_box.setEnabled(self.w.workflow == wf.FDM)
        widgets = (self.w.cb_support, self.w.sp_overhang, self.w.sp_extend, self.w.sp_fill_holes)
        for w in widgets:
            w.blockSignals(True)
        self.w.cb_support.setCurrentIndex(max(0, self.w.cb_support.findData(ms.mode)))
        self.w.sp_overhang.setValue(ms.overhang_angle)
        self.w.sp_extend.setValue(ms.extend)
        self.w.sp_fill_holes.setValue(ms.fill_holes)
        for w in widgets:
            w.blockSignals(False)
        self.w.blocks_box.setVisible(self._support_mode() == "blocks")
        if self._support_mode() != "blocks":
            self._end_block_tools()
        self._update_blocks_hint()

    def _support_changed(self):
        """Model > Support edited: model state only - the process is untouched."""
        self.w.placing._save_placement()
        self._sync_support_controls()
        self.w._update_scene()
        self.w.slicing._set_stale()

    def _on_support_combo(self, _i=0):
        self.w.model_support.mode = self.w.cb_support.currentData()
        self._support_changed()

    def _on_fill_holes_spin(self, v):
        self.w.model_support.fill_holes = float(v)
        self._support_changed()

    def _on_extend_spin(self, v):
        self.w.model_support.extend = float(v)
        self._support_changed()

    def _on_overhang_spin(self, v):
        self.w.model_support.overhang_angle = float(v)
        self._support_changed()

    # ---------------------------------------------------------- support blocks
    def _blocks_changed(self, keep_row=True):
        self._refresh_block_list(keep=keep_row)
        self.w.placing._save_placement()
        self.w._update_scene()
        self.w.slicing._set_stale()

    def _refresh_block_list(self, keep: bool = False):
        row = self.w.sel_block if keep else min(self.w.sel_block, len(self.w.blocks) - 1)
        self.w.lst_blocks.blockSignals(True)
        self.w.lst_blocks.clear()
        for k, blk in enumerate(self.w.blocks):
            w, d, h = blk.size
            cx, cy = blk.center
            self.w.lst_blocks.addItem(
                f"Block {k + 1}:  {w:.1f} \u00d7 {d:.1f} \u00d7 {h:.1f} mm  at ({cx:.1f}, {cy:.1f}, Z{blk.z0:.1f})"
            )
        self.w.sel_block = row if 0 <= row < len(self.w.blocks) else -1
        self.w.lst_blocks.setCurrentRow(self.w.sel_block)
        self.w.lst_blocks.blockSignals(False)
        self._sync_block_spins()
        self._update_blocks_hint()

    def _update_blocks_hint(self):
        if not hasattr(self.w, "lbl_blocks_hint"):
            return
        if not self.w.blocks:
            txt = (
                "No blocks \u2014 click Auto-generate, or Place blocks and click under the model. "
                "Support is only generated inside blocks, where the model is above."
            )
        else:
            txt = "Click a block in the view to select it, drag to move it, Delete or Remove blocks removes it."
        self.w.lbl_blocks_hint.setText(txt)

    def _sync_block_spins(self):
        blk = self.w.blocks[self.w.sel_block] if 0 <= self.w.sel_block < len(self.w.blocks) else None
        self.w.block_edit.setEnabled(blk is not None)
        if blk is None:
            return
        (cx, cy), (w, d, h) = blk.center, blk.size
        for key, val in (("cx", cx), ("cy", cy), ("z0", blk.z0), ("w", w), ("d", d), ("h", h)):
            sb = self.w.sp_block[key]
            sb.blockSignals(True)
            sb.setValue(val)
            sb.blockSignals(False)

    def _on_block_row(self, row):
        self.w.sel_block = row
        self._sync_block_spins()
        self.w.model_viewer.set_blocks(self.w.blocks, self.w.sel_block, self._support_mode() == "blocks")

    def _on_block_spin(self, _v=0.0):
        if not 0 <= self.w.sel_block < len(self.w.blocks):
            return
        g = {k: sb.value() for k, sb in self.w.sp_block.items()}
        self.w.blocks[self.w.sel_block].set_geometry(g["cx"], g["cy"], g["z0"], g["w"], g["d"], g["h"])
        self._blocks_changed()

    def _on_block_pressed(self, index):
        self.w.sel_block = index
        self.w._block_origin = copy.deepcopy(self.w.blocks[index])
        self._refresh_block_list(keep=True)
        self.w.model_viewer.set_blocks(self.w.blocks, self.w.sel_block, True)

    def _on_block_dragged(self, index, dx, dy):
        if not 0 <= index < len(self.w.blocks) or self.w._block_origin is None:
            return
        blk, org = self.w.blocks[index], self.w._block_origin
        blk.edited()
        blk.x0, blk.x1 = org.x0 + dx, org.x1 + dx
        blk.y0, blk.y1 = org.y0 + dy, org.y1 + dy
        self._sync_block_spins()
        self.w.model_viewer.set_blocks(self.w.blocks, self.w.sel_block, True)

    def _on_block_released(self, _index):
        self.w._block_origin = None
        self._blocks_changed()

    def generate_blocks(self, wait: bool = False):
        """Auto-generate: one block per island of automatic support, for the placed model."""
        if self.w.placed is None:
            self.w.notify("no_model", "warning", "No model", "Import a model first.")
            return
        pipe = self.w.pipelines[self.w.workflow]
        sl = plugins.stages.get("fdm_slice").resolve(pipe.step("fdm_slice").params if pipe.step("fdm_slice") else {})
        sp = plugins.stages.get("fdm_support").resolve(self._support_step().params)
        lh = float(sl["layer_height"])
        flh = lh if sl["first_layer_height"] == "auto" else float(sl["first_layer_height"])
        noz = self.w._consumable("nozzle")
        lw = (noz.get("line_width", 0.45) if noz else 0.45) or 0.45
        if sp["line_width"] != "auto":
            lw = float(sp["line_width"])
        ms = self.w.model_support
        kwargs = dict(
            mesh=self.w.placed,
            layer_height=lh,
            line_width=lw,
            angle=ms.overhang_angle,
            everywhere=self.w.cb_gen_everywhere.isChecked(),
            xy_distance=sp["xy_distance"],
            gap=sp["z_gap_layers"],
            bottom_gap=sp["bottom_z_gap_layers"],
            min_area=sp["min_area"],
            first_layer_height=flh,
            block_size=self.w.sp_place_size.value(),
            fill_holes=ms.fill_holes,
            edge_margin=ms.extend,
            merge_shells=sl["merge_shells"],
        )
        if wait:  # synchronous (tests / scripting)
            self._blocks_done(support_generate(**kwargs))
            return
        if self.w._blocks_task is not None:
            return
        self.w._blocks_task = self.w.compute.submit("blocks", kwargs)
        self._update_blocks_busy()
        self.w.statusBar().showMessage("Generating support blocks\u2026")

    def _update_blocks_busy(self):
        busy = self.w._blocks_task is not None
        self.w.b_gen_blocks.setEnabled(not busy)
        self.w.b_gen_blocks.setText("Generating\u2026" if busy else "Auto-generate")

    def _blocks_done(self, blocks):
        self.w._blocks_task = None
        self._update_blocks_busy()
        self.w.blocks = blocks
        self.w.sel_block = 0 if blocks else -1
        self._blocks_changed(keep_row=True)
        msg = (
            f"Generated {len(blocks)} support block(s) of {self.w.sp_place_size.value():g} mm"
            if blocks
            else "No support needed \u2014 no blocks"
        )
        self.w.statusBar().showMessage(msg, 6000)
        self.w.log(msg)

    def _on_place_block_mode(self, on):
        if on:
            if self.w.mode != "prepare":
                self.w.set_mode("prepare")
            self.w.b_face.setChecked(False)
            self.w.b_remove_block.setChecked(False)  # the two block tools are exclusive
        self.w.model_viewer.set_place_block(on)

    def _on_remove_block_mode(self, on):
        if on:
            if self.w.mode != "prepare":
                self.w.set_mode("prepare")
            self.w.b_face.setChecked(False)
            self.w.b_place_block.setChecked(False)
        self.w.model_viewer.set_remove_block(on)

    def _end_block_tools(self):
        self.w.b_place_block.setChecked(False)
        self.w.b_remove_block.setChecked(False)

    def rays(self):
        """The placed model's VerticalRays, made again only when the model has been placed anew."""
        placed = self.w.placed
        if placed is None:
            return None
        if self._rays_for is not placed:
            self._rays, self._rays_for = VerticalRays(placed), placed
        return self._rays

    def _on_place_block_hover(self, target):
        """The mouse moved in place-blocks mode: show the block a click there would place, or a square on the
        bed where it would place none."""
        preview = self.w.model_viewer.block_preview
        rays = self.rays()
        if target is None or rays is None:
            preview.show()
            return
        x, y, z, facing_down = target
        size = self.w.sp_place_size.value()
        block = support_block_at(rays, x, y, z, size, facing_down=facing_down)
        if block is not None:
            preview.show(block=block)
        else:
            preview.show(miss=(x, y, size))

    def _on_place_block_click(self, x, y, z, facing_down):
        """A click in place-blocks mode: fill the vertical gap at that point with a block."""
        if self.w.placed is None:
            return
        blk = support_block_at(self.rays(), x, y, z, self.w.sp_place_size.value(), facing_down=facing_down)
        if blk is None:
            what = "below" if facing_down else "above"
            self.w.statusBar().showMessage(f"Nothing of the model {what} that point \u2014 no block placed", 4000)
            return
        self.w.blocks.append(blk)
        self.w.sel_block = len(self.w.blocks) - 1
        self._blocks_changed()
        self.w.statusBar().showMessage(f"Block {len(self.w.blocks)}: Z {blk.z0:.2f} \u2192 {blk.z1:.2f} mm", 4000)

    def add_block(self):
        if self.w.placed is None:
            return
        lo, hi = self.w.placed.bounds
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
        self.w.blocks.append(SupportBlock(cx - 5, cy - 5, 0.0, cx + 5, cy + 5, float(hi[2])))
        self.w.sel_block = len(self.w.blocks) - 1
        self._blocks_changed()

    def remove_block(self, index=None):
        i = self.w.sel_block if index is None or isinstance(index, bool) else index
        if 0 <= i < len(self.w.blocks):
            del self.w.blocks[i]
            self.w.sel_block = min(i, len(self.w.blocks) - 1)
            self._blocks_changed()

    def clear_blocks(self):
        self.w.blocks, self.w.sel_block = [], -1
        self._blocks_changed()
