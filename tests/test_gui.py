"""Headless GUI tests (offscreen Qt platform, no modal dialogs)."""

import json
import os
import time

import numpy as np

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


def test_work_session_file_roundtrip(win, cube_stl, tmp_path, monkeypatch):
    from gcodeproducer.gui.application.work_session import capture

    win.plate.open_model(cube_stl)
    win.plate.copy_plate_model()
    win.sp_x.setValue(150.0)
    win.presets.select_process("0-30-mm-draft")
    win.pipelines["fdm"].step("fdm_slice").params["layer_height"] = 0.25
    win.presets._mark_dirty()
    win.dock_view.hide()
    path = tmp_path / "plate.gcpsession"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    win.export_work_session()
    assert json.loads(path.read_text(encoding="utf-8"))["processes"]["fdm"]["name"] == win.cb_process.currentText()
    win.plate.delete_plate_model()
    win.dock_view.show()
    win.import_work_session()
    assert win.model_list.count() == 2 and win.plate_row == 1
    assert win.placement.x == 150 and win.dock_view.isHidden()
    assert win.process_id["fdm"] == "0-30-mm-draft" and win.dirty["fdm"]
    assert win.pipelines["fdm"].step("fdm_slice").params["layer_height"] == 0.25
    broken = capture(win)
    broken["models"][0]["path"] = str(tmp_path / "missing.stl")
    with pytest.raises(ValueError, match="Cannot load model"):
        win._restore_work_session(broken)
    assert win.model_list.count() == 2 and win.placement.x == 150


def test_default_work_session_resumes_cam_and_fdm_plate(win, cube_stl):
    from gcodeproducer.gui.application.main_window import MainWindow

    win.plate.open_model(cube_stl)
    win.plate.copy_plate_model()
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.sp_z.setValue(-3.0)
    win.close()
    reopened = MainWindow()
    try:
        assert reopened.workflow == "cam" and reopened.model_path == cube_stl
        assert reopened.placement.z == -3.0
        reopened.cb_workflow.setCurrentIndex(reopened.cb_workflow.findData("fdm"))
        assert len(reopened.plate_models) == 2 and reopened.plate_row == 1
    finally:
        reopened.close()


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


def test_save_writes_one_file_per_tool_for_manual_changes(win, tmp_path, monkeypatch):
    from gcodeproducer.core.gcode.program import GCodeProgram

    win.program = GCodeProgram.from_text("; tool one\nG0 X1\n; tool two\nG0 X2\n")
    win.program.machine = "cam"
    win.program.parts = [(0, "T1 6 mm"), (2, "T2 3 mm")]
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "job.nc"), ""))
    win.slicing.save_gcode()
    assert sorted(p.name for p in tmp_path.glob("job*")) == ["job_01_T1-6-mm.nc", "job_02_T2-3-mm.nc"]
    assert (tmp_path / "job_02_T2-3-mm.nc").read_text() == "; tool two\nG0 X2\n"
    assert "one per tool" in win.statusBar().currentMessage()


@pytest.mark.parametrize("workflow", ["cam", "fdm"])
def test_save_stale_preview_can_cancel_or_keep_and_remember(win, tmp_path, monkeypatch, workflow):
    import gcodeproducer.core.settings.preferences as app_settings
    from gcodeproducer.core.gcode.program import GCodeProgram

    if workflow == "cam":
        win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
        editor = win.cam_editor
        editor.set_tools(win.libset["tool"].all())
        editor.add_tool()
        editor.add_operation()
    text = "; previously generated\nG90\nG0 X1\n"
    win.program = GCodeProgram.from_text(text)
    win.program.machine = workflow
    if workflow == "cam":
        editor.cutter.stock.setValue(editor.cutter.stock.value() + 1)
        assert editor.operation().stock == editor.cutter.stock.value()
    else:
        win.slicing._set_stale()
    assert win.stale
    out = tmp_path / "job.nc"
    defaults = []

    def choose_path(*args):
        defaults.append(args[2])
        return str(out), ""

    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", choose_path)
    buttons = QtWidgets.QMessageBox.StandardButton
    answers = iter([buttons.No, buttons.Yes])
    shown = []

    def answer(box):
        shown.append(box.text())
        assert box.defaultButton() == box.button(buttons.No)
        box.checkBox().setChecked(True)
        return next(answers)

    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", answer)
    win.slicing.save_gcode()
    assert not defaults and not out.exists()
    assert app_settings.load(win.libset.root)["messages"]["cam_stale_export"]
    win.slicing.save_gcode()
    assert defaults[0].endswith(".nc" if workflow == "cam" else ".gcode")
    assert out.read_text() == text
    assert not app_settings.load(win.libset.root)["messages"]["cam_stale_export"]
    out.unlink()
    win.slicing.save_gcode()
    assert out.read_text() == text and win.stale
    assert len(shown) == 2 and all("previous G-code unchanged" in t for t in shown)
    assert win.messages.texts().count(shown[0]) == 3


def test_cam_export_warning_is_configurable_for_generated_program(win, tmp_path, monkeypatch):
    from gcodeproducer.core.gcode.program import GCodeProgram
    from gcodeproducer.gui.dialogs.settings_dialog import SettingsDialog

    # Switching workflows must not bypass warnings for the program being saved.
    win.workflow = "fdm"
    win.program = GCodeProgram.from_text("G0 X1\n")
    win.program.machine = "cam"
    win.cam_warnings = ["Check tool reach"]
    win.slicing._set_stale()
    dialog = SettingsDialog(win.preferences, win)
    dialog.message_checks["cam_stale_export"].setChecked(False)
    win.preferences = dialog.result_values()
    buttons = QtWidgets.QMessageBox.StandardButton
    prompts = []

    def decline(box):
        prompts.append(box.windowTitle())
        assert box.checkBox().text() == "Don't show this again"
        return buttons.No

    out = tmp_path / "job.nc"
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", decline)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(out), ""))
    win.slicing.save_gcode()
    assert prompts == ["Export with CAM warnings?"] and not out.exists()
    dialog.message_checks["cam_warnings_export"].setChecked(False)
    win.preferences = dialog.result_values()
    win.slicing.save_gcode()
    assert out.read_text() == "G0 X1\n" and len(prompts) == 1
    assert sum("generated G-code has CAM warnings" in t for t in win.messages.texts()) == 2
    dialog.close()


def test_camera_actions_are_grouped_in_toolbar(win):
    button = next(b for b in win.findChildren(QtWidgets.QToolButton) if b.text() == "Camera views")
    assert [a.text() for a in button.menu().actions() if not a.isSeparator()] == ["Iso", "Top", "Front", "Right", "Fit"]


