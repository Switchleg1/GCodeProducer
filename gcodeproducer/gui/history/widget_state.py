"""Widget mementos, including selection and check states, across rebuilt forms."""

from PyQt6.QtCore import QSignalBlocker
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QScrollBar,
    QSpinBox,
    QTabBar,
    QTextEdit,
    QWidget,
)

from .history_constants import DIRECT_RESTORE_SETTERS, SELECTION_STATES, SIMPLE_WIDGET_STATES, WIDGET_KINDS
from .widget_kinds import WidgetKinds


def widgets(root):
    """Stable structural addresses; never descend into a control's Qt internals."""

    def walk(parent, path):
        counts = {}
        for child in parent.children():
            if not isinstance(child, QWidget) or isinstance(child, (QMenu, QScrollBar, QDialog)):
                continue
            if child.property("historyIgnore"):
                continue
            # Dock tab bars are QMainWindow implementation details. restoreState()
            # replaces them using deferred deletion; recording the obsolete bars
            # would invent an edit on the next event-loop turn and destroy Redo.
            if isinstance(parent, QMainWindow) and isinstance(child, QTabBar):
                continue
            tag = (type(child).__name__, child.objectName())
            index = counts.get(tag, 0)
            counts[tag] = index + 1
            key = path + ((tag, index),)
            yield key, child
            if not isinstance(
                child,
                (QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit, QTextEdit, QAbstractItemView, QTabBar),
            ):
                yield from walk(child, key)

    return dict(walk(root, ()))


def capture(root):
    """The values of the input widgets under ``root``, by widget key, for undo."""
    out = {}
    for key, w in widgets(root).items():
        for types, kind, getter in SIMPLE_WIDGET_STATES:
            if isinstance(w, types):
                out[key] = (kind, getattr(w, getter)())
                break
        else:
            value = _capture_complex(w)
            if value is not None:
                out[key] = value
    return out


def _capture_complex(w):
    """The state of a widget that is not a plain value (WIDGET_KINDS: the first kind its class has decides)."""
    for types, kind in WIDGET_KINDS:
        if isinstance(w, types):
            return getattr(WidgetKinds, "capture_" + kind)(w)
    return None


def restore(root, state, *, emit=False, selections_only=False):
    """Selections first: their callbacks may replace forms. Values then target the new form."""
    controls = widgets(root)
    for key, value in state.items():
        kind, *data = value
        if selections_only != (kind in SELECTION_STATES):
            continue
        w = (widgets(root) if selections_only else controls).get(key)
        if w is None:
            continue
        blocker = None if emit else QSignalBlocker(w)
        try:
            setter = DIRECT_RESTORE_SETTERS.get(kind)
            if setter is not None:
                getattr(w, setter)(data[0])
            else:
                getattr(WidgetKinds, "restore_" + kind)(w, data, emit)
        finally:
            del blocker
