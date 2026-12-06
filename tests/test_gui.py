"""Headless GUI tests of the window in general: sessions, settings, messages, libraries (offscreen Qt)."""

import json
import os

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
    monkeypatch.setattr("gcodeproducer.gui.application.main_window.show_message", lambda *a, **k: False)  # no save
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
    # A question with Cancel, where No goes on (save first?): its No is remembered and answers from then on.
    assert win.notify("session_save_first", "info", "Open", "save first?", question=True, cancel=True) is False
    assert win.preferences["messages"]["session_save_first"] is False
    assert win.notify("session_save_first", "info", "Open", "save first?", question=True, cancel=True) is False
    monkeypatch.setattr(QMessageBox, "exec", lambda box: QMessageBox.StandardButton.Cancel)
    win.preferences["messages"]["session_save_first"] = True
    assert win.notify("session_save_first", "info", "Open", "save first?", question=True, cancel=True) is None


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


def test_dropping_a_work_session_offers_to_save_the_current_one_first(win, cube_stl, tmp_path, monkeypatch):
    """A .gcpsession dropped on the window opens as a session (not a model), after asking whether to save the
    current one: Cancel keeps it, Yes saves it first (and a save cancelled cancels the opening), No opens it; the
    question is a message of Settings > Messages like the others."""
    from types import SimpleNamespace
    from PyQt6.QtCore import QUrl

    import gcodeproducer.core.settings.settings_constants as constants

    assert "session_save_first" in constants.MESSAGES
    win.plate.open_model(cube_stl)
    dropped = tmp_path / "other.gcpsession"
    win.export_work_session = lambda: False  # (replaced below where a save is wanted)
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", lambda *a: (str(dropped), ""))
    type(win).export_work_session(win)  # a session of one model to drop
    win.plate.copy_plate_model()
    asked = []

    def answer(value):
        def ask(*args, **kwargs):
            asked.append(kwargs.get("cancel"))
            return value

        return ask

    def drop():
        win.dropEvent(
            SimpleNamespace(mimeData=lambda: SimpleNamespace(urls=lambda: [QUrl.fromLocalFile(str(dropped))]))
        )

    monkeypatch.setattr("gcodeproducer.gui.application.main_window.show_message", answer(None))
    drop()  # Cancel: nothing changes
    assert asked == [True] and len(win.plate_models) == 2
    monkeypatch.setattr("gcodeproducer.gui.application.main_window.show_message", answer(True))
    drop()  # Yes, but the save is cancelled: nothing changes
    assert len(win.plate_models) == 2
    saved = []
    win.export_work_session = lambda: saved.append(True) or True
    drop()  # Yes: saved, then opened
    assert saved == [True] and len(win.plate_models) == 1
    win.plate.copy_plate_model()
    monkeypatch.setattr("gcodeproducer.gui.application.main_window.show_message", answer(False))
    drop()  # No: opened without saving
    assert saved == [True] and len(win.plate_models) == 1