def test_sections_and_setup(win):
    titles = [s._title for s in win.process_editor.sections]
    assert titles == ["Layers", "Skirt / brim", "Support", "Walls", "Top / bottom shells", "Infill", "Speed & travel"]
    rows = {k: win.setup_form.isRowVisible(r) for k, (_l, r, _c) in win.cons_rows.items()}
    assert rows == {"material": True, "nozzle": True, "tool": False}
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    rows = {k: win.setup_form.isRowVisible(r) for k, (_l, r, _c) in win.cons_rows.items()}
    assert rows == {"material": False, "nozzle": False, "tool": False}
    assert win.fdm_process_box.isHidden()
    assert not win.cam_scroll.isHidden()
    assert win.cam_editor.tool_combo.count() > 0
    ei = win.color_combo.findData("engagement")
    assert ei >= 0 and win.color_combo.model().item(ei).isEnabled()
    win.color_combo.setCurrentIndex(ei)
    assert win.state.color_mode == "engagement"
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    assert not win.color_combo.model().item(ei).isEnabled()
    assert win.state.color_mode == "feature"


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


def test_cam_multiple_models_auto_stock_and_session(win, cube_stl, monkeypatch):
    from gcodeproducer.core.cam.reference import Reference
    from gcodeproducer.gui.application.work_session import capture

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    win.copy_model_button.click()
    assert win.model_list.count() == 2 and win.plate_row == 1
    win.sp_x.setValue(195.0)
    win.sp_z.setValue(-2.0)
    lo, hi = win.assembly.bounds
    win.picking._auto_stock()
    stock = win.cam_editor.setup.stock
    np.testing.assert_allclose(stock.bounds[0], lo - stock.margin)
    np.testing.assert_allclose(stock.bounds[1], [hi[0] + stock.margin, hi[1] + stock.margin, hi[2]])
    win.cam_editor.add_tool()
    win.cam_editor.add_operation()
    op = win.cam_editor.operation()
    op.geometry = [Reference("face", [len(win.mesh.triangles)])]
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    saved = capture(win)
    win._restore_work_session(saved)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert win.model_list.count() == 2 and win.placement.z == -2.0
    op = win.cam_editor.setup.groups[0].operations[0]
    monkeypatch.setattr(win, "notify", lambda *args, **kwargs: None)
    win.plate.delete_plate_model()  # the referenced second model cannot be removed
    assert win.model_list.count() == 2
    win.model_list.setCurrentRow(0)
    win.plate.delete_plate_model()
    assert win.model_list.count() == 1
    assert op.geometry == [Reference("face", [0])]


def test_cam_three_models_keep_relative_poses_in_fdm(win, cube_stl):
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    win.plate.copy_plate_model()
    win.sp_rot["z"].setValue(25.0)
    win.sp_scale.setValue(75.0)
    win.plate.copy_plate_model()
    win.sp_z.setValue(-4.0)
    models = list(win.plate_models)
    before = win.assembly.vertices.copy()
    shift = -before[:, 2].min()
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    assert win.plate_models == models and win.plate_row == 2
    np.testing.assert_allclose(win.assembly.vertices, before + [0, 0, shift], atol=1e-9)
    assert win.sp_rot["z"].value() == 25.0 and win.sp_scale.value() == 75.0
    win.sp_y.setValue(80.0)
    after = win.assembly.vertices.copy()
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert win.sp_y.value() == 80.0
    np.testing.assert_allclose(win.assembly.vertices, after - [0, 0, after[:, 2].max()], atol=1e-9)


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
    win.supports.add_block()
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


def test_draw_reference_geometry_and_pick_it_in_compute_process(win, cube_stl, app):
    from gcodeproducer.core.cam import Reference

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    editor = win.cam_editor
    refs = win.reference_editor
    refs.z.setValue(-3)
    refs.start()
    mode = win.model_viewer.cam_pick_mode
    assert mode == "sketch_draw_circle_center" and refs.draw.isChecked()
    for point in ([150, 150, 100], [155, 150, 100]):
        win.picking._cam_pick((mode, point, [0, 0, -1], np.eye(4), [200, 200], [100, 100]))
    assert len(editor.setup.reference_shapes) == 1
    shape = editor.setup.reference_shapes[0]
    editor.add_tool()
    editor.add_operation()
    editor.pick_source.setCurrentIndex(editor.pick_source.findData("reference"))
    editor.pick.setCurrentIndex(editor.pick.findData("edge"))
    assert win.model_viewer.cam_pick_mode == "reference_edge" and not refs.draw.isChecked()
    mvp = np.diag([0.1, 0.1, 0.01, 1.0])
    mvp[0, 3] = mvp[1, 3] = -15
    win.picking._cam_pick(("reference_edge", [155, 150, 100], [0, 0, -1], mvp, [200, 200], [150, 100]))
    deadline = time.monotonic() + 15
    while win._cam_pick_task is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert win._cam_pick_task is None
    assert editor.operation().geometry == [Reference("drawing", [shape.id])]
    win._cam_pick_task = "stale reference pick"
    win.reference_editor.changed.emit()
    assert win._cam_pick_task is None
    editor.use_depth("end")
    saved = editor.setup.to_dict()
    win.plate.open_model(cube_stl, replace=True)
    assert editor.setup.to_dict() == saved
    assert win.reference_editor.items.count() == 1
    assert win.reference_editor.setup is editor.setup


def test_reference_pane_lives_in_model_dock_and_tools_toggle(win, cube_stl, app):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    refs = win.reference_editor
    model_dock = win.dock_prepare.widget().widget()
    assert refs.parentWidget() is model_dock and refs.parentWidget() is not win.cam_editor
    order = [model_dock.layout().itemAt(i).widget() for i in range(model_dock.layout().count())]
    assert order.index(refs) == order.index(win.model_options) + 1  # directly under support / material
    assert not refs.isVisibleTo(win)  # FDM: CAM construction geometry hidden
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    assert refs.isVisibleTo(win) and refs.isEnabled()
    assert refs.draw.text() == "Draw" and refs.draw.isCheckable()
    assert not [b for b in refs.findChildren(QtWidgets.QPushButton) if "Stop" in b.text()]
    # Buttons sit directly under the list, as in the tabs and support panes.
    body = refs.body
    items = [body.itemAt(i) for i in range(body.count())]
    list_index = next(i for i, it in enumerate(items) if it.widget() is refs.items)
    assert items[list_index + 1].layout().indexOf(refs.draw) >= 0
    # Clicking the highlighted Draw button again cancels; Esc in the view cancels too.
    refs.draw.click()
    assert refs.draw.isChecked() and win.model_viewer.cam_pick_mode.startswith("sketch_draw")
    refs.draw.click()
    assert not refs.draw.isChecked() and refs.mode == "" and win.model_viewer.cam_pick_mode == ""
    refs.draw.click()
    win.picking._cam_pick(
        (win.model_viewer.cam_pick_mode, [150, 150, 100], [0, 0, -1], np.eye(4), [200, 200], [100, 100])
    )
    assert refs.first is not None
    win.model_viewer.setFocus()
    QTest.keyClick(win.model_viewer, Qt.Key.Key_Escape)
    assert not refs.draw.isChecked() and refs.first is None and win.model_viewer.cam_pick_mode == ""
    assert not win.cam_editor.setup.reference_shapes


