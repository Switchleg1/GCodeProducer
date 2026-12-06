"""Headless GUI tests of laser work (offscreen Qt)."""

import os
import time

import numpy as np

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")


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
    tree = win.messages.tree  # (the slice's Info line counts its operations)
    assert any(
        "Slice: Sliced in " in tree.topLevelItem(i).text(2) and ": 1 operation, " in tree.topLevelItem(i).text(2)
        for i in range(tree.topLevelItemCount())
    )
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
