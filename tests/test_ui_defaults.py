"""Generated forms and hand-built CAM controls share backend defaults."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_form_none_values_use_declared_defaults(app):
    from gcodeproducer.core.parameters.param import Param
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    params = [
        Param("amount", "float", 0.5),
        Param("enabled", "bool", True),
        Param("side", "choice", "outside", choices=["inside", "outside"]),
    ]
    editor = ParamEditor(params, {p.name: None for p in params})
    assert editor.values == {p.name: p.default for p in params}
    assert editor._widgets["amount"].value() == 0.5
    assert editor._widgets["enabled"].isChecked()
    assert editor.findChild(QtWidgets.QComboBox).currentData() == "outside"
    editor.close()


def test_form_saved_strings_use_same_coercion_as_backend(app):
    from gcodeproducer.core.parameters.param import Param
    from gcodeproducer.core.parameters.resolution import resolve_params
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    params = [
        Param("amount", "float", 0.5),
        Param("enabled", "bool", True),
        Param("side", "choice", "outside", choices=["inside", "outside"]),
    ]
    values = {"amount": "0.75", "enabled": "false", "side": "INSIDE"}
    editor = ParamEditor(params, values)
    assert editor.values == resolve_params(params, values)
    assert editor._widgets["amount"].value() == 0.75
    assert not editor._widgets["enabled"].isChecked()
    assert editor.findChild(QtWidgets.QComboBox).currentData() == "inside"
    editor.close()


def test_form_does_not_display_first_choice_for_invalid_stored_value(app):
    from gcodeproducer.core.parameters.param import Param
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    with pytest.raises(ValueError, match="not in"):
        ParamEditor([Param("side", "choice", "outside", choices=["inside", "outside"])], {"side": "unknown"})


def test_new_cam_operation_uses_shared_preference_and_rate_defaults(app, monkeypatch):
    from gcodeproducer.core.cam.operation import Operation
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.core.settings.settings_constants import DEFAULTS
    from gcodeproducer.gui.editors.cam_editor import CAMEditor

    editor = CAMEditor()
    for key, (_unlock, value) in editor.cutter.rate_controls.items():
        assert value.value() == getattr(Operation(), key)
    monkeypatch.setitem(DEFAULTS, "default_area_order", "depth")
    monkeypatch.setitem(DEFAULTS, "default_material_limit", -0.5)
    monkeypatch.setitem(DEFAULTS, "default_overcut", 1.5)
    editor.set_tools([Profile("tool", "Illustrative cutter")])
    editor.add_tool()
    editor.add_operation()
    operation = editor.operation()
    assert operation.area_order == "depth"
    assert operation.material_limit == -0.5
    assert operation.overcut == 1.5
    assert operation.auto_stepdown
    editor.close()


@pytest.mark.parametrize("arguments, expected", [([], None), (["example.stl"], "example.stl")])
def test_legacy_gui_module_entry_point_is_preserved(monkeypatch, arguments, expected):
    import runpy
    import sys
    from gcodeproducer.gui.application import app as implementation

    calls = []
    monkeypatch.setattr(implementation, "run_gui", lambda path=None: calls.append(path) or 7)
    monkeypatch.setattr(sys, "argv", ["gcodeproducer.gui.app", *arguments])
    monkeypatch.delitem(sys.modules, "gcodeproducer.gui.app", raising=False)
    with pytest.raises(SystemExit) as result:
        runpy.run_module("gcodeproducer.gui.app", run_name="__main__")
    assert result.value.code == 7
    assert calls == [expected]


def test_pick_purpose_is_per_reference_and_survives_save(app):
    from PyQt6.QtCore import Qt
    from gcodeproducer.core.cam import CAMSetup, Reference
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.editors.cam_editor import CAMEditor

    editor = CAMEditor()
    editor.set_tools([Profile("tool", "Test cutter")])
    editor.add_tool()
    editor.add_operation()
    first, second = Reference("edge", [0, 1]), Reference("stock_edge", [2])
    for ref in (first, second):
        editor.accept_pick({"reference": ref, "z_min": -5, "z_max": 0})
    editor.selections.currentItem().setCheckState(1, Qt.CheckState.Unchecked)
    editor.use_depth("end")
    op = editor.operation()
    assert op.geometry == [first] and op.height_references == [second]
    assert op.end.reference == second
    restored = CAMSetup.from_dict(editor.setup.to_dict()).groups[0].operations[0]
    assert restored.geometry == [first] and restored.height_references == [second]
    assert restored.end.reference == second
    editor.selections.currentItem().setCheckState(1, Qt.CheckState.Checked)
    assert op.geometry == [first, second] and not op.height_references
    assert op.end.reference == second
    editor.close()


def test_legacy_height_reference_appears_as_unchecked_selection(app):
    from PyQt6.QtCore import Qt
    from gcodeproducer.core.cam import CAMSetup, Depth, Reference
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.editors.cam_editor import CAMEditor

    editor = CAMEditor()
    editor.set_tools([Profile("tool", "Test cutter")])
    editor.add_tool()
    editor.add_operation()
    reference = Reference("edge", [2, 3])
    editor.operation().end = Depth("geometry", reference=reference)
    data = editor.setup.to_dict()
    del data["groups"][0]["operations"][0]["height_references"]
    editor.setup = CAMSetup.from_dict(data)
    editor.rebuild((0, 0))
    item = editor.selections.topLevelItem(0)
    assert item.data(0, Qt.ItemDataRole.UserRole) == reference
    assert item.checkState(1) == Qt.CheckState.Unchecked
    editor.close()


def test_direction_unlock_is_below_the_feeds_and_preserves_legacy_override(app):
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.editors.cam_editor import CAMEditor

    editor = CAMEditor()
    editor.set_tools([Profile("tool", "Test cutter")])
    editor.add_tool()
    editor.add_operation()
    form = editor.cutter.direction.parentWidget().layout()
    assert (
        form.getWidgetPosition(editor.cutter.direction)[0]
        == form.getWidgetPosition(editor.cutter.rate_controls["plunge_feed"][1])[0] + 1
    )
    assert not editor.cutter.direction_override.isChecked() and not editor.cutter.direction.isEnabled()
    editor.cutter.set_calculated({"cut_direction": "meander"})
    assert editor.cutter.direction.currentData() == "meander" and editor.operation().cut_direction == "machine"
    editor.cutter.direction_override.setChecked(True)
    assert editor.operation().cut_direction == "meander"
    editor.cutter.direction.setCurrentIndex(editor.cutter.direction.findData("conventional"))
    assert editor.operation().cut_direction == "conventional"
    editor._selected()
    assert editor.cutter.direction_override.isChecked() and editor.cutter.direction.currentData() == "conventional"
    editor.cutter.direction_override.setChecked(False)
    assert editor.operation().cut_direction == "machine" and not editor.cutter.direction.isEnabled()
    editor.close()


@pytest.mark.parametrize("method", range(5))
def test_reference_drawing_two_clicks_are_saved_not_machining_picks(app, method):
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor

    setup = CAMSetup()
    editor = ReferenceGeometryEditor(setup)
    modes = []
    editor.modeRequested.connect(modes.append)
    editor.method.setCurrentIndex(method)
    editor.z.setValue(-3)
    editor.start()
    editor.accept_ray([2, 3, 10], [0, 0, -1])
    assert not setup.reference_shapes and editor.first == (2.0, 3.0)
    editor.accept_ray([6, 8, 10], [0, 0, -1])
    assert len(setup.reference_shapes) == 1 and not setup.groups
    assert setup.reference_shapes[0].z == -3 and editor.first is None
    assert editor.drawing and modes[-1].startswith("sketch_draw_") and editor.draw.isChecked()
    assert editor.current() is setup.reference_shapes[0]  # the new shape is selected
    editor.draw.click()  # the highlighted button toggles off
    assert modes[-1] == "" and not editor.drawing and not editor.draw.isChecked()
    editor.close()


@pytest.mark.parametrize(
    "kind,construction", [("circle", "center"), ("circle", "edge"), ("rectangle", "center"), ("rectangle", "edge")]
)
def test_reference_set_geometry_keeps_identity_and_construction(kind, construction):
    import numpy as np
    from gcodeproducer.core.cam.reference_shape import ReferenceShape

    shape = ReferenceShape(kind, construction, (1, 2), (-3, 6), z=-1, name="A")
    ident = shape.id
    size = 2.5 if kind == "circle" else (2.5, 1.5)
    shape.set_geometry((10, 20), size, -4)
    center, got = shape.dimensions()
    assert np.allclose(center, (10, 20)) and np.allclose(got, size) and shape.z == -4
    assert (shape.id, shape.kind, shape.construction, shape.name) == (ident, kind, construction, "A")
    shape.set_geometry(center=(0, 0))
    assert np.allclose(shape.dimensions()[0], (0, 0)) and np.allclose(shape.dimensions()[1], size)
    before = (shape.first, shape.second, shape.z)
    for bad in (0 if kind == "circle" else (0, 1), float("nan") if kind == "circle" else (1, float("inf"))):
        with pytest.raises(ValueError):
            shape.set_geometry(size=bad)
        assert (shape.first, shape.second, shape.z) == before
    with pytest.raises(ValueError):
        shape.set_geometry(z=float("nan"))
    assert (shape.first, shape.second, shape.z) == before


def test_reference_tools_are_exclusive_and_need_a_selection(app):
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.core.cam.reference_shape import ReferenceShape
    from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor
    from gcodeproducer.gui.editors.section import Section

    setup = CAMSetup()
    editor = ReferenceGeometryEditor(setup)
    assert isinstance(editor, Section) and editor.title() == "Reference geometry"
    assert not editor.buttons["move"].isEnabled() and not editor.editor.isEnabled() and not editor.delete.isEnabled()
    setup.reference_shapes.append(ReferenceShape("circle", "center", (0, 0), (2, 0)))
    editor.refresh(setup.reference_shapes[0].id)
    assert editor.buttons["move"].isEnabled() and editor.size_label.text() == "Diameter"
    assert editor.fields["a"].value() == 4 and editor.fields["b"].cell.isHidden()
    assert editor.fields["a"].label.text() == "D" and editor.fields["a"].text() == "4.000 mm"
    assert [editor.fields[k].label.text() for k in "xyz"] == ["X", "Y", "Z"] and editor.fields["x"].unit() == "mm"
    modes = []
    editor.modeRequested.connect(modes.append)
    editor.buttons["move"].click()
    editor.draw.click()
    assert editor.mode == "draw" and modes[-1].startswith("sketch_draw")
    assert [k for k, b in editor.buttons.items() if b.isChecked()] == ["draw"]
    editor.buttons["resize"].click()
    assert editor.mode == "resize" and modes[-1] == "sketch_resize"
    editor.accept_ray([0, 5, 10], [0, 0, -1])
    assert setup.reference_shapes[0].dimensions()[1] == pytest.approx(5)
    editor.end_mode()  # Esc path: no signal, buttons released
    assert editor.mode == "" and not any(b.isChecked() for b in editor.buttons.values())
    editor.items.setCurrentRow(-1)
    assert not editor.buttons["resize"].isEnabled()
    editor.close()


def test_reference_drawing_invalid_click_and_cancel_do_not_save_partial_shape(app):
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor

    setup = CAMSetup()
    editor = ReferenceGeometryEditor(setup)
    editor.start()
    editor.accept_ray([0, 0, 10], [1, 0, 0])
    assert editor.first is None and "edge-on" in editor.status.text()
    editor.accept_ray([0, 0, 10], [0, 0, -1])
    editor.accept_ray([0, 0, 10], [0, 0, -1])
    assert not setup.reference_shapes and editor.first is not None
    editor.z.setValue(-2)
    assert editor.first is None and not editor.drawing and not setup.reference_shapes
    assert not editor.draw.isChecked()
    editor.close()


def test_reference_used_in_operations_cannot_be_deleted(app, monkeypatch):
    from gcodeproducer.core.cam import CAMSetup, Operation, Reference, ToolGroup, Depth
    from gcodeproducer.core.cam.reference_shape import ReferenceShape
    from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor

    shape = ReferenceShape()
    ref = Reference("drawing", [shape.id])
    operation = Operation(end=Depth("geometry", reference=ref))
    setup = CAMSetup(groups=[ToolGroup("tool", [operation])], reference_shapes=[shape])
    editor = ReferenceGeometryEditor(setup)
    editor.items.setCurrentRow(0)
    editor.remove()
    assert setup.reference_shapes == [shape] and "used" in editor.status.text()
    operation.end = Depth("bottom")
    editor.confirm = lambda *args: False
    editor.remove()
    assert setup.reference_shapes == [shape]

    def picked_during_confirmation(*args):
        operation.geometry.append(ref)
        return True

    editor.confirm = picked_during_confirmation
    editor.remove()
    assert setup.reference_shapes == [shape] and "now used" in editor.status.text()
    operation.geometry.clear()
    # The stand-alone default asks with No as the default answer.
    from gcodeproducer.gui.editors.reference_geometry_editor import default_confirm

    editor.confirm = default_confirm
    asked = []
    monkeypatch.setattr(
        QtWidgets.QMessageBox,
        "question",
        lambda *args: asked.append(args[-1]) or QtWidgets.QMessageBox.StandardButton.Yes,
    )
    editor.remove()
    assert asked == [QtWidgets.QMessageBox.StandardButton.No]
    assert not setup.reference_shapes
    editor.close()


def test_3d_operation_kinds_labels_defaults_and_model_surface_option(app):
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.core.cam.cam_constants import KINDS, KIND_LABELS
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.editors.cam_editor import CAMEditor

    editor = CAMEditor()
    assert [editor.kind.itemText(i) for i in range(editor.kind.count())] == [KIND_LABELS[k] for k in KINDS]
    editor.set_tools([Profile("tool", "Test cutter")])
    editor.add_tool()
    for kind in ("contour", "pocket"):
        editor.kind.setCurrentIndex(editor.kind.findData(kind))
        editor.add_operation()
        op = editor.operation()
        assert op.kind == kind and op.name == KIND_LABELS[kind]
        assert (op.start.source, op.start.extreme, op.end.source, op.end.extreme) == (
            "selection",
            "max",
            "selection",
            "min",
        )
        assert KIND_LABELS[kind] in editor.tree.currentItem().text(0)
        assert not editor.cutter.b_selection_depths.isHidden()
        assert editor.cutter.stepover.isEnabled()
        assert editor.cutter.direction_override.isEnabled()  # Contour too: Meander is a direction
        assert editor.area_order.isHidden()
        assert editor.stay_down.isEnabled() and editor.stay_down.isChecked() == (kind != "contour")
        if kind == "contour":  # its own flag: off by default, set by the same checkbox
            editor.stay_down.setChecked(True)
            assert op.stay_down_lines and op.stay_down
            editor.stay_down.setChecked(False)
            assert not op.stay_down_lines and op.stay_down
        assert editor.strategy.isEnabled()
        form = editor.operation_form
        assert form.isRowVisible(editor.limit_by_model) == (kind == "pocket")
        if kind == "pocket":
            # A new Pocket stops at the model; Follow the surface belongs to that and shows only with it.
            assert editor.limit_by_model.text() == "Limit by the model surface"
            assert op.limit_by_model and editor.limit_by_model.isChecked() and form.isRowVisible(editor.follow_surface)
            editor.follow_surface.setChecked(True)
            editor.limit_by_model.setChecked(False)
            assert not op.limit_by_model and not form.isRowVisible(editor.follow_surface)
            editor.limit_by_model.setChecked(True)
            assert op.limit_by_model and form.isRowVisible(editor.follow_surface) and op.follow_surface
        else:
            assert not form.isRowVisible(editor.follow_surface) and not op.limit_by_model
    restored = CAMSetup.from_dict(editor.setup.to_dict())
    assert [(o.kind, o.limit_by_model) for o in restored.groups[0].operations] == [("contour", False), ("pocket", True)]
    editor.close()


def test_section_is_the_shared_collapsible_pane_and_remembers_state(app, monkeypatch):
    from PyQt6.QtCore import QSettings
    from gcodeproducer.gui.editors.section import Section

    monkeypatch.setenv("GCODEPRODUCER_SETTINGS", "pytest_sections")
    QSettings("GCodeProducer", "pytest_sections").clear()
    pane = Section("Feeds & speeds", key="test.pane")
    assert pane.header.objectName() == "sectionHeader" and pane.content.objectName() == "sectionBody"
    assert pane.title() == "Feeds & speeds" and pane.header.text() == "Feeds && speeds"
    assert pane.is_expanded() and pane.body is pane.content.layout()
    pane.set_title("Walls", "2 loops")
    assert pane.header.text() == "Walls   — 2 loops"
    seen = []
    pane.toggled.connect(seen.append)
    pane.header.click()
    assert seen == [False] and not pane.is_expanded() and pane.content.isHidden()
    again = Section("Feeds & speeds", key="test.pane")  # reopened: stays collapsed
    assert not again.is_expanded()
    assert Section("Unkeyed", expanded=False).is_expanded() is False
    assert Section("Unkeyed").is_expanded()
    QSettings("GCodeProducer", "pytest_sections").clear()


def test_every_pane_in_the_window_uses_the_shared_section(app, tmp_path, monkeypatch):
    monkeypatch.setenv("GCODEPRODUCER_LIBRARY", str(tmp_path / "lib"))
    monkeypatch.setenv("GCODEPRODUCER_SETTINGS", f"pytest_{tmp_path.name}")
    from gcodeproducer.gui.application.main_window import MainWindow
    from gcodeproducer.gui.editors.section import Section

    win = MainWindow()
    try:
        assert not win.findChildren(QtWidgets.QGroupBox)
        titles = {s.title() for s in win.findChildren(Section)}
        for title in (
            "Setup",
            "Model",
            "Support",
            "Material / stock",
            "Holding tabs",
            "Reference geometry",
            "Process",
            "Show",
            "Features (click to toggle)",
            "Camera",
            "Tool changes & operations",
            "Operation",
            "Engagement feeds (% of tool feed)",
            "Layers",
            "Walls",
        ):
            assert title in titles, title
        # Support block list actions sit directly under the list, as in the other panes.
        layout = win.blocks_box.layout()
        assert layout.itemAt(0).widget() is win.lst_blocks
        actions = layout.itemAt(1).layout()
        assert isinstance(actions, QtWidgets.QGridLayout)
        assert actions.count() == 6
        assert [[actions.itemAtPosition(row, col).widget().text() for col in range(2)] for row in range(3)] == [
            ["Delete selected", "Clear"],
            ["Place blocks", "Remove blocks"],
            ["Auto-generate", "Allow on model"],
        ]
    finally:
        win.dirty = {k: False for k in win.dirty}
        win.close()


def test_values_not_used_as_entered_turn_orange_and_say_why(app):
    """Depth of cut capped by the tool, spindle speed and feeds capped by the machine, a lead-in
    percentage that an unlocked lead-in feed makes unused, and a contour stepover over 50 %."""
    from gcodeproducer.core.cam.value_overrides import operation_overrides
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.editors.cam_editor import CAMEditor
    from gcodeproducer.gui.controls.controls_constants import WARNING_COLOUR

    machine = {"spindle_max": 12000, "max_feed": 1500}  # a CAM machine (any mapping)
    tool = Profile(
        "tool",
        "Test cutter",
        values={"diameter": 4.0, "max_doc": 2.0, "spindle_rpm": 18000, "feed": 1000, "high_engagement_feed": 200},
    )
    editor = CAMEditor()
    editor.set_tools([tool])
    editor.add_tool()
    editor.add_operation()
    op = editor.operation()
    fields = editor.cutter.override_fields()
    plain = {key: box.toolTip() for key, box in fields.items()}

    def show():
        editor.cutter.show_overrides(operation_overrides(machine, tool, None, op))
        return {key for key, box in fields.items() if box.warning()}

    assert show() == {"rpm"}  # 18000 asked, the machine stops at 12000
    assert "12000 rpm (machine Spindle max)" in fields["rpm"].toolTip()
    editor.cutter.doc_override.setChecked(True)
    editor.cutter.stepdown.setValue(2.5)
    # The fixed 1000 mm/min goes with 18000 rpm: at 12000 rpm it is 667 mm/min. 300 % of that is 2000.
    editor.cutter.feed_controls["high_engagement_feed"].setValue(300)
    editor.cutter.stepover.setValue(60)
    unlock, lead = editor.cutter.rate_controls["lead_feed"]
    unlock.setChecked(True)
    lead.setValue(2000)
    editor.cutter.feed_controls["lead_in_feed_modifier"].setValue(40)
    assert show() == {"rpm", "stepdown", "high_engagement_feed", "stepover", "lead_feed", "lead_in_feed_modifier"}
    assert WARNING_COLOUR in fields["stepdown"].styleSheet()
    tip = fields["stepdown"].toolTip()
    assert "2.5 mm" in tip and "Max depth/pass is 2 mm" in tip and tip.endswith(plain["stepdown"])
    assert (
        "2000 mm/min" in fields["high_engagement_feed"].toolTip() and "1500" in fields["high_engagement_feed"].toolTip()
    )
    assert "Not used" in fields["lead_in_feed_modifier"].toolTip()
    assert "50 %" in fields["stepover"].toolTip()
    editor.cutter.stepdown.setValue(1.5)
    editor.cutter.stepover.setValue(40)
    lead.setValue(800)
    editor.cutter.feed_controls["high_engagement_feed"].setValue(100)
    unlock.setChecked(False)
    assert show() == {"rpm"}
    assert all(box.toolTip() == plain[key] and box.styleSheet() == "" for key, box in fields.items() if key != "rpm")
    editor.close()


def test_number_boxes_share_limits_and_a_warning_state(app):
    from gcodeproducer.gui.controls import IntegerBox, NumberBox
    from gcodeproducer.gui.controls.controls_constants import WARNING_COLOUR

    box = NumberBox(0, 10, 2.5, decimals=2, unit="mm", tooltip="How deep")
    assert (box.minimum(), box.maximum(), box.value(), box.text()) == (0, 10, 2.5, "2.50 mm")
    box.set_unit("°")
    assert box.unit() == "°" and box.text() == "2.50°"  # a degree sign sits on the number
    box.set_unit("mm")
    box.setValue(42)
    assert box.value() == 10  # held inside its limits
    box.set_limits(0, 100)
    box.setValue(42)
    assert box.value() == 42
    box.set_warning("Capped at 2 mm")
    assert box.warning() == "Capped at 2 mm" and WARNING_COLOUR in box.styleSheet()
    assert box.toolTip() == "Capped at 2 mm\n\nHow deep"
    box.setToolTip("How deep, per pass")  # changing the normal tooltip keeps the warning
    assert box.toolTip().startswith("Capped at 2 mm") and box.toolTip().endswith("How deep, per pass")
    box.set_warning(None)
    assert box.warning() is None and box.styleSheet() == "" and box.toolTip() == "How deep, per pass"
    assert box.value() == 42  # a warning never changes the value
    whole = IntegerBox(1, 5, 9, unit="layers")
    assert whole.value() == 5 and whole.text() == "5 layers"
    whole.set_warning("past the end")
    whole.clear_warning()
    assert whole.styleSheet() == ""


@pytest.mark.parametrize("method", range(4))
def test_reference_drawing_previews_the_shape_and_its_size_at_the_mouse(app, method):
    """Moving the mouse shows the outline a click would make and its position and size: before the
    first click the cursor position, after it the shape; the preview equals what the click then saves."""
    import numpy as np
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor

    setup = CAMSetup()
    editor = ReferenceGeometryEditor(setup)
    seen = []
    editor.previewChanged.connect(lambda edges, text: seen.append((np.asarray(edges, float).reshape(-1, 3), text)))
    editor.method.setCurrentIndex(method)
    editor.z.setValue(-3)
    editor.start()
    editor.hover_ray([2, 3, 10], [0, 0, -1])
    edges, text = seen[-1]
    assert len(edges) == 0 and "X2.000 Y3.000 Z-3" in text  # only the position so far
    editor.accept_ray([2, 3, 10], [0, 0, -1])
    editor.hover_ray([6, 8, 10], [0, 0, -1])
    edges, text = seen[-1]
    assert len(edges) >= 8 and np.all(edges[:, 2] == -3) and not setup.reference_shapes  # a preview only
    circle = method < 2
    assert ("Diameter" in text) == circle and ("Width" in text and "Height" in text) != circle
    editor.accept_ray([6, 8, 10], [0, 0, -1])
    shape = setup.reference_shapes[0]
    line = shape.polyline()
    assert np.allclose(edges, np.stack((line[:-1], line[1:]), axis=1).reshape(-1, 3))
    assert text == editor.readout(shape)
    centre, size = shape.dimensions()
    assert f"X{centre[0]:.3f} Y{centre[1]:.3f}" in text
    assert (f"{2 * size:.3f}" if circle else f"{2 * size[0]:.3f} \u00d7 Height {2 * size[1]:.3f}") in text
    assert len(seen[-1][0]) == 0 and seen[-1][1] == ""  # cleared once the shape exists
    # Move and resize preview the selected shape too.
    editor.start("resize")
    editor.hover_ray([centre[0] + 10, centre[1] + 5, 10], [0, 0, -1])
    assert len(seen[-1][0]) and (("22.361" if circle else "Width 20.000 × Height 10.000") in seen[-1][1])
    editor.cancel()
    assert len(seen[-1][0]) == 0
    editor.close()


def test_preview_tool_settings_are_colours_switches_and_transparency(tmp_path):
    import gcodeproducer.core.settings.preferences as preferences
    from gcodeproducer.core.settings.settings_constants import DISPLAY_ONLY, SCHEMA
    from gcodeproducer.gui.controls import ColorButton
    from gcodeproducer.gui.editors.param_editor import ParamEditor

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    names = [p.name for p in SCHEMA if p.group == "Preview: tool and spindle"]
    assert names == [
        "preview_show_tool",
        "preview_show_chuck",
        "preview_flute_color",
        "preview_stickout_color",
        "preview_chuck_color",
        "preview_tool_transparency",
        "preview_chuck_transparency",
    ]
    assert set(names) <= set(DISPLAY_ONLY)  # changing them does not make the G-code stale
    values = preferences.validated(
        {"preview_flute_color": "#12AB34", "preview_chuck_color": "blue", "preview_tool_transparency": 400}
    )
    assert values["preview_flute_color"] == "#12ab34"
    assert values["preview_chuck_color"] == preferences.DEFAULTS["preview_chuck_color"]  # unreadable: the default
    assert values["preview_tool_transparency"] == 95
    preferences.save(values, tmp_path)
    assert preferences.load(tmp_path)["preview_flute_color"] == "#12ab34"
    editor = ParamEditor(SCHEMA, dict(values))
    button = editor._widgets["preview_flute_color"]
    assert isinstance(button, ColorButton) and button.color() == "#12ab34"
    seen = []
    editor.changed.connect(seen.append)
    button.setColor("#00ff00")
    assert editor.values["preview_flute_color"] == "#00ff00" and seen
    button.setColor("nonsense")
    assert button.color() == "#808080"


def test_reference_line_and_snap_to_grid(app):
    import numpy as np
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.gui.editors.editors_constants import REFERENCE_DRAW_MODES
    from gcodeproducer.gui.editors.reference_geometry_editor import ReferenceGeometryEditor

    setup = CAMSetup()
    editor = ReferenceGeometryEditor(setup)
    previews = []
    editor.previewChanged.connect(lambda lines, text: previews.append((lines, text)))
    line = next(i for i, mode in enumerate(REFERENCE_DRAW_MODES) if mode[1] == "line")
    editor.method.setCurrentIndex(line)
    # Off by default: clicks land where they are.
    assert not editor.snap.isChecked() and not editor.snap_size.isEnabled() and editor.snap_size.value() == 1.0
    editor.snap.setChecked(True)
    assert editor.snap_size.isEnabled()
    editor.snap_size.setValue(2.5)
    editor.start()
    editor.hover_ray([1.4, -3.8, 10], [0, 0, -1])
    assert previews[-1][1].startswith("First endpoint: X2.500 Y-5.000")  # where the click will land
    editor.accept_ray([1.4, -3.8, 10], [0, 0, -1])
    assert editor.first == (2.5, -5.0)
    editor.hover_ray([11.2, 6.1, 10], [0, 0, -1])
    lines, text = previews[-1]
    assert np.allclose(np.asarray(lines)[:, :2], [(2.5, -5), (10, 5)])  # the preview, snapped too
    assert "From X2.500 Y-5.000 to X10.000 Y5.000" in text and "Length 12.500 mm" in text
    editor.accept_ray([11.2, 6.1, 10], [0, 0, -1])
    (shape,) = setup.reference_shapes
    assert shape.kind == "line" and np.allclose(shape.polyline()[:, :2], [(2.5, -5), (10, 5)])
    assert "Line 1" in shape.summary() and "L12.5" in shape.summary()
    # Numeric edit: length and angle.
    assert editor.size_label.text() == "Length, angle" and editor.fields["b"].isVisible() is not None
    assert editor.fields["a"].value() == pytest.approx(12.5) and editor.fields["b"].value() == pytest.approx(
        53.13, abs=0.01
    )
    editor.fields["b"].setValue(0.0)
    assert np.allclose(shape.polyline()[:, :2], [(0, 0), (12.5, 0)])
    # Move snaps the centre; resize puts the end on the grid.
    editor.cancel()
    editor.start("move")
    editor.accept_ray([3.6, 1.1, 10], [0, 0, -1])
    assert np.allclose(shape.dimensions()[0], (2.5, 0))
    editor.start("resize")
    editor.accept_ray([4.9, 6.4, 10], [0, 0, -1])
    assert np.allclose(shape.polyline()[:, :2], [(0, -7.5), (5, 7.5)])  # (4.9, 6.4) lands on (5, 7.5)
    # Unchecked again: no snapping.
    editor.snap.setChecked(False)
    assert np.allclose(editor.snapped(np.array([1.234, 5.678, 0.0])), (1.234, 5.678, 0.0))
    editor.close()


@pytest.mark.parametrize("work", ["cam", "cam4", "laser", "laser4"])
def test_the_operation_pane_shows_the_rows_its_tables_name_for_each_kind_of_work_and_operation(app, work):
    """Which rows of the Operation pane show and which are enabled is read from OPERATION_ROWS and
    OPERATION_ENABLED for every kind of work and operation kind; a new operation starts as NEW_OPERATIONS say."""
    from gcodeproducer.core.cam import CAMSetup
    from gcodeproducer.core.cam.cam_constants import KINDS_OF
    from gcodeproducer.core.libraries.profile import Profile
    from gcodeproducer.gui.editors.cam_editor import CAMEditor
    from operator import attrgetter

    from gcodeproducer.gui.editors.editors_constants import NEW_OPERATIONS, OPERATION_ENABLED, OPERATION_ROWS

    editor = CAMEditor()
    setup = CAMSetup()
    setup.set_mode(work)
    editor.set_tools([Profile("tool", "Illustrative cutter")])
    editor.set_setup(setup)
    assert setup.work == work
    if not setup.groups:
        editor.add_tool()
    form, rows = editor.operation_form, editor._row_widgets
    for kind in KINDS_OF[work]:
        editor.rebuild((0, None))
        editor.kind.setCurrentIndex(editor.kind.findData(kind))
        editor.add_operation()
        op = editor.operation()
        assert op.kind == kind
        for works, kinds, values in NEW_OPERATIONS:
            if work in works and kinds in (None, kind):
                assert all(attrgetter(name)(op) == value for name, value in values.items())
        for name, (works, kinds, flag) in OPERATION_ROWS.items():
            shown = work in works and (kinds is None or kind in kinds) and (flag is None or getattr(op, flag))
            assert all(form.isRowVisible(widget) == shown for widget in rows[name]), (work, kind, name)
        for name, uses in OPERATION_ENABLED.items():
            on = any(op.kind == k and s in (None, op.strategy) for k, s in uses)
            assert all(widget.isEnabled() == on for widget in rows[name]), (work, kind, name)
    assert [editor.kind.itemData(i) for i in range(editor.kind.count())] == list(KINDS_OF[work])
