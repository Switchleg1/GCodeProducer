"""Application undo/redo, modal histories and face-to-surface placement."""

import copy
import os
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setenv("GCODEPRODUCER_LIBRARY", str(tmp_path / "library"))
    name = "pytest_history_" + tmp_path.name
    monkeypatch.setenv("GCODEPRODUCER_SETTINGS", name)
    settings = QSettings("GCodeProducer", name)
    settings.clear()
    from gcodeproducer.gui.application.main_window import MainWindow

    w = MainWindow()
    # Geometry/highlight submission isn't relevant to editor history tests.
    w._cam_highlight_timer.start = lambda: None
    yield w
    w.close()
    settings.clear()


def form_visible(editor, row):
    """Whether ``row`` is shown in the operation form of the CAM editor."""
    return editor.operation_form.isRowVisible(row)


def flush(w):
    w.history.scan()
    w.history.flush()


def model(w):
    w.plate.open_model("examples/cube20.stl")
    flush(w)


def cam(w):
    model(w)
    w.cb_workflow.setCurrentIndex(w.cb_workflow.findData("cam"))
    flush(w)
    w.cam_editor.add_tool()
    flush(w)
    w.cam_editor.add_operation()
    flush(w)
    return w.cam_editor


def test_placement_undo_redo_and_branch(win):
    model(win)
    old = win.placement.x
    win.sp_x.setValue(old + 13)
    flush(win)
    win.history.undo()
    assert win.placement.x == old
    assert win.sp_x.value() == old
    win.history.redo()
    assert win.placement.x == old + 13
    win.history.undo()
    win.sp_x.setValue(old + 7)
    flush(win)
    assert not win.history.redo_action.isEnabled()
    assert win.placement.x == old + 7


def test_fdm_plate_copy_and_delete_undo(win):
    model(win)
    win.plate.copy_plate_model()
    flush(win)
    assert win.model_list.count() == 2 and win.plate_row == 1
    copy_x = win.placement.x
    win.plate.delete_plate_model()
    flush(win)
    assert win.model_list.count() == 1
    win.history.undo()
    assert win.model_list.count() == 2 and win.plate_row == 1 and win.placement.x == copy_x
    win.history.undo()
    assert win.model_list.count() == 1 and win.plate_row == 0
    win.history.redo()
    assert win.model_list.count() == 2 and win.model_list.currentRow() == 1


def test_fdm_process_checkbox_dropdown_and_spin(win):
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    model(win)
    # Generated process forms bind directly to steps, not the placement.
    editor = next(e for e in win.process_editor.findChildren(ParamEditor) if "layer_height" in e._widgets)
    old = win.pipelines["fdm"].step("fdm_slice").params.get("layer_height", 0.2)
    editor._widgets["layer_height"].setValue(0.31)
    flush(win)
    win.history.undo()
    assert win.pipelines["fdm"].step("fdm_slice").params.get("layer_height", 0.2) == old
    win.history.redo()
    assert win.pipelines["fdm"].step("fdm_slice").params["layer_height"] == 0.31
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    flush(win)
    win.history.undo()
    assert win.model_support.mode == "none"
    win.history.redo()
    assert win.model_support.mode == "blocks"


def test_cam_overrides_lists_and_operation_deletion(win):
    ed = cam(win)
    ed.cutter.doc_override.setChecked(True)
    flush(win)
    ed.cutter.stepdown.setValue(0.37)
    flush(win)
    win.history.undo()
    assert ed.operation().stepdown != 0.37 and not ed.operation().auto_stepdown
    win.history.undo()
    assert ed.operation().auto_stepdown
    win.history.redo()
    win.history.redo()
    assert ed.operation().stepdown == 0.37
    ed.delete()
    flush(win)
    assert ed.operation() is None
    win.history.undo()
    assert ed.operation().stepdown == 0.37
    win.history.redo()
    assert len(ed.setup.groups[0].operations) == 0


@pytest.mark.parametrize("kind,default", [("pocket", "wall_parallel"), ("contour", "wall_parallel")])
def test_cutting_strategy_changes_undo_redo_across_rebuilt_forms(win, kind, default):
    ed = cam(win)
    if kind != "pocket":
        ed.kind.setCurrentIndex(ed.kind.findData(kind))
        ed.add_operation()
        flush(win)
    assert ed.strategy.currentData() == default
    ed.strategy.setCurrentIndex(ed.strategy.findData("raster_y"))
    flush(win)
    win.history.undo()
    assert ed.operation().strategy == default and ed.strategy.currentData() == default
    win.history.redo()
    assert ed.operation().strategy == "raster_y" and ed.strategy.currentData() == "raster_y"


