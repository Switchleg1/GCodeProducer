import os

# a small slicing worker pool for the test run (the default uses most cores)
os.environ.setdefault("GCODEPRODUCER_WORKERS", "3")

import pytest
from tests.helpers import write_boxes
from tests.helpers import add_fixed_tools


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


@pytest.fixture
def cube_stl(tmp_path):
    return str(_write_cube(tmp_path / "cube.stl"))


@pytest.fixture
def libset(tmp_path):
    import gcodeproducer.core.libraries.defaults as defaults
    from gcodeproducer.core.libraries.library_set import LibrarySet

    ls = LibrarySet(tmp_path / "lib")
    defaults.seed(ls, save=False)
    return add_fixed_tools(ls)  # the two fixed-rate cutters the tests were written against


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