def test_reference_move_resize_and_remembered_delete(win, cube_stl, app, monkeypatch):
    from gcodeproducer.core.cam import Depth, Reference
    from gcodeproducer.core.cam.reference_shape import ReferenceShape

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    refs = win.reference_editor
    setup = win.cam_editor.setup
    setup.reference_shapes.append(ReferenceShape("rectangle", "edge", (140, 140), (150, 146), -2, "Pad"))
    refs.refresh(setup.reference_shapes[0].id)
    shape = setup.reference_shapes[0]
    assert refs.fields["x"].value() == 145 and refs.fields["a"].value() == 10 and refs.fields["b"].value() == 6
    stale = []
    win.slicing._set_stale = lambda *a: stale.append(True)
    # Numeric move / resize keep the ID and construction method
    refs.fields["x"].setValue(160)
    refs.fields["b"].setValue(8)
    assert shape.dimensions()[0][0] == 160 and np.allclose(shape.dimensions()[1], (5, 4))
    assert shape.construction == "edge" and stale
    refs.fields["a"].setValue(0.001)  # degenerate width is rejected, nothing changes
    refs.fields["a"].setValue(10)
    assert np.allclose(shape.dimensions()[1], (5, 4))
    # Click tools: Move puts the centre at the click on the shape's Z plane, Resize keeps the centre
    refs.buttons["move"].click()
    assert win.model_viewer.cam_pick_mode == "sketch_move" and refs.buttons["move"].isChecked()
    win.picking._cam_pick(("sketch_move", [150, 150, 50], [0, 0, -1], np.eye(4), [200, 200], [100, 100]))
    assert np.allclose(shape.dimensions()[0], (150, 150)) and shape.z == -2
    refs.buttons["resize"].click()
    assert refs.buttons["resize"].isChecked() and not refs.buttons["move"].isChecked()
    win.picking._cam_pick(("sketch_resize", [153, 157, 50], [0, 0, -1], np.eye(4), [200, 200], [100, 100]))
    assert np.allclose(shape.dimensions()[0], (150, 150)) and np.allclose(shape.dimensions()[1], (3, 7))
    refs.buttons["resize"].click()
    assert refs.mode == ""
    # Deletion asks (default No) and can be remembered in Settings -> Messages
    asked = []

    def answer(parent, prefs, key, level, title, text, question=False, default_no=False):
        asked.append((key, question, default_no))
        prefs.setdefault("messages", {})[key] = False  # "Don't show this again" + Yes
        return True

    monkeypatch.setattr("gcodeproducer.gui.application.main_window.show_message", answer)
    win.cam_editor.add_tool()
    win.cam_editor.add_operation()
    win.cam_editor.operation().end = Depth("geometry", reference=Reference("drawing", [shape.id]))
    refs.remove()
    assert setup.reference_shapes == [shape] and not asked  # in use: never asked, never deleted
    win.cam_editor.operation().end = Depth("bottom")
    refs.remove()
    assert asked == [("delete_reference", True, True)] and not setup.reference_shapes
    assert win.preferences["messages"]["delete_reference"] is False
    from gcodeproducer.core.settings.preferences import load

    assert load(win.libset.root)["messages"]["delete_reference"] is False
    setup.reference_shapes.append(ReferenceShape())
    refs.refresh(setup.reference_shapes[0].id)
    refs.remove()  # remembered: no second question
    assert len(asked) == 1 and not setup.reference_shapes


def test_cam_tree_depth_picking_and_persistence(win, cube_stl, app):
    from PyQt6.QtCore import Qt
    from gcodeproducer.core.cam import Reference

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    ed = win.cam_editor
    ed.add_tool()
    ed.add_operation()
    op = ed.operation()
    assert op.kind == "pocket"
    assert ed.cutter.feed_controls["standard_engagement_feed"].specialValueText() == "Tool default"
    assert ed.cutter.feed_controls["lead_in_feed_modifier"].specialValueText() == "Tool default"
    assert ed.cutter.feed_controls["plunge_feed_modifier"].specialValueText() == "Machine default"
    ed.cutter.feed_controls["plunge_feed_modifier"].setValue(20)
    assert ed.operation().plunge_feed_modifier == 20
    ed.cutter.feed_controls["plunge_feed_modifier"].setValue(0)
    ed.cutter.feed_controls["standard_engagement_feed"].setValue(150)
    assert op.standard_engagement_feed == 150
    ed.pick.setCurrentIndex(ed.pick.findData("face"))
    assert win.model_viewer.cam_pick_mode == "face"
    lo, hi = win.placed.bounds
    xy = (lo[:2] + hi[:2]) / 2
    origin = np.array([*xy, hi[2] + 30])
    win.picking._cam_pick(("face", origin, np.array([0, 0, -1]), np.eye(4), (200, 200), (100, 100)))
    deadline = time.monotonic() + 15
    while win._cam_pick_task is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert win._cam_pick_task is None and len(op.geometry) == 1
    ed.use_depth("start")
    assert op.start.source == "geometry" and op.start.reference == op.geometry[0]
    ed.accept_pick({"reference": Reference("face", [0]), "z_min": 0, "z_max": 0})
    ed.selections.currentItem().setCheckState(1, Qt.CheckState.Unchecked)
    assert len(op.geometry) == 1  # the unchecked reference is excluded from machining
    ed.use_depth("end")
    assert op.end.source == "geometry" and op.end.reference == Reference("face", [0])
    saved = ed.setup.to_dict()
    win.plate.open_model(cube_stl, replace=True)
    assert ed.setup.to_dict() == saved
    assert ed.cutter.feed_controls["standard_engagement_feed"].value() == 150
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    win.presets.select_process("0-20-mm-standard")
    assert ed.setup.to_dict() == saved
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    ed.rebuild((0, 0))
    ed.kind.setCurrentIndex(ed.kind.findData("profile"))
    ed.add_operation()
    assert [o.kind for o in ed.setup.groups[0].operations] == ["pocket", "profile"]
    ed.move(-1)
    assert [o.kind for o in ed.setup.groups[0].operations] == ["profile", "pocket"]
    ed.delete()
    assert [o.kind for o in ed.setup.groups[0].operations] == ["pocket"]


