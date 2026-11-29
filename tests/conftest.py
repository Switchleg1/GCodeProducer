import os
import struct

# a small slicing worker pool for the test run (the default uses most cores)
os.environ.setdefault("GCODEPRODUCER_WORKERS", "3")

import pytest


@pytest.fixture(autouse=True, scope="session")
def _qt_application_lifetime():
    """Keep one Qt application alive across GUI modules and deferred widget deletion.

    Module-scoped QApplication wrappers can otherwise die while another module's
    closed widgets still await deletion, causing native crashes/wrong wrappers.
    """
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        from PyQt6.QtWidgets import QApplication
    except ImportError:
        yield None
        return
    app = QApplication.instance() or QApplication([])
    yield app


class UnexpectedDialog(AssertionError):
    """A test opened a modal dialog it did not replace: offscreen, that would block for ever."""


@pytest.fixture(autouse=True)
def _no_modal_dialogs(monkeypatch):
    """Any modal dialog a test has not replaced fails the test at once instead of hanging it.

    A test that expects a dialog replaces that one call itself (its own
    monkeypatch wins over this one); everything else raises with the dialog's
    text, so a slice that failed in the worker shows its error, not a timeout.
    """
    try:
        from PyQt6.QtWidgets import QColorDialog, QDialog, QFileDialog, QInputDialog, QMessageBox
    except ImportError:
        return

    def refuse(name):
        def opened(*args, **kwargs):
            box = args[0] if args else None
            text = box.text() if isinstance(box, QMessageBox) else ", ".join(str(a) for a in args[1:4])
            raise UnexpectedDialog(f"{name} opened in a test: {text}")

        return opened

    monkeypatch.setattr(QMessageBox, "exec", refuse("QMessageBox"))
    monkeypatch.setattr(QDialog, "exec", refuse("QDialog"))
    for cls, names in (
        (QMessageBox, ("question", "warning", "information", "critical", "about")),
        (QFileDialog, ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory")),
        (QInputDialog, ("getText", "getItem", "getInt", "getDouble")),
        (QColorDialog, ("getColor",)),
    ):
        for name in names:
            monkeypatch.setattr(cls, name, refuse(f"{cls.__name__}.{name}"))


@pytest.fixture(autouse=True)
def _isolated_qt_settings(monkeypatch):
    """Never read or write the user's real window/pane state from tests."""
    import os

    if not os.environ.get("GCODEPRODUCER_SETTINGS", "").startswith("pytest"):
        monkeypatch.setenv("GCODEPRODUCER_SETTINGS", "pytest_default")


@pytest.fixture(autouse=True, scope="session")
def _clear_default_test_settings():
    try:
        from PyQt6.QtCore import QSettings
    except ImportError:
        yield
        return
    QSettings("GCodeProducer", "pytest_default").clear()
    yield
    QSettings("GCodeProducer", "pytest_default").clear()


def _write_cube(path, size=20.0):
    return write_boxes(path, [(0, 0, 0, size, size, size)])


def write_boxes(path, boxes):
    """Binary STL of several (disjoint) axis-aligned boxes (x0, y0, z0, x1, y1, z1)."""
    tris = []
    for x0, y0, z0, x1, y1, z1 in boxes:
        v = [
            (x0, y0, z0),
            (x1, y0, z0),
            (x1, y1, z0),
            (x0, y1, z0),
            (x0, y0, z1),
            (x1, y0, z1),
            (x1, y1, z1),
            (x0, y1, z1),
        ]
        quads = [
            ((0, 3, 2, 1), (0, 0, -1)),
            ((4, 5, 6, 7), (0, 0, 1)),
            ((0, 1, 5, 4), (0, -1, 0)),
            ((1, 2, 6, 5), (1, 0, 0)),
            ((2, 3, 7, 6), (0, 1, 0)),
            ((3, 0, 4, 7), (-1, 0, 0)),
        ]
        for (a, b, c, d), n in quads:
            tris.append((n, v[a], v[b], v[c]))
            tris.append((n, v[a], v[c], v[d]))
    with open(path, "wb") as f:
        f.write(b"\0" * 80)
        f.write(struct.pack("<I", len(tris)))
        for n, a, b, c in tris:
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
    return str(path)


def frame_tris(x0, y0, x1, y1, hx0, hy0, hx1, hy1, z0, z1):
    """Triangles (normal, a, b, c) of a closed plate with a rectangular through-hole."""
    o = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # outer, CCW
    h = [(hx0, hy0), (hx1, hy0), (hx1, hy1), (hx0, hy1)]  # hole, CCW
    tris = []
    for k in range(4):
        a, b, c, d = o[k], o[(k + 1) % 4], h[(k + 1) % 4], h[k]
        # top ring (+Z) and bottom ring (-Z)
        tris.append(((0, 0, 1), (*a, z1), (*b, z1), (*c, z1)))
        tris.append(((0, 0, 1), (*a, z1), (*c, z1), (*d, z1)))
        tris.append(((0, 0, -1), (*a, z0), (*c, z0), (*b, z0)))
        tris.append(((0, 0, -1), (*a, z0), (*d, z0), (*c, z0)))
        # outer wall (outward) and hole wall (facing into the hole)
        tris.append(((0, 0, 0), (*a, z0), (*b, z0), (*b, z1)))
        tris.append(((0, 0, 0), (*a, z0), (*b, z1), (*a, z1)))
        tris.append(((0, 0, 0), (*d, z0), (*d, z1), (*c, z1)))
        tris.append(((0, 0, 0), (*d, z0), (*c, z1), (*c, z0)))
    return tris


def write_tris(path, tris):
    with open(path, "wb") as f:
        f.write(b"\0" * 80)
        f.write(struct.pack("<I", len(tris)))
        for n, a, b, c in tris:
            f.write(struct.pack("<12fH", *n, *a, *b, *c, 0))
    return str(path)


def box_tris(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    out = []
    for a, b, c, d in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        out += [((0, 0, 0), v[a], v[b], v[c]), ((0, 0, 0), v[a], v[c], v[d])]
    return out


@pytest.fixture
def cube_stl(tmp_path):
    return str(_write_cube(tmp_path / "cube.stl"))


@pytest.fixture
def libset(tmp_path):
    import gcodeproducer.core.libraries.defaults as defaults
    from gcodeproducer.core.libraries.library_set import LibrarySet

    ls = LibrarySet(tmp_path / "lib")
    defaults.seed(ls, save=False)
    return ls


def ring_tris(cx, cy, r_out, r_in, z0, z1, n=64):
    """Closed annulus (disc with a round through-hole) as triangles."""
    import math

    out = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        o0 = (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0))
        o1 = (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1))
        i0 = (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0))
        i1 = (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))
        out += [
            ((0, 0, 1), (*o0, z1), (*o1, z1), (*i1, z1)),
            ((0, 0, 1), (*o0, z1), (*i1, z1), (*i0, z1)),
            ((0, 0, -1), (*o0, z0), (*i1, z0), (*o1, z0)),
            ((0, 0, -1), (*o0, z0), (*i0, z0), (*i1, z0)),
            ((0, 0, 0), (*o0, z0), (*o1, z0), (*o1, z1)),
            ((0, 0, 0), (*o0, z0), (*o1, z1), (*o0, z1)),
            ((0, 0, 0), (*i0, z0), (*i1, z1), (*i1, z0)),
            ((0, 0, 0), (*i0, z0), (*i0, z1), (*i1, z1)),
        ]
    return out