def test_geometry_picks_purpose_clear_and_undo(win):
    from gcodeproducer.core.cam.reference import Reference

    ed = cam(win)
    ref = Reference("face", [0])
    ed.accept_pick({"reference": ref, "z_min": 0.0, "z_max": 0.0})
    flush(win)
    assert len(ed.operation().geometry) == 1
    item = ed.selections.topLevelItem(0)
    item.setCheckState(1, Qt.CheckState.Unchecked)
    flush(win)
    assert ed.operation().height_references
    win.history.undo()
    assert ed.operation().geometry == [ref] and not ed.operation().height_references
    win.history.undo()
    assert not ed.operation().geometry
    win.history.redo()
    assert ed.operation().geometry == [ref]


def test_reference_stock_tab_and_support_restore(win):
    from gcodeproducer.core.cam.reference_shape import ReferenceShape

    ed = cam(win)
    original = ed.setup.stock.to_dict()
    win.stock_editor.fields["width"].setValue(original["width"] + 5)
    flush(win)
    win.history.undo()
    assert ed.setup.stock.to_dict() == original
    shape = ReferenceShape("circle", "center", [100, 100], [105, 100], 0)
    ed.setup.reference_shapes.append(shape)
    win.reference_editor.refresh()
    win.picking._cam_changed()
    flush(win)
    win.history.undo()
    assert not ed.setup.reference_shapes
    win.history.redo()
    assert ed.setup.reference_shapes[0].id == shape.id
    assert win.reference_editor.setup is ed.setup
    assert win.stock_editor.tabs.setup is ed.setup


def test_workflow_switch_and_model_import_are_undoable(win):
    model(win)
    win.sp_z.setValue(4)
    flush(win)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))
    flush(win)
    win.history.undo()
    assert win.workflow == "fdm" and win.placement.z == 4
    win.history.redo()
    assert win.workflow == "cam" and win.placement.z_anchor == "top"
    win.history.undo()
    win.history.undo()
    win.history.undo()
    assert win.mesh is None
    win.history.redo()
    assert win.mesh is not None


def test_modal_settings_history(app):
    from gcodeproducer.gui.dialogs.settings_dialog import SettingsDialog
    from gcodeproducer.core.settings.settings_constants import DEFAULTS

    d = SettingsDialog(copy.deepcopy(DEFAULTS))
    try:
        d.editor._widgets["stock_resolution"].setValue(0.43)
        flush(d)
        d.history.undo()
        assert d.result_values()["stock_resolution"] == DEFAULTS["stock_resolution"]
        d.history.redo()
        assert d.result_values()["stock_resolution"] == 0.43
        key = next(iter(d.message_checks))
        d.message_checks[key].setChecked(False)
        flush(d)
        d.history.undo()
        assert d.message_checks[key].isChecked() and d.result_values()["messages"][key]
    finally:
        d.close()