def test_cam_stock_shared_slot_top_zero_and_workflow_placement(win, cube_stl):
    from gcodeproducer.core.jobs.placement import fits, bed_rect

    win.plate.open_model(cube_stl)
    win.sp_z.setValue(7)
    fdm_xy = (win.placement.x, win.placement.y)
    assert win.model_options.currentWidget() is win.support_box
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert win.model_options.currentWidget() is win.stock_editor
    assert win.placed.bounds[1][2] == 0 and win.placed.bounds[0][2] == -20
    assert fits(win.placed, bed_rect(win._machine(), "cam"))
    assert win.sp_z.minimum() < 0 and win.b_drop.text() == "Top to Z0"
    win.stock_editor.fields["margin"].setValue(3)
    win.stock_editor.auto.click()
    stock = win.cam_editor.setup.stock
    assert (stock.width, stock.depth, stock.height, stock.top) == (26, 26, 23, 0)
    win.stock_editor.name.setText("Aluminium")
    win.stock_editor.name.editingFinished.emit()
    assert stock.material == "Aluminium"
    assert win.model_viewer.stock is stock and win.viewer.stock is stock
    win.sp_z.setValue(-2)
    assert win.placed.bounds[1][2] == -2
    win.plate.open_model(cube_stl, replace=True)
    assert win.cam_editor.setup.stock.to_dict() == stock.to_dict()
    assert win.placement.z == -2
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    assert (win.placement.x, win.placement.y) == fdm_xy
    assert win.placement.z == 0
    assert win.model_options.currentWidget() is win.support_box
    assert win.model_viewer.stock is None and win.viewer.stock is None
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert win.placement.z == 0
    win.placing.drop_model()
    assert win.placed.bounds[1][2] == 0


