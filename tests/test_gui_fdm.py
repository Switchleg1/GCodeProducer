"""Headless GUI tests of FDM work and the plate: placement, supports, seams, slicing (offscreen Qt)."""

import json
import os
import time

import numpy as np

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


def test_retraction_dropdown_shows_only_relevant_distances(win):
    step = win.pipelines["fdm"].step("fdm_emit")
    step.params.update(retract_open_only=True, min_travel_retract=2.0, inside_travel_retract=12.0)
    win.process_editor.set_pipeline(win.pipelines["fdm"])
    editor = win.process_editor._seam_editor
    minimum = editor._widgets["min_travel_retract"]
    inside = editor._widgets["inside_travel_retract"]
    assert editor.values["retraction_mode"] == "separate"
    for mode, show_minimum, show_inside in [
        ("off", False, False),
        ("all", True, False),
        ("open", True, False),
        ("separate", True, True),
    ]:
        editor._setters["retraction_mode"](mode)
        assert (not minimum.isHidden(), not inside.isHidden()) == (show_minimum, show_inside)
        assert step.params["retraction_mode"] == mode
    assert (minimum.value(), inside.value()) == (2.0, 12.0)
    assert "retract_open_only" not in step.params


def test_preview_bridge_feature_distinguishes_absent_and_present(win):
    from gcodeproducer.core.gcode.program import GCodeProgram
    from gcodeproducer.core.gcode.toolpath import build_toolpath

    program = GCodeProgram.from_text("G90\nM83\nG1 X10 E1 F1200")
    for feature, expected in [("infill", "Bridge (none in this slice)"), ("bridge", "Bridge")]:
        program.lines[-1].feature = feature
        win.tp = build_toolpath(program)
        win.inspection._refresh_feature_list()
        names = [win.feature_list.item(i).text() for i in range(win.feature_list.count())]
        assert expected in names
        assert len([name for name in names if name.startswith("Bridge")]) == 1


def test_fdm_seam_pick_edits_process_and_marker(win, monkeypatch):
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QPushButton

    step = win.pipelines["fdm"].step("fdm_emit")
    step.params.update(seam="xy", seam_x=110.0, seam_y=110.0)
    win.process_editor.set_pipeline(win.pipelines["fdm"])
    view = win.model_viewer
    view.fit(whole_bed=True)
    view._position_seam_marker()
    assert view.seam_target == (110.0, 110.0)
    assert not view.seam_marker.isHidden()
    edit = win.process_editor._seam_editor
    pick = next(b for b in edit.findChildren(QPushButton) if b.text() == "Pick on bed")
    pick.click()
    assert view.pick_seam
    point = np.array([82.123, 65.456, 3.0])
    monkeypatch.setattr(view, "ray", lambda *_: (point, np.array([0.0, 0.0, -1.0])))
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPoint(30, 30))
    assert not view.pick_seam
    assert (step.params["seam_x"], step.params["seam_y"]) == (82.12, 65.46)
    assert view.seam_target == (82.12, 65.46)
    assert win.dirty["fdm"]
    pick.click()
    QTest.keyClick(view, Qt.Key.Key_Escape)
    assert not view.pick_seam
    assert view.seam_target == (82.12, 65.46)
    edit._setters["seam"]("nearest")
    assert view.seam_target is None and view.seam_marker.isHidden()