def test_modal_library_undo_after_profile_switch(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    tool = win.libset["tool"].all()[0]
    d = LibraryDialog(win.libset, win, "tool", tool.id)
    try:
        key = "soft_wood_pocket_axial"
        old = d._current().get(key)
        d.editor_area.widget()._widgets[key].setValue(39)
        flush(d)
        d.lst.setCurrentRow((d.lst.currentRow() + 1) % d.lst.count())
        flush(d)
        d.history.undo()
        assert d._current().id == tool.id and d._current().get(key) == 39
        d.history.undo()
        assert d._current().get(key) == old
        d.history.redo()
        assert d._current().get(key) == 39
    finally:
        d.close()


def test_library_template_and_multiselect_are_undoable(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog
    from PyQt6.QtWidgets import QListWidget

    machine = win.libset.machines.all("fdm")[0]
    d = LibraryDialog(win.libset, win, "machine", machine.id)
    try:
        editor = d.editor_area.widget()
        template = editor._widgets["start_gcode"]
        original = template.text()
        template.edit.setPlainText("G28 ; history test")
        flush(d)  # before the template debounce would fire
        assert d._current().get("start_gcode") == "G28 ; history test"
        d.history.undo()
        assert d.editor_area.widget()._widgets["start_gcode"].text() == original
        d.history.redo()
        assert d._current().get("start_gcode") == "G28 ; history test"
        choices = d.editor_area.widget().findChildren(QListWidget)
        choices = next(c for c in choices if c.count())
        was = choices.item(0).checkState()
        choices.item(0).setCheckState(
            Qt.CheckState.Unchecked if was == Qt.CheckState.Checked else Qt.CheckState.Checked
        )
        flush(d)
        d.history.undo()
        choices = next(c for c in d.editor_area.widget().findChildren(QListWidget) if c.count())
        assert choices.item(0).checkState() == was
    finally:
        d.close()


def test_modal_pipeline_add_remove_undo(win):
    from gcodeproducer.gui.editors.pipeline_dialog import PipelineDialog

    d = PipelineDialog(win.pipelines["fdm"], win)
    try:
        n = len(d.pipeline.steps)
        d._add()
        flush(d)
        assert len(d.pipeline.steps) == n + 1
        d.history.undo()
        assert len(d.pipeline.steps) == n
        d.history.redo()
        assert len(d.pipeline.steps) == n + 1
    finally:
        d.close()


@pytest.mark.parametrize("workflow,expected", [("fdm", -1), ("cam", 1)])
def test_face_place_rotation_anchor_and_undo(win, workflow, expected):
    model(win)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData(workflow))
    win.placement.rx, win.placement.ry, win.placement.rz = 13, 27, 39
    win.placing._sync_placement_controls()
    win.placing._placement_changed()
    flush(win)
    if workflow == "fdm":
        win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
        win.model_viewer.placeBlockClicked.emit(win.placement.x, win.placement.y, 0, False)
        flush(win)
        assert win.blocks
    blocks_before = [b.to_dict() for b in win.blocks]
    before = win.placement.to_dict()
    normal = np.array([0.2, 0.7, 0.4])
    normal /= np.linalg.norm(normal)
    local_normal = win.placement.rotation().T @ normal
    win.placing._on_face_clicked(normal)
    flush(win)
    assert np.allclose(win.placement.rotation() @ local_normal, [0, 0, expected], atol=1e-6)
    lo, hi = win.placed.bounds
    assert (lo[2] if workflow == "fdm" else hi[2]) == pytest.approx(0)
    win.history.undo()
    assert win.placement.to_dict() == before
    assert [b.to_dict() for b in win.blocks] == blocks_before
    win.history.redo()
    assert np.allclose(win.placement.rotation() @ local_normal, [0, 0, expected], atol=1e-6)


def test_shortcuts_override_native_spin_history(win, app):
    model(win)
    win.show()
    win.sp_x.setFocus()
    old = win.sp_x.value()
    win.sp_x.setValue(old + 9)
    flush(win)
    QTest.keyClick(win.sp_x, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert win.placement.x == old
    QTest.keyClick(win.sp_x, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
    assert win.placement.x == old + 9
    assert win.act_place_face.shortcut().toString() == "Ctrl+L"
    win.act_place_face.trigger()
    assert win.b_face.isChecked() and win.model_viewer.place_on_face
    QTest.keyClick(win.model_viewer, Qt.Key.Key_Escape)
    assert not win.b_face.isChecked()


def test_view_controls_panes_camera_and_messages_undo_without_staling(win):
    from gcodeproducer.gui.editors.section import Section

    model(win)
    # A view-only edit must not invalidate already generated output.
    win.program = object()
    win.stale = False
    win.show_material_cb.setChecked(False)
    flush(win)
    win.history.undo()
    assert win.state.show_material and win.show_material_cb.isChecked()
    assert not win.stale
    pane = win.findChildren(Section)[0]
    expanded = pane.is_expanded()
    pane.set_expanded(not expanded)
    flush(win)
    win.history.undo()
    assert pane.is_expanded() == expanded
    assert pane.content.isHidden() != expanded
    old = (win.camera.yaw, win.camera.pitch)
    win.camera.set_view("front")
    flush(win)
    win.history.undo()
    assert (win.camera.yaw, win.camera.pitch) == old
    win.messages.add("warning", "Undo clear test", "Test")
    flush(win)
    win.messages.clear_button.click()
    flush(win)
    assert not win.messages.texts()
    win.history.undo()
    assert win.messages.texts() == ["Undo clear test"]
    assert not win.stale


def test_support_block_add_edit_delete_undo(win):
    model(win)
    win.cb_support.setCurrentIndex(win.cb_support.findData("blocks"))
    flush(win)
    win.model_viewer.placeBlockClicked.emit(win.placement.x, win.placement.y, 0, False)
    flush(win)
    before = win.blocks[0].to_dict()
    win.supports.remove_block()
    flush(win)
    assert not win.blocks
    win.history.undo()
    assert win.blocks[0].to_dict() == before
    win.history.undo()
    assert not win.blocks
    win.history.redo()
    assert win.blocks[0].to_dict() == before


def test_global_profile_and_process_save_undo_restore_owned_files(win):
    from gcodeproducer.core.libraries.library_set import LibrarySet

    machine = win.libset.machines.all("fdm")[0]
    original = machine.to_dict()
    machine.values["bed_x"] = 321
    win.libset.save()
    win._reload_machines(machine.id)
    flush(win)
    win.history.undo()
    assert win.libset.machines.get(machine.id).to_dict() == original
    assert LibrarySet(win.libset.root).load().machines.get(machine.id).to_dict() == original
    win.history.redo()
    assert win.libset.machines.get(machine.id).get("bed_x") == 321
    before = set(win.libset.processes.ids())
    win.presets.process_save_as(name="Undoable process")
    flush(win)
    saved = win.process_id["fdm"]
    assert saved not in before
    win.history.undo()
    assert saved not in win.libset.processes.ids()
    assert not (win.libset.processes.directory / (saved + ".json")).exists()
    win.history.redo()
    assert saved in win.libset.processes.ids()
    assert (win.libset.processes.directory / (saved + ".json")).exists()


def test_undo_cancels_queued_pick_and_persists_restored_cam(win):
    import json

    ed = cam(win)
    old = ed.setup.to_dict()
    ed.cutter.doc_override.setChecked(True)
    flush(win)
    win._cam_pick_task = 123
    old_operation = ed.operation()
    win.history.undo()
    assert win._cam_pick_task is None and ed.operation() is not old_operation
    assert ed.setup.to_dict() == old
    saved = json.loads(win.settings.value(win.plate._model_key("cam", win.model_path)))
    assert saved == old
    # A result for the old request cannot select geometry on the restored operation.
    win.slicing._on_compute_done(123, {"error": "obsolete"})
    assert ed.setup.to_dict() == old


def test_history_is_bounded_and_new_edit_drops_redo(app):
    from PyQt6.QtWidgets import QWidget, QVBoxLayout, QSpinBox
    from gcodeproducer.gui.history.edit_history import EditHistory
    from gcodeproducer.gui.history.history_constants import HISTORY_LIMIT

    root = QWidget()
    spin = QSpinBox()
    spin.setMaximum(1000)
    QVBoxLayout(root).addWidget(spin)
    root.history = EditHistory(root)
    try:
        for value in range(1, HISTORY_LIMIT + 5):
            spin.setValue(value)
            flush(root)
        assert len(root.history.entries) == HISTORY_LIMIT
        root.history.undo()
        assert root.history.redo_action.isEnabled()
        spin.setValue(999)
        flush(root)
        assert not root.history.redo_action.isEnabled()
    finally:
        root.history.dispose()
        root.close()


@pytest.mark.parametrize("workflow", ["fdm", "cam"])
def test_face_click_undo_redo_survives_deferred_ui_updates(win, app, monkeypatch, workflow):
    from PyQt6.QtCore import QPoint, QTimer
    from gcodeproducer.core.runtime.compute import run_placement_face

    # Headless OpenGL failures must not open modal dialogs while pumping events.
    monkeypatch.setattr(win, "notify", lambda *args, **kwargs: True)
    model(win)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData(workflow))
    win.placing.rotate_model("x", 32)
    win.fit_view()
    win.show()
    QTest.qWait(40)
    flush(win)
    before = win.placement.to_dict()

    picks = []

    def submit(kind, payload):
        result = run_placement_face(payload)
        picks.append((kind, result))
        QTimer.singleShot(10, lambda: win.slicing._on_compute_done(789, result))
        return 789

    monkeypatch.setattr(win.compute, "submit", submit)
    win.act_place_face.trigger()
    QTest.qWait(20)
    QTest.mouseClick(
        win.model_viewer,
        Qt.MouseButton.LeftButton,
        pos=QPoint(win.model_viewer.width() // 2, win.model_viewer.height() // 2),
    )
    QTest.qWait(50)
    flush(win)
    after = win.placement.to_dict()
    assert picks and picks[0][0] == "placement_face" and picks[0][1] is not None
    assert after != before
    placed_index = win.history.index
    for _ in range(3):
        QTest.keyClick(win.model_viewer, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        # Qt dock tabs and geometry updates are deferred: immediate assertions
        # missed the phantom transaction that used to discard the redo branch.
        QTest.qWait(50)
        flush(win)
        assert win.placement.to_dict() == before
        assert win.history.index == placed_index - 1
        assert win.history.redo_action.isEnabled()
        QTest.keyClick(win.model_viewer, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(50)
        flush(win)
        assert win.placement.to_dict() == after
        assert win.history.index == placed_index


def test_native_dock_tabs_are_not_editor_state(app):
    from PyQt6.QtWidgets import QMainWindow, QTabBar, QWidget, QVBoxLayout
    from PyQt6.QtCore import QCoreApplication, QEvent
    from gcodeproducer.gui.history.edit_history import EditHistory

    root = QMainWindow()
    body = QWidget()
    root.setCentralWidget(body)
    layout = QVBoxLayout(body)
    # Application-owned tabs remain undoable; only QMainWindow's native dock
    # bars are excluded (Qt may replace those during restoreState).
    tabs = QTabBar()
    tabs.addTab("First")
    tabs.addTab("Second")
    layout.addWidget(tabs)
    root.history = EditHistory(root)
    try:
        transient = QTabBar(root)
        transient.addTab("Dock tab")
        baseline = root.history.snapshot()
        transient.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert root.history.snapshot() == baseline
        tabs.setCurrentIndex(1)
        flush(root)
        root.history.undo()
        assert tabs.currentIndex() == 0
        root.history.redo()
        assert tabs.currentIndex() == 1
    finally:
        root.history.dispose()
        root.close()


def test_compute_face_pick_hits_and_misses():
    from gcodeproducer.core.jobs.session import load_mesh
    from gcodeproducer.core.runtime.compute import run_placement_face

    mesh = load_mesh("examples/cube20.stl")
    assert np.allclose(run_placement_face((mesh, [10, 10, 50], [0, 0, -1])), [0, 0, 1])
    assert run_placement_face((mesh, [100, 100, 50], [0, 0, -1])) is None


def test_every_spin_box_in_the_window_is_a_shared_number_box(win):
    """Limits and the warning state are available everywhere: no plain Qt spin boxes are left."""
    from PyQt6.QtWidgets import QAbstractSpinBox
    from gcodeproducer.gui.controls import IntegerBox, NumberBox

    spins = win.findChildren(QAbstractSpinBox)
    assert len(spins) > 20
    assert [type(s).__name__ for s in spins if not isinstance(s, (NumberBox, IntegerBox))] == []


def test_process_speeds_the_machine_caps_turn_orange(win):
    from gcodeproducer.core.fdm.value_overrides import material_overrides, process_overrides
    from gcodeproducer.gui.controls.controls_constants import WARNING_COLOUR

    machine = win._machine()
    assert machine is not None and win.workflow == "fdm"
    top = float(machine.get("max_print_speed"))
    editor = win.process_editor._seam_editor
    base = editor.values["print_speed"]
    box = editor._widgets["infill_speed_percent"]  # a percentage of the Print speed: what it comes to is capped
    box.setValue(round((top + 50) / base * 100))
    assert WARNING_COLOUR in box.styleSheet() and f"{top:g} mm/s" in box.toolTip()
    assert "% of the Print speed is" in box.toolTip()
    assert editor._widgets["outer_wall_speed_percent"].warning() is None
    box.setValue(100)
    assert box.warning() is None and box.styleSheet() == ""
    # Beside each percentage: what it comes to, following the box and the Print speed.
    assert editor.derived["infill_speed_percent"].text() == f"= {base:.1f} mm/s"
    box.setValue(150)
    assert editor.derived["infill_speed_percent"].text() == f"= {base * 1.5:.1f} mm/s"
    editor._widgets["print_speed"].setValue(80)
    assert editor.derived["infill_speed_percent"].text() == "= 120.0 mm/s"
    assert editor.derived["outer_wall_speed_percent"].text() == "= 48.0 mm/s"
    assert [s.title() for s in editor.sections][:2] == ["Speeds", "Speed by feature (% of Print speed)"]
    editor._widgets["print_speed"].setValue(base)
    values = {"travel_speed": 1e4, "print_speed": 50.0, "infill_speed_percent": 100.0}
    assert set(process_overrides(values, {"max_travel_speed": 300})) == {"travel_speed"}
    assert set(process_overrides({**values, "infill_speed_percent": 500.0}, {"max_print_speed": 200})) == {
        "infill_speed_percent"
    }
    assert set(
        material_overrides(
            {"temp_nozzle": 300, "temp_bed": 50, "temp_chamber": 40}, {"max_nozzle_temp": 280, "max_bed_temp": 110}
        )
    ) == {"temp_nozzle", "temp_chamber"}


def test_library_material_temperatures_above_the_machine_limit_turn_orange(win):
    from gcodeproducer.gui.dialogs.library_dialog import LibraryDialog

    machine = win._machine()
    limit = float(machine.get("max_nozzle_temp"))
    material = win.libset["material"].all()[0]
    d = LibraryDialog(win.libset, win, "material", material.id)
    editor = d.editor_area.widget()
    box = editor._widgets["temp_nozzle"]
    box.setValue(limit + 20)
    box.editingFinished.emit()
    assert box.warning() and f"{limit:g} °C" in box.toolTip()
    box.setValue(limit - 20)
    box.editingFinished.emit()
    assert box.warning() is None
    d.reject()


def test_drawing_reference_geometry_shows_the_outline_and_size_in_the_view(win):
    import numpy as np

    cam(win)
    refs, view = win.reference_editor, win.model_viewer
    refs.start()
    assert view.cam_pick_mode.startswith("sketch_draw_")
    down = np.array([0.0, 0.0, -1.0])
    view.camHovered.emit((view.cam_pick_mode, np.array([100.0, 100.0, 50.0]), down))
    assert len(view.reference_preview) == 0 and "X100.000 Y100.000" in view.info.text()
    refs.accept_ray([100.0, 100.0, 50.0], down)
    view.camHovered.emit((view.cam_pick_mode, np.array([104.0, 103.0, 50.0]), down))
    assert len(view.reference_preview) >= 8  # the circle the next click would make
    assert "Diameter 10.000 mm" in view.info.text() and "Center X100.000 Y100.000" in view.info.text()
    refs.accept_ray([104.0, 103.0, 50.0], down)
    assert len(view.reference_preview) == 0 and len(refs.setup.reference_shapes) == 1
    refs.cancel()
    assert "Diameter" not in view.info.text()


def test_two_sided_workflow_shows_each_sides_operations_on_the_model_as_it_lies(win):
    import numpy as np

    names = [win.cb_workflow.itemText(i) for i in range(win.cb_workflow.count())]
    assert names == ["FDM", "CAM 3D", "CAM 3D 2Sided", "CAM 4D", "Laser 3D", "Laser 4D"]
    ed = cam(win)  # CAM 3D with one operation
    form = win.setup_form
    assert not form.isRowVisible(win.cb_side) and not form.isRowVisible(win.cb_flip)
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam2"))
    flush(win)
    setup = ed.setup
    assert win.workflow == "cam" and setup.two_sided and setup.side == "a"
    assert form.isRowVisible(win.cb_side) and form.isRowVisible(win.cb_flip)
    assert len(setup.groups) == 1 and len(setup.groups[0].operations) == 1
    win.picking._auto_stock()
    lo, hi = setup.stock.bounds
    upright = np.asarray(win.placed.vertices, float).copy()
    win.cb_side.setCurrentIndex(win.cb_side.findData("b"))
    flush(win)
    assert setup.side == "b" and setup.groups == [] and ed.tree.topLevelItemCount() == 0  # Side B starts empty
    turned = np.asarray(win.placed.vertices, float)
    assert np.allclose(turned[:, 0], upright[:, 0])  # about X: X kept
    assert np.allclose(turned[:, 2], lo[2] + hi[2] - upright[:, 2])  # upside down in the same stock
    assert np.allclose(np.asarray(win.model_viewer.vertices, float), turned)  # and shown that way
    ed.add_tool()
    ed.add_operation()
    flush(win)
    ed.operation().name = "underside"
    win.picking._auto_stock()  # fitted to Side A's model: unchanged
    assert np.allclose(setup.stock.bounds[0], lo) and np.allclose(setup.stock.bounds[1], hi)
    win.cb_flip.setCurrentIndex(win.cb_flip.findData("y"))
    flush(win)
    assert np.allclose(np.asarray(win.placed.vertices)[:, 1], upright[:, 1])  # about Y now
    win.cb_side.setCurrentIndex(win.cb_side.findData("a"))
    flush(win)
    assert np.allclose(win.placed.vertices, upright) and len(setup.groups[0].operations) == 1
    assert setup.other_groups[0].operations[0].name == "underside"
    win.history.undo()  # back on Side B
    assert win.cam_editor.setup.side == "b" and win.cb_side.currentData() == "b"
    win.history.redo()
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam"))  # one-sided again: Side A, B kept
    flush(win)
    setup = win.cam_editor.setup
    assert not setup.two_sided and setup.side == "a" and not form.isRowVisible(win.cb_side)
    assert setup.other_groups[0].operations[0].name == "underside"


def test_four_axis_workflow_chooses_the_turning_axis_and_shows_it_on_the_stock(win):
    """CAM 4 Axis: the setup's stock turns about X (A) or Y (B) through its middle, a round bar has one
    Diameter, and both views are given the axis to mark on the stock's ends."""
    import numpy as np

    ed = cam(win)
    form, stock_form = win.setup_form, win.stock_editor.form
    assert not form.isRowVisible(win.cb_rotary) and not stock_form.isRowVisible(win.stock_editor.shape)
    assert win.model_viewer.stock_axis is None
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam4"))
    flush(win)
    setup = ed.setup
    assert win.workflow == "cam" and setup.rotary == "a" and not setup.two_sided
    assert form.isRowVisible(win.cb_rotary) and not form.isRowVisible(win.cb_side)
    assert stock_form.isRowVisible(win.stock_editor.shape) and "turns about the middle" in win.stock_editor.info.text()
    ed.add_operation()  # 4-axis Contour: raster round the axis or along it, named after the axis
    flush(win)
    assert ed.operation().kind == "contour" and ed.operation().strategy == "around"
    texts = [ed.strategy.itemText(i) for i in range(ed.strategy.count())]
    assert texts == ["Raster around A", "Raster along X"]
    assert form_visible(ed, ed.work.rotary_row) and ed.work.rotary_row.reach.text() == "Reach into crevices with Y"
    arc_in, arc_out = ed.cutter.lead_arcs.boxes  # an Arc box beside Lead-in (off) and Lead-out (on)
    assert not arc_in.isChecked() and arc_out.isChecked() and arc_in.parentWidget() is ed.cutter.lead_in.parentWidget()
    arc_in.setChecked(True)
    arc_out.setChecked(False)
    assert ed.operation().lead_in_arc and not ed.operation().lead_out_arc
    assert ed.work.rotary_row.edges.isChecked() and ed.operation().four_axis.edges_first  # on by default
    ed.work.rotary_row.edges.setChecked(False)
    assert not ed.operation().four_axis.edges_first
    ed.work.rotary_row.reach.setChecked(True)
    ed.work.rotary_row.most.setValue(6)
    assert ed.operation().four_axis.reach_sides and ed.operation().four_axis.reach_max == 6
    ed.strategy.setCurrentIndex(1)
    assert ed.operation().strategy == "along"
    # A Pocket holds the stock at one angle: the picked face's, or one entered.
    ed.kind.setCurrentIndex(ed.kind.findData("pocket"))
    ed.add_operation()
    flush(win)
    row = ed.work.rotary_row
    assert ed.operation().kind == "pocket" and form_visible(ed, row)
    assert row.index_row.isVisibleTo(row) and not row.edges.isVisibleTo(row)
    assert row.to_face.isChecked() and not row.angle.isEnabled() and row.angle.label.text() == "Hold A at"
    row.to_face.setChecked(False)
    row.angle.setValue(90)
    assert (
        not ed.operation().four_axis.index_to_face
        and ed.operation().four_axis.index_angle == 90
        and row.angle.isEnabled()
    )
    ed.rebuild(next((0, k) for k, op in enumerate(ed.setup.groups[0].operations) if op.kind == "contour"))
    flush(win)
    assert ed.operation().kind == "contour" and row.edges.isVisibleTo(row) and not row.index_row.isVisibleTo(row)
    tabs = win.stock_editor.tabs  # a tab is a rod on the turning axis: a diameter, no height
    assert not tabs.form.isRowVisible(tabs.height) and tabs.form.labelForField(tabs.width).text() == "Diameter"
    assert tabs.direction.itemText(0) == "Towards the nearer end" and "rod on the turning axis" in tabs.status.text()
    win.picking._auto_stock()
    lo, hi = setup.stock.bounds
    model_lo, model_hi = np.asarray(win.placed.vertices).min(axis=0), np.asarray(win.placed.vertices).max(axis=0)
    assert np.allclose((lo + hi) / 2, (model_lo + model_hi) / 2)  # centred on the model
    axis = win.model_viewer.stock_axis
    assert axis.letter == "A" and axis.centre == pytest.approx(((lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2))
    assert win.viewer.stock_axis == axis and len(axis.mark()) > 100
    # A round bar: one Diameter, the thickness follows it, the middle stays put.
    editor = win.stock_editor
    editor.shape.setCurrentIndex(editor.shape.findData("cylinder"))
    assert setup.stock.shape == "cylinder" and not stock_form.isRowVisible(editor.fields["height"])
    assert stock_form.labelForField(editor.fields["depth"]).text() == "Diameter"
    middle = setup.stock.top - setup.stock.height / 2
    editor.fields["depth"].setValue(40)
    assert setup.stock.height == 40 and setup.stock.top - 20 == pytest.approx(middle)
    assert win.model_viewer.stock_axis.round and win.model_viewer.stock_axis.swing == pytest.approx(20)
    # About Y instead: B, and the bar's diameter is its width.
    win.cb_rotary.setCurrentIndex(win.cb_rotary.findData("b"))
    flush(win)
    assert setup.rotary == "b" and win.model_viewer.stock_axis.letter == "B"
    assert ed.strategy.itemText(1) == "Raster along Y" and ed.strategy.currentData() == "along"
    assert ed.work.rotary_row.reach.text() == "Reach into crevices with X"
    assert stock_form.labelForField(editor.fields["width"]).text() == "Diameter"
    assert stock_form.labelForField(editor.fields["depth"]).text() == "Depth Y"
    win.history.undo()
    assert win.cam_editor.setup.rotary == "a" and win.cb_rotary.currentData() == "a"
    win.history.redo()
    win.cb_workflow.setCurrentIndex(win.cb_workflow.findData("cam2"))  # two-sided is not 4-axis
    flush(win)
    setup = win.cam_editor.setup
    assert setup.two_sided and setup.rotary == "" and not form.isRowVisible(win.cb_rotary)
    assert win.model_viewer.stock_axis is None and not stock_form.isRowVisible(editor.shape)
    assert tabs.form.isRowVisible(tabs.height) and tabs.direction.itemText(0) == "Outward from side wall"
    assert stock_form.isRowVisible(editor.fields["height"])


def test_registration_pins_follow_the_stock_and_show_in_the_view(win):
    import numpy as np
    from gcodeproducer.gui.editors.editors_constants import REFERENCE_DRAW_MODES

    cam(win)
    win.picking._auto_stock()
    refs, view, setup = win.reference_editor, win.model_viewer, win.cam_editor.setup
    lo, hi = setup.stock.bounds
    centre = (lo[:2] + hi[:2]) / 2
    refs.method.setCurrentIndex(next(i for i, m in enumerate(REFERENCE_DRAW_MODES) if m[1] == "pins"))
    refs.start()
    assert "registration pins" in view.info.text()
    down = np.array([0.0, 0.0, -1.0])
    corner = np.r_[centre + (8.0, 6.0), 50.0]
    view.camHovered.emit((view.cam_pick_mode, corner, down))
    assert len(view.reference_preview) == 8 and "Width 16.000" in view.info.text()  # the box
    refs.accept_ray(corner, down)
    view.camHovered.emit((view.cam_pick_mode, corner + (1.5, 0.0, 0.0), down))
    assert "Diameter 3.000 mm" in view.info.text() and len(view.reference_preview) > 32
    refs.accept_ray(corner + (1.5, 0.0, 0.0), down)
    flush(win)
    assert len(setup.reference_shapes) == 4
    setup.stock.x += 5  # the stock is moved
    win.picking._stock_changed()
    assert np.allclose(np.mean([s.dimensions()[0] for s in setup.reference_shapes], axis=0), centre + (5.0, 0.0))
    assert refs.items.count() == 1 and refs.items.item(0).text() == "Pins"