def test_a_four_axis_job_slices_and_is_previewed_on_the_part(win, cube_stl, app, monkeypatch):
    """CAM 4 Axis from the window: a Contour with no picked geometry on a round bar gives a program that turns A,
    drawn wrapped round the axis, with the turning stock as an operation output."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "warning", lambda *a: QMessageBox.StandardButton.Ok)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam4"))
    win.plate.open_model(cube_stl)
    editor = win.stock_editor
    editor.shape.setCurrentIndex(editor.shape.findData("cylinder"))
    win.picking._auto_stock()
    ed = win.cam_editor
    assert ed.setup.rotary == "a" and ed.kind.currentData() == "contour"
    ed.tool_combo.setCurrentIndex(ed.tool_combo.findText("End mill 3 mm", Qt.MatchFlag.MatchContains))
    ed.add_tool()
    ed.add_operation()
    op = ed.operation()
    assert op.kind == "contour" and not op.geometry
    op.stepover = 80
    win.slicing.run_slice()
    deadline = time.monotonic() + 60
    while win._worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert win._worker is None and win.program is not None
    turning = [line for line in win.program.iter_text() if line.startswith("G1") and " A" in line]
    assert len(turning) > 20 and win.program.rotary.letter == "A"
    assert [r.label for r in win.material_results][:2] == ["Initial material", "1.1 Contour"]
    tp = win.tp
    assert tp.line_turn is not None and abs(tp.line_turn[-1]) > 360 and tp.turn_along == 0
    axis = win.viewer.stock_axis
    assert axis is not None and axis.round
    names = np.asarray(tp.feature_names)[tp.feature]
    cutting = (tp.kind != 3) & ~np.isin(names, ["plunge", "lead_in", "lead_out"])  # (leads start above the stock)
    reach = axis.polar(tp.p1[cutting].astype(float))[2]  # every cutting move lies round the axis
    assert reach.max() <= axis.swing + 1e-3 and reach.min() > 9.9  # down to the cube's flats, 10 mm from it


def test_cam_material_output_and_unlock_controls(win, cube_stl, app, monkeypatch):
    from gcodeproducer.core.cam import Depth, Reference
    from PyQt6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "warning", lambda *a: QMessageBox.StandardButton.Ok)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    assert win.show_material_cb.isChecked() and win.state.show_material
    assert win.stock_editor.category.count() == 6
    win.stock_editor.category.setCurrentIndex(win.stock_editor.category.findData("hard_plastic"))
    assert win.cam_editor.setup.stock.category == "hard_plastic"
    win.picking._auto_stock()
    ed = win.cam_editor
    ed.add_tool()
    # Catalogue tools leave stickout to the user (it is how the tool sits in the collet): give this one some.
    win.libset["tool"].get(ed.setup.groups[0].tool_id).values["stickout"] = 30.0
    ed.add_operation()
    op = ed.operation()
    assert op.limit_by_model
    ed.limit_by_model.setChecked(False)  # this pocket cuts 1 mm into the top face of the model itself
    assert not op.limit_by_model
    assert op.auto_stepdown and not ed.cutter.stepdown.isEnabled()
    ed.cutter.doc_override.setChecked(True)
    assert not op.auto_stepdown and ed.cutter.stepdown.isEnabled()
    unlock, value = ed.cutter.rate_controls["feed"]
    unlock.setChecked(True)
    value.setValue(1200)
    assert op.unlock_feed and op.feed == 1200 and value.isEnabled()
    t = win.placed.vertices[win.placed.triangles]
    i = int(np.flatnonzero(np.all(np.isclose(t[:, :, 2], 0), axis=1))[0])
    op.geometry = [Reference("face", [i])]
    op.end = Depth("top", -1)
    win.slicing.run_slice()
    deadline = time.monotonic() + 20
    while win._worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert win._worker is None and win.program is not None
    assert win.material_results and win.material_output.isEnabled()
    # The material at the playback position comes first and is what is shown after slicing.
    assert win.material_output.count() == 3 and win.material_output.currentIndex() == 0
    assert win.material_output.itemText(0) == "At the playback position" and win.material_live is not None
    live = win.material_live

    def show():
        win.inspection._update_live_material()
        while live.pending:  # a long replay is spread over several redraws
            win.inspection._update_live_material()

    show()
    end = np.asarray(win.viewer.material_positions).copy()
    assert len(end)
    first = int(live.lines[0])
    win.playback.set_cursor(first - 1)
    show()
    whole = np.asarray(win.viewer.material_positions)
    assert np.all(live.heights == win.cam_editor.setup.stock.top)  # nothing cut yet at that line
    assert whole.shape != end.shape or not np.array_equal(whole, end)
    win.playback.set_cursor(len(win.program.lines) - 1)
    show()
    assert np.array_equal(np.asarray(win.viewer.material_positions), end)
    # The tool of the line under the cursor is given to the viewer; the library tool has a stickout.
    assert set(win.viewer.tool_solids) == {"flute", "stickout"}  # no chuck diameter on the machine: no chuck
    assert set(win.viewer.tool_style) == {"flute", "stickout", "chuck"}
    win.viewer.set_tool_style(
        {
            **win.preferences,
            "preview_show_chuck": False,
            "preview_tool_transparency": 40,
            "preview_flute_color": "#ff0000",
        }
    )
    assert set(win.viewer.tool_style) == {"flute", "stickout"}
    assert win.viewer.tool_style["flute"] == pytest.approx((1.0, 0.0, 0.0, 0.6))
    win.viewer.set_tool_style(win.preferences)
    win.material_output.setCurrentIndex(1)
    assert win.state.layer_min > win.state.layer_max >= 0  # empty, not GL's -1/unlimited sentinel
    assert win.viewer.cursor == -1 and not win.layer_slider.isEnabled()
    win.material_output.setCurrentIndex(2)
    assert win.layer_slider.isEnabled()
    assert win.viewer.material_positions is win.material_results[2].positions
    win.material_output.setCurrentIndex(0)
    assert win.layer_slider.isEnabled() and win.playback.isEnabled()
    win.show_material_cb.setChecked(False)
    assert not win.state.show_material and not win.model_viewer.show_material
    value.setValue(1300)
    assert not win.material_results and not win.material_output.isEnabled()


def test_depth_of_cut_override_is_next_to_feed_and_persists_independently(win):
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.core.cam.cutting import resolve_cutting

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    ed = win.cam_editor
    ed.add_tool()
    ed.add_operation()
    op = ed.operation()
    form = ed.details.layout()
    feed_row, _ = form.getWidgetPosition(ed.cutter.rate_controls["feed"][0])
    doc_row, _ = form.getWidgetPosition(ed.cutter.doc_override)
    assert doc_row == feed_row + 1
    assert not ed.cutter.doc_override.isChecked() and op.auto_stepdown and not ed.cutter.stepdown.isEnabled()
    ed.cutter.set_calculated({"stepdown": 0.6})
    ed.cutter.doc_override.setChecked(True)
    ed.cutter.stepdown.setValue(0.4)
    assert not op.auto_stepdown and op.stepdown == 0.4 and ed.cutter.stepdown.isEnabled()
    assert not op.unlock_feed and not op.unlock_rpm and not op.unlock_lead_feed
    ed.cutter.set_calculated({"stepdown": 0.9})
    assert ed.cutter.stepdown.value() == 0.4  # requested override is never replaced by async calculated output
    ed.set_setup(CAMSetup.from_dict(ed.setup.to_dict()))
    assert ed.cutter.doc_override.isChecked() and ed.cutter.stepdown.value() == 0.4
    tool = next(t for t in ed.tools if t.id == ed.setup.groups[0].tool_id)
    tool.values["max_doc"] = 0.3
    assert resolve_cutting(win._machine(), tool, ed.setup.stock, ed.operation()).stepdown == 0.3
    ed.cutter.doc_override.setChecked(False)
    assert ed.operation().auto_stepdown and not ed.cutter.stepdown.isEnabled()


def test_new_cam_tool_enables_material_calculation(win, monkeypatch):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog
    from PyQt6.QtWidgets import QInputDialog

    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **kw: ("Material calculator", True))
    dialog = LibraryDialog(win.libset, win, "tool")
    dialog._new()
    tool = win.libset["tool"].get("material-calculator")
    assert tool.get("auto_cutting_data") is True
    assert tool.get("steel_chip_load") > 0 and tool.get("hard_plastic_sfm") > 0
    dialog.close()


def test_material_tables_keep_order_mark_active_and_auto_depth_refreshes_after_save(win):
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.cam_editor.setup.stock.category = "non_iron_metal"
    tool = Profile(
        "tool",
        "Different material depths",
        values={"diameter": 4, "max_doc": 2, "soft_wood_pocket_axial": 10, "non_iron_metal_pocket_axial": 17.5},
    )
    win.libset["tool"].add(tool)
    ed = win.cam_editor
    ed.set_tools(win.libset["tool"].all())
    ed.tool_combo.setCurrentIndex(ed.tool_combo.findData(tool.id))
    ed.add_tool()
    ed.add_operation()
    assert ed.cutter.stepdown.value() == 0.7
    assert "Non-iron metal" in ed.cutter.cutting_summary.text() and "Pocket 17.5% D" in ed.cutter.cutting_summary.text()
    dlg = LibraryDialog(win.libset, win, "tool", tool.id)
    editor = dlg.editor_area.widget()
    from gcodeproducer.core.cam.cam_constants import MATERIALS

    groups = list(dict.fromkeys(p.group for p in editor.params if p.group.startswith("Cut data:")))
    assert [g.split(" — ")[0] for g in groups] == [f"Cut data: {m[1]}" for m in MATERIALS]
    assert "Non-iron metal" in groups[-2] and "active CAM material" in groups[-2]
    assert editor._widgets["soft_wood_pocket_axial"].value() == 10  # no copying wood values to metal
    assert "Non-iron metal" in dlg.hint.text()
    editor._widgets["non_iron_metal_pocket_axial"].setValue(12)
    dlg.accept()
    win.libset.save()
    win._reload_machines(win.cb_machine.currentData())
    assert ed.cutter.stepdown.value() == 0.48
    assert "Pocket 12% D" in ed.cutter.cutting_summary.text()
    tool.values["non_iron_metal_profile_axial"] = 30
    ed.kind.setCurrentIndex(ed.kind.findData("profile"))
    ed.add_operation()
    assert ed.cutter.stepdown.value() == 1.2 and "Profile 30% D" in ed.cutter.cutting_summary.text()


def test_highest_tool_number_shown_only_with_tool_changer(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    machine = win.libset.machines.all("cam")[0]
    dlg = LibraryDialog(win.libset, win, "machine", machine.id)
    editor = dlg.editor_area.widget()
    highest = editor._widgets["max_tool_number"]
    assert editor.values["auto_tool_change"] and not highest.isHidden()
    editor._setters["auto_tool_change"](False)
    assert highest.isHidden()
    editor._setters["auto_tool_change"](True)
    assert not highest.isHidden()
    dlg.reject()


def test_tool_pocket_axial_pending_text_saves_before_dialog_closes(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog
    from gcodeproducer.core.libraries.library_set import LibrarySet

    tool = win.libset["tool"].all()[0]
    dlg = LibraryDialog(win.libset, win, "tool", tool.id)
    from gcodeproducer.core.cam.cam_constants import MATERIALS

    expected = {f"{key}_pocket_axial": 37.5 + i for i, (key, *_) in enumerate(MATERIALS)}
    for name, value in expected.items():
        spin = dlg.editor_area.widget()._widgets[name]
        spin.lineEdit().setText(str(value))  # keyboard tracking off; no valueChanged/focus-out yet
    dlg.accept()
    win.libset.save()
    loaded = LibrarySet(win.libset.root).load()["tool"].get(tool.id)
    reopened = LibraryDialog(win.libset, win, "tool", tool.id)
    for name, value in expected.items():
        assert loaded.get(name) == value
        assert reopened.editor_area.widget()._widgets[name].value() == value
    reopened.close()


def test_switching_library_profile_or_tab_commits_pending_numeric_text(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog
    from gcodeproducer.core.libraries.libraries_constants import KINDS
    from gcodeproducer.core.libraries.library_set import LibrarySet

    tool = win.libset["tool"].all()[0]
    dlg = LibraryDialog(win.libset, win, "tool", tool.id)
    dlg.editor_area.widget()._widgets["soft_wood_pocket_axial"].lineEdit().setText("42.5")
    row = dlg.lst.currentRow()
    dlg.lst.setCurrentRow((row + 1) % dlg.lst.count())
    assert tool.get("soft_wood_pocket_axial") == 42.5
    other = dlg._current()
    dlg.editor_area.widget()._widgets["steel_pocket_axial"].lineEdit().setText("18.5")
    dlg.tabs.setCurrentIndex(KINDS.index("machine"))
    assert other.get("steel_pocket_axial") == 18.5
    dlg.accept()
    win.libset.save()
    loaded = LibrarySet(win.libset.root).load()
    assert loaded["tool"].get(tool.id).get("soft_wood_pocket_axial") == 42.5
    assert loaded["tool"].get(other.id).get("steel_pocket_axial") == 18.5


def test_settings_dialog_persists_preferences_and_marks_cam_stale(win, monkeypatch, tmp_path):
    import gcodeproducer.core.settings.preferences as app_settings
    from gcodeproducer.gui.dialogs.settings_dialog import SettingsDialog

    assert win.preferences == app_settings.DEFAULTS
    captured = {}

    def fake_exec(self):
        captured["dialog"] = self
        self.editor._set("stock_resolution", 0.1)
        self.editor._set("skip_air_cuts", False)
        return 1

    monkeypatch.setattr(SettingsDialog, "exec", fake_exec)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.program = object()
    win.stale = False
    win.edit_settings()
    assert win.preferences["stock_resolution"] == pytest.approx(0.1)
    assert win.preferences["skip_air_cuts"] is False
    assert app_settings.load(win.libset.root)["stock_resolution"] == pytest.approx(0.1)
    assert win.stale  # generated CAM output depends on preferences
    dlg = SettingsDialog(win.preferences, win)
    dlg._defaults()
    assert dlg.result_values() == app_settings.DEFAULTS
    dlg.close()


def test_feature_list_has_hsm_and_conflict_tooltips(win):
    from gcodeproducer.core.gcode.gcode_constants import FEATURE_LABELS, FEATURE_TOOLTIPS

    assert FEATURE_LABELS["hsm"] == "HSM" and "low horizontal" in FEATURE_TOOLTIPS["hsm"]
    assert "conflict" in FEATURE_TOOLTIPS and "collision" in FEATURE_TOOLTIPS
    assert "(low horizontal" not in win.cam_editor.cutter.feed_controls["low_engagement_feed"].specialValueText()


def test_messages_dock_records_and_dont_show_again(win, monkeypatch):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QMessageBox
    import gcodeproducer.core.settings.preferences as app_settings

    assert win.dockWidgetArea(win.dock_messages) == Qt.DockWidgetArea.BottomDockWidgetArea
    assert any(win.dock_messages.toggleViewAction() in a.menu().actions() for a in win.menuBar().actions() if a.menu())
    shown = []

    def fake_exec(box):
        shown.append(box.text())
        box.checkBox().setChecked(True)  # user ticks "Don't show this again"
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    win.notify("slice_failed", "error", "Slice failed", "boom")
    assert shown == ["boom"]
    assert win.preferences["messages"]["slice_failed"] is False
    assert app_settings.load(win.libset.root)["messages"]["slice_failed"] is False  # persisted
    win.notify("slice_failed", "error", "Slice failed", "again")
    assert shown == ["boom"]  # suppressed pop-up
    assert any("again" in t for t in win.messages.texts())  # still recorded
    assert win.messages.counts["error"] == 2
    win.log("LEAD2 WARNING: something odd")
    assert any("something odd" in t for t in win.messages.texts())


def test_dont_ask_again_never_remembers_no(win, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    def fake_exec(box):
        box.checkBox().setChecked(True)
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    assert win.notify("outside_volume", "warning", "Outside", "continue?", question=True) is False
    assert win.preferences["messages"]["outside_volume"] is True


def test_area_order_uses_global_default_and_operation_override(win):
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.gui.dialogs.settings_dialog import SettingsDialog

    win.preferences["default_area_order"] = "depth"
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    ed = win.cam_editor
    ed.defaults = win.preferences
    ed.add_tool()
    ed.kind.setCurrentIndex(ed.kind.findData("pocket"))
    ed.add_operation()
    assert ed.operation().area_order == "depth"
    assert ed.area_order.currentData() == "depth"
    ed.area_order.setCurrentIndex(ed.area_order.findData("area"))
    saved = CAMSetup.from_dict(ed.setup.to_dict())
    assert saved.groups[0].operations[0].area_order == "area"
    ed.set_setup(saved)
    assert ed.area_order.currentData() == "area"
    dlg = SettingsDialog(win.preferences, win)
    dlg._defaults()
    assert dlg.result_values()["default_area_order"] == "area"
    dlg.close()
    assert ed.operation().area_order == "area"  # global defaults never rewrite saved operations


def test_holding_tabs_click_tools_model_persistence_and_shared_slot(win, cube_stl):
    import json
    from gcodeproducer.core.cam.tabs import tab_pick
    from gcodeproducer.core.cam.planning import highlight_geometry

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    win.picking._auto_stock()
    editor = win.stock_editor.tabs
    assert editor.setup is win.cam_editor.setup
    assert win.cam_editor.operation() is None  # tabs do not need an operation selected
    editor.place.click()
    assert win.model_viewer.cam_pick_mode == "tab" and editor.place.isChecked()
    lo, hi = win.placed.bounds
    origin = [hi[0] + 10, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]
    result = tab_pick(win.placed, editor.setup, "tab", origin, [-1, 0, 0])
    editor.accept_pick(result)
    assert len(editor.setup.tabs) == 1 and editor.list.count() == 1
    saved = json.loads(win.settings.value(win.plate._model_key("cam", cube_stl)))
    assert len(saved["tabs"]) == 1 and saved["groups"] == []
    out = highlight_geometry((win.placed, None, editor.setup.stock, None, editor.setup.tabs))
    assert len(out["tabs"]) == 1  # overlay is available even without any tool groups
    win.plate.open_model(cube_stl, replace=True)
    assert len(editor.setup.tabs) == 1
    assert editor.setup is win.cam_editor.setup
    editor.list.setCurrentRow(0)
    editor.width.setValue(6)
    assert editor.setup.tabs[0].width == 6
    editor.remove.click()
    assert win.model_viewer.cam_pick_mode == "tab_remove"
    win.picking._cam_selection_exited()
    assert not editor.remove.isChecked() and not win.model_viewer.cam_pick_mode
    editor.delete_selected()
    assert not editor.setup.tabs
    assert json.loads(win.settings.value(win.plate._model_key("cam", cube_stl)))["tabs"] == []


def test_settings_dialog_messages_section(win):
    import gcodeproducer.core.settings.preferences as app_settings
    from gcodeproducer.gui.dialogs.settings_dialog import SettingsDialog

    dlg = SettingsDialog(win.preferences, win)
    assert set(dlg.message_checks) == set(app_settings.MESSAGES)
    dlg.message_checks["cam_warnings"].setChecked(False)
    assert dlg.result_values()["messages"]["cam_warnings"] is False
    dlg._defaults()
    assert dlg.result_values()["messages"]["cam_warnings"] is True
    dlg.close()


def test_an_unexpected_dialog_fails_the_test_instead_of_hanging_it(win):
    UnexpectedDialog = AssertionError  # conftest.UnexpectedDialog is one
    # A failed slice reports through a modal message box; offscreen that would block for ever.
    with pytest.raises(UnexpectedDialog, match="boom"):
        win.notify("slice_failed", "error", "Slice failed", "boom")
    from PyQt6.QtWidgets import QFileDialog, QMessageBox

    with pytest.raises(UnexpectedDialog, match="QFileDialog.getSaveFileName"):
        QFileDialog.getSaveFileName(win, "Save")
    with pytest.raises(UnexpectedDialog, match="QMessageBox.question"):
        QMessageBox.question(win, "Sure?", "Really")


def test_a_session_not_read_in_full_is_kept_until_something_changes(win, cube_stl):
    """Operations this version cannot read are reported, and closing does not make their loss final."""
    from PyQt6.QtCore import QSettings

    from gcodeproducer.core.cam.cam_constants import SETUP_SCHEMA
    from gcodeproducer.gui.application.application_constants import WORK_SESSION_KEY
    from gcodeproducer.gui.application.main_window import MainWindow

    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    win.close()
    settings = QSettings("GCodeProducer", os.environ["GCODEPRODUCER_SETTINGS"])
    session = json.loads(settings.value(WORK_SESSION_KEY))
    session["cam"]["setup"]["schema"] = 99
    session["cam"]["setup"]["groups"] = [
        {"tool_id": "t", "operations": [{"kind": "from_the_future", "name": "Later kind", "start": {}, "end": {}}]}
    ]
    stored = json.dumps(session)
    settings.setValue(WORK_SESSION_KEY, stored)
    settings.sync()

    reopened = MainWindow()
    try:
        told = [
            reopened.messages.tree.topLevelItem(i).toolTip(2) for i in range(reopened.messages.tree.topLevelItemCount())
        ]
        assert any("Later kind" in text and "newer version" in text and "kept as it was" in text for text in told)
        assert reopened.cam_editor.setup.groups[0].operations == []
        reopened.camera.yaw += 10  # looking round is not a change to the work
    finally:
        reopened.close()
    settings.sync()
    assert settings.value(WORK_SESSION_KEY) == stored  # nothing changed: the stored session is as it was

    changed = MainWindow()
    try:
        changed.sp_z.setValue(-2.0)  # the user moves the model: the session is theirs to store again
    finally:
        changed.close()
    settings.sync()
    after = json.loads(settings.value(WORK_SESSION_KEY))
    assert after["models"][0]["placement"]["z"] == -2.0
    assert after["cam"]["setup"]["schema"] == SETUP_SCHEMA and after["cam"]["setup"]["groups"][0]["operations"] == []


def test_a_saved_cam_setup_states_its_format_and_reports_a_newer_one():
    from gcodeproducer.core.cam.cam_constants import SETUP_SCHEMA
    from gcodeproducer.core.cam.cam_setup import CAMSetup

    assert CAMSetup().to_dict()["schema"] == SETUP_SCHEMA and CAMSetup().left_out() == []
    assert CAMSetup.from_dict({}).newer is None  # a setup saved before the format was numbered
    newer = CAMSetup.from_dict({"schema": SETUP_SCHEMA + 1, "stock": {"margin": 2.0}, "something_new": True})
    assert newer.newer == SETUP_SCHEMA + 1 and newer.stock.margin == 2.0
    assert "newer version" in newer.left_out()[0]
    assert newer.to_dict()["schema"] == SETUP_SCHEMA  # saved again, it is this version's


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


def test_tool_v_angle_is_shown_only_for_tools_it_shapes(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    tool = win.libset["tool"].all()[0]
    dialog = LibraryDialog(win.libset, win, "tool", tool.id)
    editor = dialog.editor_area.widget()
    angle = editor._widgets["vangle"]
    shown = {}
    for kind in ("endmill", "ballnose", "vbit", "drill", "chamfer", "facemill", "engraver"):
        editor._setters["type"](kind)
        shown[kind] = not angle.isHidden()
    assert shown == {
        "endmill": False,
        "ballnose": False,
        "vbit": True,
        "drill": False,
        "chamfer": False,
        "facemill": False,
        "engraver": True,
    }
    dialog.reject()


def test_a_large_model_is_drawn_from_a_reduced_copy_and_used_whole(win):
    from tools import check_example_part

    path = str(check_example_part.MODEL)  # 5,080 triangles
    win.preferences.update(view_reduce=True, view_max_triangles=600)
    win.plate.open_model(path)
    assert len(win.mesh.triangles) == 5080 and len(win.placed.triangles) == 5080  # what is placed, picked, sliced
    drawn = win.model_viewer.triangles
    assert 300 < len(drawn) <= 600
    # The copy lies where the model does, and follows it.
    lo, hi = win.placed.bounds
    assert np.allclose(win.model_viewer.vertices.min(axis=0), lo, atol=1.5)
    assert np.allclose(win.model_viewer.vertices.max(axis=0), hi, atol=1.5)
    win.sp_x.setValue(win.sp_x.value() + 25)
    win.placing.rotate_model("z", 90)
    lo, hi = win.placed.bounds
    assert np.allclose(win.model_viewer.vertices.min(axis=0), lo, atol=1.5)
    assert np.allclose(win.model_viewer.vertices.max(axis=0), hi, atol=1.5)
    assert len(win.view_meshes._kept) == 1  # made once, not at every move
    win.plate.copy_plate_model()  # two on the plate share the limit, and are still told apart
    assert 300 < len(win.model_viewer.triangles) <= 600 and len(win.model_viewer.model_ends) == 2
    assert len(win.assembly.triangles) == 2 * 5080
    win.plate.delete_plate_model()
    win.preferences["view_reduce"] = False
    win._update_scene()
    assert len(win.model_viewer.triangles) == 5080  # switched off: the model itself is drawn


def test_library_dialog_exports_imports_and_adds_built_ins(win, tmp_path, monkeypatch):
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    dialog = LibraryDialog(win.libset, win, "tool", "end-mill-3-mm")
    one, everything = tmp_path / "one.json", tmp_path / "all"
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(one), ""))
    dialog._export_one()
    assert [p["id"] for p in json.loads(one.read_text(encoding="utf-8"))["profiles"]] == ["end-mill-3-mm"]
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(everything), ""))
    dialog._export_all()  # no extension typed: .json is added
    exported = json.loads((tmp_path / "all.json").read_text(encoding="utf-8"))["profiles"]
    assert len(exported) == len(win.libset["tool"]) and "Exported" in dialog.hint.text()

    # A file with a changed tool, a new tool and a nozzle: asked once about the one that differs.
    changed = dict(exported[[p["id"] for p in exported].index("end-mill-3-mm")])
    changed["values"] = {**changed["values"], "flutes": 3}
    incoming = tmp_path / "incoming.json"
    nozzle = Profile("nozzle", "1.2 mm", values={"diameter": 1.2}).to_dict()
    new_tool = Profile("tool", "Compression 6 mm", values={"diameter": 6.0}).to_dict()
    incoming.write_text(json.dumps([changed, new_tool, nozzle]), encoding="utf-8")
    monkeypatch.setattr(QtWidgets.QFileDialog, "getOpenFileName", lambda *a: (str(incoming), ""))
    asked = []
    monkeypatch.setattr(dialog, "ask_existing", lambda names: asked.append(names) or "replace")
    dialog._import()
    assert asked == [["End mill 3 mm"]]
    assert win.libset["tool"].get("end-mill-3-mm").resolved()["flutes"] == 3
    assert "compression-6-mm" in win.libset["tool"].ids() and "1-2-mm" in win.libset["nozzle"].ids()
    assert "2 added, 1 replaced" in dialog.hint.text()
    monkeypatch.setattr(dialog, "ask_existing", lambda names: None)  # cancelled: nothing changes
    changed["values"]["flutes"] = 4
    incoming.write_text(json.dumps([changed]), encoding="utf-8")
    dialog._import()
    assert win.libset["tool"].get("end-mill-3-mm").resolved()["flutes"] == 3
    # A file that is not profiles is refused with its reason.
    incoming.write_text("{ nope", encoding="utf-8")
    said = []
    monkeypatch.setattr(QtWidgets.QMessageBox, "warning", lambda parent, title, text: said.append(text))
    dialog._import()
    assert said and "could not be read as JSON" in said[0]

    # Built-ins that were deleted come back; the user's own are left alone.
    win.libset["tool"].remove("end-mill-6-mm")
    before = len(win.libset["tool"])
    dialog._add_builtins()
    assert len(win.libset["tool"]) == before + 1 and "Added 1 built-in" in dialog.hint.text()
    assert win.libset["tool"].get("end-mill-3-mm").resolved()["flutes"] == 3
    dialog._add_builtins()
    assert "already in the library" in dialog.hint.text()
    dialog.reject()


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


def test_laser_work_from_the_window_offers_laser_machines_and_burns_a_program(win, cube_stl, app, monkeypatch):
    """Laser 3D: the machines offered are laser machines, the setup has one tool group (the beam), the Operation
    pane shows the laser's settings instead of a cutter's, and slicing writes a program with S words and no Z."""
    from PyQt6.QtWidgets import QMessageBox

    from gcodeproducer.core.cam import Reference

    monkeypatch.setattr(QMessageBox, "warning", lambda *a: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    cam_machines = [win.cb_machine.itemText(i) for i in range(win.cb_machine.count())]
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("laser"))
    assert win.workflow == "cam" and win.laser and win.dock_process.windowTitle() == "Laser setup"
    machines = [win.cb_machine.itemText(i) for i in range(win.cb_machine.count())]
    assert machines == ["Generic 400 Laser", "Generic 400 Laser with Z and rotary"] and not set(machines) & set(
        cam_machines
    )
    win.plate.open_model(cube_stl)
    win.picking._auto_stock()
    ed = win.cam_editor
    assert ed.setup.laser and [g.tool_id for g in ed.setup.groups] == ["laser"]
    assert [ed.kind.itemData(i) for i in range(ed.kind.count())] == ["pocket", "profile", "contour"]
    ed.rebuild((0, None))
    ed.kind.setCurrentIndex(ed.kind.findData("pocket"))
    ed.add_operation()
    op, form, row = ed.operation(), ed.operation_form, ed.work.laser_row
    assert op.kind == "pocket" and op.strategy == "wall_parallel" and not op.limit_by_model and not op.auto_stepdown
    assert (
        form.isRowVisible(row)
        and not form.isRowVisible(ed.cutter.stepover)
        and not form.isRowVisible(ed.cutter.lead_arcs.rows[0])
    )
    assert not form.isRowVisible(ed.cutter.doc_override) and not form.isRowVisible(ed.limit_by_model)
    assert [ed.strategy.itemText(i) for i in range(ed.strategy.count())] == [
        "Wall-parallel contours",
        "Raster lines X",
        "Raster lines Y",
    ]
    ed.strategy.setCurrentIndex(ed.strategy.findData("raster_x"))  # lines: they may be further apart than the beam
    assert op.strategy == "raster_x"
    row.power.setValue(60)
    row.feed.setValue(2000)
    row.passes.setValue(2)
    row.depth.setValue(0.25)
    row.distance.setValue(1.0)
    row.air.setChecked(False)
    assert (op.laser.power, op.laser.feed, op.laser.passes, op.stepdown) == (60, 2000, 2, 0.25)
    assert op.laser.line_distance == 1.0 and not op.laser.air
    op.geometry = [Reference("stock_face", [1])]  # the top of the material
    win.slicing.run_slice()
    deadline = time.monotonic() + 60
    while win._worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert win._worker is None and win.program is not None
    text = list(win.program.iter_text())
    burning = [line for line in text if line.startswith("G1")]
    assert len(burning) > 10 and any(" S600" in line for line in burning) and any(" F2000" in line for line in burning)
    assert not any(" Z" in line for line in text if line.startswith(("G0", "G1")))  # this machine has no Z axis
    assert "M4 S0 ;laser on, no power" in text and not any(line.startswith("M8") for line in text)
    assert win.tp is not None and win.tp.stats["est_time_s"] > 0
    # Color by: Laser power is chosen for laser work (Tool engagement is a cutter's), and the passes are drawn
    # at their depths though the program has no Z.
    combo = win.color_combo
    assert combo.currentData() == "power" and "Laser power" in win.legend.text()
    assert not combo.model().item(combo.findData("engagement")).isEnabled()
    burning = np.isfinite(win.tp.engagement)
    assert set(np.round(win.tp.p1[burning, 2], 3)) == {-0.25, -0.5}
    # Laser 4D: the turning axis, Contour only, its lines along or around the axis.
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("laser4"))
    assert win.laser and ed.setup.laser and ed.setup.rotary == "a" and win.setup_form.isRowVisible(win.cb_rotary)
    assert [ed.kind.itemData(i) for i in range(ed.kind.count())] == ["contour"]
    ed.rebuild((0, None))
    ed.add_operation()
    assert ed.operation().kind == "contour" and ed.operation().strategy == "around" and ed.operation().laser.passes == 0
    assert [ed.strategy.itemText(i) for i in range(ed.strategy.count())] == ["Raster around A", "Raster along X"]
    assert form.isRowVisible(ed.work.laser_row) and not form.isRowVisible(ed.work.rotary_row)
    # Back to cutter work: the cutter's rows and machines again.
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    assert not win.laser and not win.cam_editor.setup.laser
    assert [win.cb_machine.itemText(i) for i in range(win.cb_machine.count())] == cam_machines
    assert form.isRowVisible(ed.cutter.stepover) and not form.isRowVisible(ed.work.laser_row)
    assert ed.kind.count() == 4 and not win.setup_form.isRowVisible(win.cb_rotary)
    assert combo.currentData() != "power" and not combo.model().item(combo.findData("power")).isEnabled()