def test_fdm_plate_copy_shortcut_selection_and_workflow(win, app, cube_stl):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    win.plate.open_model(cube_stl)
    x, y = win.placement.x, win.placement.y
    win.show()
    win.activateWindow()
    win.model_list.setFocus()
    app.processEvents()
    QTest.keyClick(win.model_list, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    assert win.model_list.count() == 2 and win.model_list.currentRow() == 1
    original, clone = win.plate_models
    assert clone.mesh is original.mesh
    assert (clone.placement.x, clone.placement.y) != (x, y)
    assert len(win.model_viewer.triangles) == 2 * len(original.mesh.triangles)
    win.sp_scale.setValue(120)
    win.model_viewer.modelPicked.emit(0)
    assert win.model_list.currentRow() == 0 and win.sp_scale.value() == 100
    win.model_list.setCurrentRow(1)
    assert win.sp_scale.value() == 120
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert win.model_list.count() == 2 and len(win.model_viewer.triangles) == 2 * len(clone.mesh.triangles)
    assert win.sp_scale.value() == 120
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    assert win.model_list.count() == 2 and win.sp_scale.value() == 120
    win.delete_model_button.click()
    assert win.model_list.count() == 1 and win.placement.x == x
    win.delete_model_button.click()
    assert win.mesh is None and not win.slice_btn.isEnabled()


def test_carriage_shape_in_the_printer_library(win):
    """Only the dimensions of the selected shape are shown, and the other shape's settings survive edits."""
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    machine = win._machine()
    dlg = LibraryDialog(win.libset, win, "machine", machine.id)
    editor = dlg.editor_area.widget()
    radius = editor._widgets["carriage_radius"]
    left = editor._widgets["carriage_left"]
    gantry = editor._widgets["gantry_clearance"]
    assert radius.isHidden() and not left.isHidden() and not gantry.isHidden()
    assert radius.unit() == left.unit() == gantry.unit() == "mm"
    left.setValue(15)
    editor._setters["carriage_shape"]("round")
    assert not radius.isHidden() and left.isHidden() and not gantry.isHidden()
    radius.setValue(30)
    gantry.setValue(25)
    dlg.accept()
    assert machine.get("carriage_radius") == 30 and machine.get("carriage_left") == 15
    assert machine.get("gantry_clearance") == 25 and machine.get("carriage_shape") == "round"


def test_print_by_model_preflight_and_automatic_order(win, app, cube_stl, monkeypatch):
    """The process picks the sequence. Unavoidable collisions warn before slicing, not just on export."""
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    win.plate.open_model(cube_stl)
    win.plate.copy_plate_model()
    pe = win.process_editor
    fields = pe.sections[0].findChild(ParamEditor)
    assert fields.values["print_order"] == "layer"
    fields._setters["print_order"]("model")
    assert win.pipelines["fdm"].print_by_model
    machine = win._machine()
    warnings = []
    monkeypatch.setattr(win, "notify", lambda key, level, title, text, **kw: warnings.append((key, level, text)))
    win.slicing.run_slice()
    assert win._worker is None and warnings[-1][:2] == ("plate_clearance", "warning")
    assert "measure" in warnings[-1][2]
    machine.values.update(carriage_left=10, carriage_right=10, carriage_front=10, carriage_back=10, gantry_clearance=25)
    win.sp_x.setValue(135)
    win.sp_y.setValue(110)
    win.slicing.run_slice()
    assert win._worker is None and "carriage" in warnings[-1][2]
    win.sp_x.setValue(165)
    machine.values["carriage_left"] = 40
    win.slicing.run_slice()
    _wait(win, app)
    assert win._worker is None and win.program is not None
    assert [line.text for line in win.program.lines if line.text.startswith(";MODEL:")] == [";MODEL:2", ";MODEL:1"]
    assert [m.placement.x for m in win.plate_models] == [110, 165]
    tree = win.messages.tree
    assert any(
        "2 → 1 (reordered for clearance)" in tree.topLevelItem(i).text(2) for i in range(tree.topLevelItemCount())
    )


def test_edit_save_revert_process(win):
    step = win.pipelines["fdm"].step("fdm_infill")
    step.params["density"] = 55.0
    win.process_editor.changed.emit()
    assert win.dirty["fdm"]
    win.presets.process_revert()
    assert not win.dirty["fdm"]
    assert win.pipelines["fdm"].step("fdm_infill").params.get("density") != 55.0

    win.pipelines["fdm"].step("fdm_infill").params["density"] = 55.0
    win.presets._mark_dirty()
    win.presets.process_save_as(name="Dense")
    assert win.cb_process.currentText() == "Dense" and not win.dirty["fdm"]
    win.presets.select_process("0-20-mm-standard")
    win.presets.select_process("dense")
    assert win.pipelines["fdm"].step("fdm_infill").params["density"] == 55.0
    # persisted to disk
    from gcodeproducer.core.libraries.library_set import LibrarySet

    ls = LibrarySet(win.libset.root).load()
    assert ls.processes.get("dense").slice_pipeline().step("fdm_infill").params["density"] == 55.0


def test_section_summary_updates(win):
    from gcodeproducer.gui.editors.process_forms import summary

    step = win.pipelines["fdm"].step("fdm_skirt_brim")
    step.params.update({"type": "brim", "brim_width": 7.0})
    assert summary(step) == "brim 7 mm"
    step.params["type"] = "none"
    assert summary(step) == "none"


def test_slice_in_gui(win, app):
    win.plate.open_model(os.path.join(os.path.dirname(__file__), "..", "examples", "cube20.stl"))
    win.slicing.run_slice()
    t = time.time()
    while win._worker is not None and time.time() - t < 60:
        app.processEvents()
        time.sleep(0.02)
    assert win.program is not None and win.program.num_layers > 10
    assert win.layer_slider.maximum() == win.program.num_layers - 1
    # Messages ends a slice with an Info line: its time, what it made, its lines and the machine time.
    tree = win.messages.tree
    last = tree.topLevelItem(tree.topLevelItemCount() - 1)
    assert last.text(1) == "Info" and last.text(2).startswith("Slice: Sliced in ")
    assert f"{win.program.num_layers} layers, {len(win.program.lines):,} lines, machine time " in last.text(2)
    assert win.feature_list.count() >= 4
    win.inspection.step_layer(-5)
    assert win.state.layer_max == win.program.num_layers - 6


def _bracket(tmp_path):
    from tests.helpers import write_boxes

    return write_boxes(tmp_path / "bracket.stl", [(10, 10, 0, 20, 20, 15), (0, 0, 15, 30, 30, 18)])


def _wait(win, app):
    t = time.time()
    while win._worker is not None and time.time() - t < 60:
        app.processEvents()
        time.sleep(0.02)


def test_prepare_preview_modes(win, app, tmp_path):
    assert win.mode == "prepare" and not win.act_preview.isEnabled()
    win.plate.open_model(_bracket(tmp_path))
    assert win.stack.currentIndex() == 0 and win.placed is not None
    win.set_mode("preview")  # nothing sliced yet -> stays in prepare
    assert win.mode == "prepare"
    win.slicing.run_slice()
    _wait(win, app)
    assert win.mode == "preview" and win.stack.currentIndex() == 1 and not win.stale
    win.set_mode("prepare")
    win.set_mode("preview")
    assert win.mode == "preview"
    # editing the placement goes back to prepare and marks the preview stale
    win.sp_x.setValue(win.sp_x.value() + 15)
    assert win.mode == "prepare" and win.stale and "out of date" in win.stale_lbl.text()
    # editing the process marks it stale too (after a fresh slice)
    win.slicing.run_slice()
    _wait(win, app)
    win.pipelines["fdm"].step("fdm_infill").params["density"] = 30.0
    win.process_editor.changed.emit()
    assert win.stale


def test_placement_controls(win, tmp_path):
    win.plate.open_model(_bracket(tmp_path))
    assert win.sp_x.value() == 110 and win.sp_y.value() == 110  # bed centre
    win.placing.rotate_model("x", 90)
    assert win.sp_rot["x"].value() == 90
    lo, hi = win.placed.bounds
    assert hi[2] - lo[2] == 30  # was 30 deep, now 30 tall
    win.placing.reset_placement()
    assert win.sp_rot["x"].value() == 0
    win.sp_scale.setValue(200)
    lo, hi = win.placed.bounds
    assert hi[2] - lo[2] == 36
    win.placing._on_model_dragged(80.0, 90.0)
    win.model_viewer.moveFinished.emit()  # end of the drag saves it
    assert (win.sp_x.value(), win.sp_y.value()) == (80, 90)
    # placement is remembered per model
    path = win.model_path
    win.plate.open_model(path, replace=True)
    assert (win.placement.x, win.placement.scale) == (80, 200)
    win.placing._on_face_clicked(np.array([0.0, 0.0, 1.0]))  # top face down = upside down
    assert abs(win.placement.rx) == 180 or abs(win.placement.ry) == 180


def test_support_controls_are_model_state(win, tmp_path):
    """Model > Support edits the model's support settings and never the process."""
    win.plate.open_model(_bracket(tmp_path))
    proc_before = json.dumps(win.pipelines["fdm"].to_dict(), sort_keys=True)
    assert win.cb_support.currentData() == "none" and win.model_support.mode == "none"
    win.cb_support.setCurrentIndex(win.cb_support.findData("everywhere"))
    win.sp_overhang.setValue(40)
    win.sp_extend.setValue(2.5)
    win.sp_fill_holes.setValue(150)
    ms = win.model_support
    assert (ms.mode, ms.overhang_angle, ms.extend, ms.fill_holes) == ("everywhere", 40, 2.5, 150)
    assert json.dumps(win.pipelines["fdm"].to_dict(), sort_keys=True) == proc_before
    assert not win.dirty["fdm"]
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert not win.support_box.isVisibleTo(win) or not win.support_box.isEnabled()


def test_z_position_and_drop(win, tmp_path):
    win.plate.open_model(_bracket(tmp_path))
    win.sp_z.setValue(6.0)
    assert win.placement.z == 6.0 and win.placed.bounds[0][2] == 6.0
    win.placing.drop_model()
    assert win.sp_z.value() == 0 and win.placed.bounds[0][2] == 0


def test_manual_support_blocks(win, app, tmp_path):
    win.plate.open_model(_bracket(tmp_path))
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    assert win.supports._support_mode() == "blocks" and win.blocks_box.isVisibleTo(win)
    win.sp_place_size.setValue(6.0)
    win.supports.generate_blocks(wait=True)
    n = len(win.blocks)
    assert n > 1 and win.lst_blocks.count() == n
    assert all(b.size[0] == pytest.approx(6.0) for b in win.blocks)
    assert win.model_viewer.show_blocks and len(win.model_viewer.blocks) == n
    win.sp_place_size.setValue(12.0)
    win.supports.generate_blocks(wait=True)
    assert 0 < len(win.blocks) < n
    win.supports.clear_blocks()
    win.sp_place_size.setValue(40.0)  # one tile covers the whole support area
    win.supports.generate_blocks(wait=True)
    assert len(win.blocks) == 1
    # add / resize / remove
    win.model_viewer.placeBlockClicked.emit(win.placement.x + 10, win.placement.y, 0, False)
    assert len(win.blocks) == 2 and win.sel_block == 1
    win.sp_block["w"].setValue(4.0)
    assert win.blocks[1].size[0] == pytest.approx(4.0)
    win.supports.remove_block()
    assert len(win.blocks) == 1
    # drag a block in the view
    x0 = win.blocks[0].x0
    win.supports._on_block_pressed(0)
    win.supports._on_block_dragged(0, 5.0, 0.0)
    win.supports._on_block_released(0)
    assert win.blocks[0].x0 == pytest.approx(x0 + 5)
    # blocks follow the model when it moves...
    win.sp_x.setValue(win.sp_x.value() + 10)
    assert win.blocks[0].x0 == pytest.approx(x0 + 15)
    top = win.blocks[0].z1
    win.sp_z.setValue(3)  # a block standing on the bed keeps standing on it; its top goes up with the model
    assert win.blocks[0].z0 == 0 and win.blocks[0].z1 == pytest.approx(top + 3)
    # ...are remembered with the model...
    path = win.model_path
    win.plate.open_model(path, replace=True)
    assert len(win.blocks) == 1 and win.blocks[0].x0 == pytest.approx(x0 + 15)
    # ...and are used when slicing
    win.slicing.run_slice()
    _wait(win, app)
    assert any(ln.feature == "support" for ln in win.program.lines)
    # Turning and scaling the model takes them with it, and back again exactly.
    before = win.blocks[0].to_dict()
    centre = np.array([win.placement.x, win.placement.y])
    offset = np.array(win.blocks[0].center) - centre
    size = win.blocks[0].size
    win.placing.rotate_model("z", 90)
    assert len(win.blocks) == 1
    np.testing.assert_allclose(np.array(win.blocks[0].center) - centre, [-offset[1], offset[0]], atol=1e-6)
    assert win.blocks[0].size[:2] == pytest.approx((size[1], size[0]))
    win.sp_scale.setValue(200)
    np.testing.assert_allclose(np.array(win.blocks[0].center) - centre, [-2 * offset[1], 2 * offset[0]], atol=1e-6)
    # (The model's lowest point stays 3 mm up; the block's top is twice as far above that.)
    assert win.blocks[0].size == pytest.approx((2 * size[1], 2 * size[0], 2 * (size[2] - 3) + 3))
    win.sp_rot["z"].setValue(win.sp_rot["z"].value() + 33)  # not a right angle: the box grows round its corners
    assert win.blocks[0].size[0] > 2 * size[1]
    win.sp_scale.setValue(100)
    win.placing.rotate_model("z", -123)
    after = win.blocks[0].to_dict()
    assert {k: after[k] for k in ("x0", "y0", "z0", "x1", "y1", "z1")} == pytest.approx(
        {k: before[k] for k in ("x0", "y0", "z0", "x1", "y1", "z1")}, abs=1e-3
    )
    # Editing a block makes it the new starting point; saved, it comes back with its anchor.
    assert win.blocks[0].anchor is not None
    win.blocks[0].set_geometry(0, 0, 0, 4, 4, 4)
    assert win.blocks[0].anchor is None


def _click_world(win, app, point):
    """Send a real left click to the Prepare view at the pixel showing world ``point``."""
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest

    mv = win.model_viewer
    w, h = mv.width(), mv.height()
    m = (mv.camera.proj_matrix(w / h) @ mv.camera.view_matrix()).astype(float)
    c = m @ np.array([*point, 1.0])
    px = (c[0] / c[3] + 1) / 2 * w
    py = (1 - c[1] / c[3]) / 2 * h
    QTest.mouseClick(
        mv, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(int(round(px)), int(round(py)))
    )
    app.processEvents()


def test_pick_and_place_blocks(win, app, tmp_path):
    win.resize(1400, 900)
    win.show()
    win.plate.open_model(_bracket(tmp_path))  # T: pillar 105..115, plate 95..125 at Z 15..18
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    win.sp_place_size.setValue(4.0)
    win.b_place_block.setChecked(True)
    assert win.model_viewer.place_block
    app.processEvents()
    cam = win.camera
    # from below: click the plate's underside -> block from the bed up to it
    cam.target, cam.distance, cam.yaw, cam.pitch = np.array([110.0, 110.0, 8.0]), 120.0, -60.0, -55.0
    _click_world(win, app, (120.0, 120.0, 15.0))
    assert len(win.blocks) == 1
    b = win.blocks[0]
    assert b.size[0] == pytest.approx(4.0) and b.z0 == pytest.approx(0) and b.z1 == pytest.approx(15, abs=0.01)
    assert b.center == pytest.approx((120, 120), abs=0.3)
    # from above: the top of the plate has nothing above it -> no block
    cam.pitch = 60.0
    _click_world(win, app, (100.0, 120.0, 18.0))
    assert len(win.blocks) == 1 and "no block" in win.statusBar().currentMessage()
    # from the side, just above the bed: click the bed under the plate -> block up to the plate
    cam.target, cam.yaw, cam.pitch = np.array([110.0, 110.0, 2.0]), 0.0, 4.0
    _click_world(win, app, (123.0, 98.0, 0.0))
    assert len(win.blocks) == 2
    b = win.blocks[1]
    assert b.z0 == pytest.approx(0) and b.z1 == pytest.approx(15, abs=0.01)
    # at a 4 degree grazing angle one pixel spans ~0.7 mm of bed along the view direction
    assert b.center == pytest.approx((123, 98), abs=1.5)
    # Esc leaves the mode; leaving manual-blocks mode switches it off too
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    QTest.keyClick(win.model_viewer, Qt.Key.Key_Escape)
    assert not win.b_place_block.isChecked() and not win.model_viewer.place_block
    win.b_place_block.setChecked(True)
    win.cb_support.setCurrentIndex(win.cb_support.findData("buildplate"))
    assert not win.b_place_block.isChecked()


def test_block_tools_are_exclusive(win, tmp_path):
    win.plate.open_model(_bracket(tmp_path))
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    mv = win.model_viewer
    win.b_place_block.setChecked(True)
    assert mv.place_block and not mv.remove_block
    win.b_remove_block.setChecked(True)  # turns Place off
    assert win.b_remove_block.isChecked() and not win.b_place_block.isChecked()
    assert mv.remove_block and not mv.place_block
    win.b_place_block.setChecked(True)  # and the other way round
    assert not win.b_remove_block.isChecked() and mv.place_block and not mv.remove_block
    win.b_face.setChecked(True)  # Place on face ends both
    assert not win.b_place_block.isChecked() and not win.b_remove_block.isChecked()
    win.b_remove_block.setChecked(True)  # ...and is ended by them
    assert not win.b_face.isChecked() and mv.remove_block


def test_remove_blocks_by_clicking(win, app, tmp_path):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from gcodeproducer.core.fdm.support_block import SupportBlock

    win.resize(1400, 900)
    win.show()
    win.plate.open_model(_bracket(tmp_path))
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    win.blocks = [SupportBlock(96, 96, 0, 102, 102, 15), SupportBlock(118, 118, 0, 124, 124, 15)]
    win.sel_block = 0
    win.supports._blocks_changed()
    win.b_remove_block.setChecked(True)
    app.processEvents()
    cam = win.camera
    cam.target, cam.distance, cam.yaw, cam.pitch = np.array([110.0, 110.0, 6.0]), 120.0, -90.0, 10.0
    _click_world(win, app, (110.0, 110.0, 6.0))  # empty space between the blocks: nothing removed
    assert len(win.blocks) == 2
    _click_world(win, app, (121.0, 118.0, 7.0))  # front face of the second block
    assert len(win.blocks) == 1 and win.blocks[0].x0 == 96
    _click_world(win, app, (99.0, 96.0, 7.0))
    assert win.blocks == [] and win.lst_blocks.count() == 0
    QTest.keyClick(win.model_viewer, Qt.Key.Key_Escape)
    assert not win.b_remove_block.isChecked() and not win.model_viewer.remove_block


def test_switching_process_keeps_model_support_and_position(win, tmp_path):
    """Changing process never clears or changes the model (support, blocks, position)."""
    from gcodeproducer.core.fdm.support_block import SupportBlock

    win.plate.open_model(_bracket(tmp_path))
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    win.sp_extend.setValue(1.7)
    win.sp_overhang.setValue(55)
    win.sp_x.setValue(80)
    win.sp_z.setValue(3)
    win.blocks = [SupportBlock(90, 90, 0, 100, 100, 10)]
    win.supports._blocks_changed()
    before = (win.model_support.to_dict(), win.placement.to_dict(), [b.to_dict() for b in win.blocks])
    for pid in ("0-30-mm-draft", "0-12-mm-fine", "strong-cubic-40", "0-20-mm-standard"):
        win.presets.select_process(pid)
        after = (win.model_support.to_dict(), win.placement.to_dict(), [b.to_dict() for b in win.blocks])
        assert after == before, pid
        assert win.cb_support.currentData() == "blocks" and win.sp_extend.value() == pytest.approx(1.7)
    win.presets.process_save_as(name="Another")  # saving a process: same
    assert win.model_support.to_dict() == before[0]
    # and it is used when slicing whatever the process
    assert win.model_support.mode == "blocks"


def test_model_support_saved_per_model(win, tmp_path):
    a = _bracket(tmp_path)
    win.plate.open_model(a)
    win.cb_support.setCurrentIndex(win.cb_support.findData("everywhere"))
    win.sp_extend.setValue(2.0)
    win.plate.open_model(os.path.join(os.path.dirname(__file__), "..", "examples", "cube20.stl"))
    assert win.model_support.mode == "none"  # a different model has its own settings
    win.model_list.setCurrentRow(0)
    assert win.model_support.mode == "everywhere" and win.model_support.extend == 2.0


def test_support_section_shows_only_process_settings():
    """Placement, overhang angle, extend and fill holes live in Model > Support, not in the process."""
    from gcodeproducer.gui.editors.param_editor import ParamEditor
    from gcodeproducer.stages.fdm.fdm_support import FDMSupport

    names = {p.name for p in FDMSupport.parameters()}
    for moved in ("placement", "overhang_angle", "edge_margin", "fill_holes"):
        assert moved not in names
    ed = ParamEditor(FDMSupport.parameters(), FDMSupport.defaults())
    from gcodeproducer.gui.editors.section import Section

    titles = [b.title() for b in ed.findChildren(Section)]
    assert titles and not any("Holes" in t for t in titles) and "Support" not in titles
    assert not FDMSupport.optional  # no 'Enabled' switch in the process


def test_ampersand_group_titles_render_literally():
    from gcodeproducer.gui.editors.param_editor import ParamEditor
    from gcodeproducer.core.parameters.param import Param

    ed = ParamEditor([Param("feed", "float", 800, group="Feeds & speeds")], {})
    from gcodeproducer.gui.editors.section import Section

    section = ed.findChildren(Section)[0]
    assert section.title() == "Feeds & speeds"
    assert section.header.text() == "Feeds && speeds"  # Qt shows '&&' as a literal '&'


def test_slice_button_cancels(win, app):
    win.plate.open_model(os.path.join(os.path.dirname(__file__), "..", "examples", "cube20.stl"))
    win.slicing.run_slice()
    assert win._worker is not None and "Cancel" in win.slice_btn.text()
    win.slicing.run_slice()  # the button now cancels
    assert win._worker is None and "Slice" in win.slice_btn.text() and win.program is None
    win.slicing.run_slice()  # and slicing again works (fresh process)
    _wait(win, app)
    assert win.program is not None and win._filament_mm > 0


def test_auto_generate_runs_in_background(win, app, tmp_path):
    win.plate.open_model(_bracket(tmp_path))
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    win.sp_place_size.setValue(6.0)
    win.supports.generate_blocks()  # asynchronous
    assert win._blocks_task is not None and not win.b_gen_blocks.isEnabled()
    t = time.time()
    while win._blocks_task is not None and time.time() - t < 60:
        app.processEvents()
        time.sleep(0.01)
    assert win.b_gen_blocks.isEnabled() and len(win.blocks) > 1


def test_preview_uses_machine_plate_and_same_view(win, app):
    """The sliced Preview shows the machine's plate (not a grid around the part), the views have the
    same size, and slicing does not move the shared camera."""
    from gcodeproducer.core.jobs.placement import bed_rect
    from gcodeproducer.core.libraries.profile import Profile

    m = Profile("machine", "Wide", workflow="fdm", values={"bed_x": 300, "bed_y": 200, "height": 180})
    win.libset.machines.add(m)
    win._reload_machines(m.id)
    win.resize(1400, 900)
    win.show()
    win.plate.open_model(os.path.join(os.path.dirname(__file__), "..", "examples", "cube20.stl"))
    assert win.viewer.bed_rect == bed_rect(m, "fdm") == win.model_viewer.rect
    cam = (tuple(win.camera.target), win.camera.distance, win.camera.yaw, win.camera.pitch)
    win.slicing.run_slice()
    _wait(win, app)
    assert win.mode == "preview"
    assert (tuple(win.camera.target), win.camera.distance, win.camera.yaw, win.camera.pitch) == cam
    app.processEvents()
    preview_size = win.viewer.size()
    assert win.layer_slider.isEnabled()
    win.set_mode("prepare")
    app.processEvents()
    assert win.model_viewer.size() == preview_size  # same area, same framing
    assert not win.layer_slider.isEnabled()


def test_gcode_template_box(app):
    import gcodeproducer.core.gcode.variables as gv
    from gcodeproducer.core.libraries.schemas import schema
    from gcodeproducer.gui.editors.gcode_template_edit import GCodeTemplateEdit
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    ed = ParamEditor(schema("machine", "fdm"), {"start_gcode": ""}, context={"workflow": "fdm"})
    box = ed._widgets["start_gcode"]
    assert isinstance(box, GCodeTemplateEdit)
    assert box.text() == gv.DEFAULT_START["fdm"] and box.is_default() and not box.b_reset.isEnabled()
    got = {}
    ed.changed.connect(got.update)
    box.set_text("M109 S{nozzle_temp}\n{if a}")
    assert got["start_gcode"] == "M109 S{nozzle_temp}\n{if a}"
    assert "unknown variable 'a'" in box.problems.text() and "without '{endif}'" in box.problems.text()
    assert box.b_reset.isEnabled()
    box.edit.moveCursor(box.edit.textCursor().MoveOperation.End)
    box.insert_variable("bed_temp")
    assert box.text().endswith("{bed_temp}")
    box.reset()
    assert box.text() == gv.DEFAULT_START["fdm"] and got["start_gcode"] == gv.DEFAULT_START["fdm"]
    assert box.problems.text() == ""
    assert "M109 S210 T0" in box.rendered_example()
    # the CAM editor offers CAM variables and the CAM default
    cam = ParamEditor(schema("machine", "cam"), {}, context={"workflow": "cam"})._widgets["end_gcode"]
    assert cam.text() == gv.DEFAULT_END["cam"]
    menu_text = " ".join(a.text() for m in cam.b_insert.menu().actions() if m.menu() for a in m.menu().actions())
    assert "{spindle_rpm}" in menu_text and "{nozzle_temp}" not in menu_text


def test_scale_boxes_move_together_until_the_lock_is_cleared(win, cube_stl):
    win.plate.open_model(cube_stl)
    assert win.cb_scale_lock.isChecked()

    def size():
        lo, hi = win.placed.bounds
        return np.round(hi - lo, 3).tolist()

    win.sp_scale_y.setValue(150.0)  # any of the three sets them all
    assert [win.sp_scale.value(), win.sp_scale_y.value(), win.sp_scale_z.value()] == [150, 150, 150]
    assert size() == [30, 30, 30]
    win.cb_scale_lock.setChecked(False)
    win.sp_scale_z.setValue(50.0)
    assert [win.sp_scale.value(), win.sp_scale_y.value(), win.sp_scale_z.value()] == [150, 150, 50]
    assert size() == [30, 30, 10] and not win.placement.scale_lock
    assert "30.0 \u00d7 30.0 \u00d7 10.0" in win.lbl_size.text()
    # The model keeps its own scale: another copy starts with it, a reset clears it.
    win.plate.copy_plate_model()
    assert not win.cb_scale_lock.isChecked() and win.sp_scale_z.value() == 50
    win.cb_scale_lock.setChecked(True)  # locking takes X for all
    assert win.sp_scale_z.value() == 150 and size() == [30, 30, 30]
    win.placing.reset_placement()
    assert win.cb_scale_lock.isChecked() and win.sp_scale_y.value() == 100 and size() == [20, 20, 20]


def test_typing_into_a_number_box_replaces_its_number(win, app, cube_stl):
    """Clicking into a box (or tabbing to it, or double-clicking) selects the number, so typing replaces it."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    win.plate.open_model(cube_stl)
    win.show()
    app.processEvents()

    def enter(box, how):
        win.model_list.setFocus()
        app.processEvents()
        if how == "click":
            QTest.mouseClick(box.lineEdit(), Qt.MouseButton.LeftButton)
        elif how == "tab":
            box.setFocus(Qt.FocusReason.TabFocusReason)
        else:
            QTest.mouseClick(box.lineEdit(), Qt.MouseButton.LeftButton)
            app.processEvents()
            QTest.mouseDClick(box.lineEdit(), Qt.MouseButton.LeftButton)
        app.processEvents()
        return box.lineEdit().selectedText()

    win.cb_scale_lock.setChecked(False)
    for box, how, typed, value in (
        (win.sp_scale, "click", "150", 150.0),
        (win.sp_scale_y, "double click", "80", 80.0),
        (win.sp_scale_z, "tab", "125.5", 125.5),
        (win.sp_x, "click", "70", 70.0),
    ):
        before = box.textFromValue(box.value())
        assert enter(box, how) == before  # the number, without its unit
        QTest.keyClicks(box, typed)
        QTest.keyClick(box, Qt.Key.Key_Return)
        app.processEvents()
        assert box.value() == value, (how, box.lineEdit().text())
    assert (win.placement.scale, win.placement.scale_y, win.placement.scale_z) == (150, 80, 125.5)
    # The axis is a label beside the box, not part of its text.
    assert "X" not in win.sp_scale.text() and win.sp_scale.cell.findChild(type(win.lbl_size)).text() == "X"
    # A click in a box that already has the cursor places the cursor, as usual.
    QTest.mouseClick(win.sp_x.lineEdit(), Qt.MouseButton.LeftButton)
    app.processEvents()
    assert win.sp_x.lineEdit().selectedText() == ""


def test_ctrl_drag_moves_the_model_alt_drag_the_material_and_both_together(win, cube_stl):
    """In CAM Prepare: Ctrl+drag moves the model, Alt+drag moves the material, Ctrl+Alt+drag moves both, by
    how far the mouse went over the plane of the point pressed."""
    import numpy as np
    from PyQt6.QtCore import QPointF, Qt
    from PyQt6.QtGui import QMouseEvent

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    win.picking._auto_stock()
    view, stock, placement = win.model_viewer, win.cam_editor.setup.stock, win.placement
    view.resize(800, 600)
    view.fit()

    def screen(point):
        m = view.camera.proj_matrix(800 / 600) @ view.camera.view_matrix()
        clip = m @ np.r_[point, 1.0]
        ndc = clip[:3] / clip[3]
        return QPointF((ndc[0] + 1) * 400, (1 - ndc[1]) * 300)

    def drag(modifiers, by):
        lo, hi = (np.asarray(v, float) for v in stock.bounds)
        start = np.r_[(lo[:2] + hi[:2]) / 2, hi[2]]  # the top of the material over the model's middle
        a, b = screen(start), screen(start + np.r_[by, 0.0, 0.0])
        left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        view.mousePressEvent(QMouseEvent(QMouseEvent.Type.MouseButtonPress, a, a, left, left, modifiers))
        view.mouseMoveEvent(QMouseEvent(QMouseEvent.Type.MouseMove, b, b, none, left, modifiers))
        view.mouseReleaseEvent(QMouseEvent(QMouseEvent.Type.MouseButtonRelease, b, b, left, none, modifiers))

    ctrl, alt = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.AltModifier
    x0, model0 = stock.x, placement.x
    drag(alt, 10.0)
    assert stock.x == pytest.approx(x0 + 10, abs=0.05) and placement.x == pytest.approx(model0)
    assert win.stock_editor.fields["x"].value() == pytest.approx(stock.x)
    assert "Alt+drag the material" in view.info.text()
    drag(ctrl | alt, -5.0)
    assert stock.x == pytest.approx(x0 + 5, abs=0.05) and placement.x == pytest.approx(model0 - 5, abs=0.05)
    drag(ctrl, 3.0)
    assert stock.x == pytest.approx(x0 + 5, abs=0.05) and placement.x == pytest.approx(model0 - 2, abs=0.05)


def test_the_support_pane_keeps_its_rows_together_in_a_tall_dock(win, app, cube_stl):
    """Support shares its place with the CAM material, a much taller pane: it is as tall as its own rows, not as
    the material's, so a tall dock does not spread its rows apart (the spare height goes below it)."""
    win.resize(1500, 1600)
    win.show()
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    win.plate.open_model(cube_stl)
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    win.model_viewer.placeBlockClicked.emit(win.placement.x, win.placement.y, 0, False)
    for _ in range(20):
        app.processEvents()
    page = win.support_box
    place, remove = win.b_place_block, win.b_remove_block
    assert win.b_gen_blocks.x() == place.x()
    assert win.b_gen_blocks.width() == place.width()
    assert abs(place.width() - remove.width()) <= 1
    assert win.cb_gen_everywhere.x() == remove.x()
    assert win.model_options.currentWidget() is page
    assert page.height() <= page.sizeHint().height() + 2 < win.stock_editor.sizeHint().height()
    edit = win.block_edit  # its two rows (Position, Size) sit together
    assert edit.height() <= edit.sizeHint().height() + 2
    # no gap above or below it: the material's pane, hidden, takes no room (it once spread the dock apart)
    layout = win.model_options.parentWidget().layout()
    order = [layout.itemAt(i).widget() for i in range(layout.count())]
    above = order[order.index(win.model_options) - 1]
    gap = layout.spacing() + 2
    assert win.model_options.y() - above.geometry().bottom() <= gap
    assert win.modifier_editor.y() - win.model_options.geometry().bottom() <= gap
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    for _ in range(20):
        app.processEvents()
    assert win.model_options.currentWidget() is win.stock_editor
    assert win.model_options.height() >= win.stock_editor.minimumSizeHint().height()  # the material's pane whole


def _hover_world(win, app, point):
    """Move the mouse (no button) over the Prepare view to the pixel showing world ``point`` (a move event sent
    to the view: the offscreen platform moves no real cursor)."""
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent

    mv = win.model_viewer
    w, h = mv.width(), mv.height()
    m = (mv.camera.proj_matrix(w / h) @ mv.camera.view_matrix()).astype(float)
    c = m @ np.array([*point, 1.0])
    at = QPointF(round((c[0] / c[3] + 1) / 2 * w), round((1 - c[1] / c[3]) / 2 * h))
    no = Qt.MouseButton.NoButton
    event = QMouseEvent(QEvent.Type.MouseMove, at, mv.mapToGlobal(at), no, no, Qt.KeyboardModifier.NoModifier)
    QtWidgets.QApplication.sendEvent(mv, event)
    app.processEvents()


def test_placing_blocks_shows_what_a_click_would_place(win, app, tmp_path):
    """Place blocks: under the mouse, the block a click would place (pink by default), or a red square on the bed
    where it would place none; a click places what was shown; the colours are Settings."""
    win.resize(1400, 900)
    win.show()
    win.plate.open_model(_bracket(tmp_path))  # T: pillar 105..115, plate 95..125 at Z 15..18
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    win.sp_place_size.setValue(4.0)
    win.b_place_block.setChecked(True)
    preview = win.model_viewer.block_preview
    assert preview.colors["block"] == pytest.approx((1.0, 0.412, 0.706), abs=0.01)  # pink
    assert preview.colors["miss"] == pytest.approx((1.0, 0.188, 0.188), abs=0.01)  # red
    cam = win.camera
    cam.target, cam.distance, cam.yaw, cam.pitch = np.array([110.0, 110.0, 8.0]), 120.0, -60.0, -55.0
    _hover_world(win, app, (120.0, 120.0, 15.0))  # the plate's underside: a block from the bed up to it
    shown = preview.block
    assert shown is not None and preview.miss is None
    assert (shown.z0, shown.z1) == pytest.approx((0, 15), abs=0.01) and shown.size[0] == pytest.approx(4.0)
    _click_world(win, app, (120.0, 120.0, 15.0))
    assert len(win.blocks) == 1 and win.blocks[0].center == pytest.approx(shown.center, abs=1e-6)
    cam.pitch = 60.0
    _hover_world(win, app, (100.0, 120.0, 18.0))  # the top of the plate: nothing above, a square on the bed
    assert preview.block is None and preview.miss is not None
    x, y, size = preview.miss
    assert (x, y) == pytest.approx((100, 120), abs=0.5) and size == pytest.approx(4.0)
    win.preferences["support_preview_color"] = "#00ff00"
    preview.set_colors(win.preferences)
    assert preview.colors["block"] == pytest.approx((0, 1, 0))
    win.b_place_block.setChecked(False)  # leaving the mode leaves nothing shown
    assert preview.block is None and preview.miss is None


def test_a_process_with_speeds_in_mm_per_s_is_named_in_messages_when_opened(win):
    """A process saved before each feature's speed became a percentage of the Print speed: opening it says which
    settings were not read (Messages), and the form shows the default percentages."""
    import gcodeproducer.core.workflows as wf
    from gcodeproducer.core.libraries.process_preset import ProcessPreset

    old = ProcessPreset("Old speeds", wf.FDM)
    pipe = old.slice_pipeline()
    pipe.step("fdm_emit").params.update(outer_wall_speed=25, infill_speed=70)
    old.set_pipeline(pipe)
    win.libset.processes.add(old)
    win.presets._reload_processes()
    win.presets.select_process(old.id)
    tree = win.messages.tree
    told = [tree.topLevelItem(i).toolTip(2) for i in range(tree.topLevelItemCount())]
    assert any("outer_wall_speed, infill_speed are no longer settings" in text for text in told)
    assert win.process_editor._seam_editor.values["outer_wall_speed_percent"] == 60


def test_infill_modifiers_are_drawn_edited_kept_and_sliced(win, app, tmp_path):
    """Model > Infill modifiers: three clicks draw one, its numbers can be typed, it stays with the model."""
    from tests.helpers import write_boxes

    win.plate.open_model(str(write_boxes(tmp_path / "block.stl", [(0, 0, 0, 30, 30, 12)])))
    editor = win.modifier_editor
    assert editor.isVisibleTo(win) and not win.modifiers
    cx, cy = win.placement.x, win.placement.y
    down = (0.0, 0.0, -1.0)
    editor.shape.setCurrentIndex(editor.shape.findData("rectangle"))
    editor.density.setValue(100)
    editor.draw.setChecked(True)
    assert win.model_viewer.cam_pick_mode == "sketch_modifier"
    win.picking._cam_pick(("sketch_modifier", np.array([cx - 5, cy - 4, 50.0]), down))
    win.picking._cam_pick(("sketch_modifier", np.array([cx + 5, cy + 4, 50.0]), down))
    # the top: the mouse passes 6 mm above the bed, looking along Y
    win.picking._hovered(("sketch_modifier", np.array([cx, cy - 80, 6.0]), (0.0, 1.0, 0.0)))
    assert "Height 6.000" in win.model_viewer.tool_readout
    win.picking._cam_pick(("sketch_modifier", np.array([cx, cy - 80, 6.0]), (0.0, 1.0, 0.0)))
    assert len(win.modifiers) == 1 and editor.items.count() == 1
    box = win.modifiers[0].box
    assert (box.x0, box.y1, box.z0, box.z1) == pytest.approx((cx - 5, cy + 4, 0.0, 6.0))
    assert len(win.model_viewer.modifier_edges) and not editor.current()
    editor.shape.setCurrentIndex(editor.shape.findData("circle"))  # for the next one, while drawing
    assert win.modifiers[0].shape == "rectangle"
    editor.cancel()
    assert win.model_viewer.cam_pick_mode == ""
    editor.items.setCurrentRow(0)
    assert editor.shape.currentData() == "rectangle" and len(win.model_viewer.modifier_focus)
    editor.fields["h"].setValue(4.0)  # typed
    assert win.modifiers[0].box.z1 == pytest.approx(4.0)
    # it moves with the model and is remembered with it
    win.sp_x.setValue(win.sp_x.value() + 10)
    assert win.modifiers[0].box.center[0] == pytest.approx(cx + 10)
    win.plate.open_model(win.model_path, replace=True)
    assert len(win.modifiers) == 1 and win.modifiers[0].box.z1 == pytest.approx(4.0)
    win.slicing.run_slice()
    _wait(win, app)
    layer = next(i for i, z in enumerate(win.program.layer_z) if 2.0 < z < 3.0)
    features = {ln.feature for ln in win.program.lines if ln.layer == layer}
    assert {"solid_infill", "infill"} <= features  # the volume is solid where the rest of that layer is sparse
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert not editor.isVisibleTo(win) and not len(win.model_viewer.modifier_edges)
