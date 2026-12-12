"""Headless GUI tests of CAM work: the setup, operations, references, tabs and 4-axis (offscreen Qt)."""

import json
import os
import time

import numpy as np

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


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
    # under support / material, after the FDM infill modifiers (hidden in CAM)
    assert order.index(refs) == order.index(win.modifier_editor) + 1 == order.index(win.model_options) + 2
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

    def answer(parent, prefs, key, level, title, text, question=False, default_no=False, cancel=False):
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


def test_the_model_is_centred_on_the_bed_or_in_the_material_below_its_scale(win, cube_stl):
    """Model pane: Center on bed, Center in material and Top to Z0 sit in one row under Rotate, Scale and Lock
    scale and over Lay flat, Place on face and Reset; Center in material centres the model in the material, and
    is offered only where the material has a size (CAM)."""
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    win.plate.open_model(cube_stl)
    grid = win.cb_scale_lock.parentWidget().layout()
    row = {
        button.text(): grid.getItemPosition(grid.indexOf(button))[:2]
        for button in win.place_box.findChildren(QtWidgets.QPushButton)
    }
    lock = grid.getItemPosition(grid.indexOf(win.cb_scale_lock))[0]
    assert [row[t] for t in ("Center on bed", "Center in material", "Top to Z0")] == [
        (lock + 1, 1),
        (lock + 1, 2),
        (lock + 1, 3),
    ]
    assert row["Lay flat"][0] == row["Place on face"][0] == row["Reset"][0] == lock + 2
    assert (
        grid.getItemPosition(grid.indexOf(win.sp_rot["z"]))[0]
        < grid.getItemPosition(grid.indexOf(win.sp_scale.cell))[0]
        < lock
    )
    stock = win.cam_editor.setup.stock
    stock.width = 0.0
    win.picking._stock_changed()
    assert not win.b_center_material.isEnabled()
    stock.x, stock.y, stock.width, stock.depth, stock.height = 10.0, 20.0, 100.0, 60.0, 20.0
    win.picking._stock_changed()
    assert win.b_center_material.isEnabled()
    win.b_center_material.click()
    assert (win.placement.x, win.placement.y) == (60.0, 50.0) and (win.sp_x.value(), win.sp_y.value()) == (60, 50)
    lo, hi = win.placed.bounds
    assert (lo[0] + hi[0]) / 2 == pytest.approx(60.0) and (lo[1] + hi[1]) / 2 == pytest.approx(50.0)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("fdm"))
    assert not win.b_center_material.isEnabled()  # no material to centre in