#: settings that moved from the process' Support section to the model (Model > Support)
MODEL_SUPPORT_KEYS = {
    "placement": "mode",
    "overhang_angle": "overhang_angle",
    "edge_margin": "extend",
    "fill_holes": "fill_holes",
}


def model_support(params: dict, enabled: bool = True):
    """Split ``params`` into (ModelSupport, remaining process settings for the support step)."""
    from gcodeproducer.core.fdm.model_support import ModelSupport

    ms = ModelSupport(mode="buildplate")
    proc = {}
    for k, v in params.items():
        if k in MODEL_SUPPORT_KEYS:
            setattr(ms, MODEL_SUPPORT_KEYS[k], v)
        else:
            proc[k] = v
    if not enabled:
        ms.mode = "none"
    return ms, proc


@pytest.fixture(scope="module")
def app():
    """The Qt application (GUI tests; a module may define its own)."""
    QtWidgets = pytest.importorskip("PyQt6.QtWidgets")
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    """A main window with its own empty library and Qt settings."""
    monkeypatch.setenv("GCODEPRODUCER_LIBRARY", str(tmp_path / "lib"))
    monkeypatch.setenv("GCODEPRODUCER_SETTINGS", f"pytest_{tmp_path.name}")
    from PyQt6.QtCore import QSettings

    QSettings("GCodeProducer", f"pytest_{tmp_path.name}").clear()
    from gcodeproducer.gui.application.main_window import MainWindow

    w = MainWindow()
    yield w
    w.dirty = {k: False for k in w.dirty}
    w.close()
    QSettings("GCodeProducer", f"pytest_{tmp_path.name}").clear()
