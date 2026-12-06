"""WidgetKinds — how undo reads and puts back each kind of input widget that is not a plain value.

Which kinds there are, and which widget classes have them, is ``history_constants.WIDGET_KINDS``; a kind's
methods are ``capture_<kind>`` and ``restore_<kind>``.
"""

from __future__ import annotations

from PyQt6.QtCore import QItemSelectionModel, QModelIndex, Qt


def tree_items(tree):
    """(path, item) for every item of a tree widget, depth first."""

    def walk(parent, path=()):
        for i in range(parent.childCount()):
            item = parent.child(i)
            key = path + (i,)
            yield key, item
            yield from walk(item, key)

    return dict(walk(tree.invisibleRootItem()))


def index_path(index):
    """A model index as a tuple of (row, column) from the root."""
    path = ()
    while index.isValid():
        path = ((index.row(), index.column()),) + path
        index = index.parent()
    return path


def model_index(model, path):
    """The model index a path from ``index_path`` names."""
    index = QModelIndex()
    for row, column in path:
        index = model.index(row, column, index)
    return index


class WidgetKinds:
    """Reads (``capture_<kind>``: the state, or None when the widget has none to keep) and puts back
    (``restore_<kind>``) each kind of widget state that is not a plain value (see the module)."""

    @staticmethod
    def capture_check(w):
        """A checkable button."""
        return ("check", w.isChecked()) if w.isCheckable() else None

    @staticmethod
    def restore_check(w, data, emit):
        w.setChecked(data[0])
        if not emit and w.objectName() in ("sectionHeader", "subsectionHeader"):
            w.parent()._on_toggle(data[0])

    @staticmethod
    def capture_text(w):
        """A line edit that can be typed in."""
        return None if w.isReadOnly() else ("text", w.text())

    @staticmethod
    def restore_text(w, data, emit):
        w.setText(data[0])
        if emit:
            w.editingFinished.emit()

    @staticmethod
    def capture_plain(w):
        """A text box that can be typed in."""
        return None if w.isReadOnly() else ("plain", w.toPlainText())

    @staticmethod
    def restore_plain(w, data, _emit):
        if w.toPlainText() != data[0]:
            w.setPlainText(data[0])

    @staticmethod
    def capture_list(w):
        """A list: its current row, and each item's selection and check."""
        items = (w.item(j) for j in range(w.count()))
        return ("list", w.currentRow(), tuple((i.isSelected(), i.checkState().value) for i in items))

    @staticmethod
    def restore_list(w, data, _emit):
        w.setCurrentRow(data[0])
        for j, (selected, check) in enumerate(data[1][: w.count()]):
            w.item(j).setSelected(selected)
            w.item(j).setCheckState(Qt.CheckState(check))

    @staticmethod
    def capture_tree(w):
        """A tree: its current item, and each item's selection, expansion and checks."""
        items = tree_items(w)
        return (
            "tree",
            next((p for p, it in items.items() if it is w.currentItem()), None),
            tuple(
                (p, it.isSelected(), it.isExpanded(), tuple(it.checkState(c).value for c in range(w.columnCount())))
                for p, it in items.items()
            ),
        )

    @staticmethod
    def restore_tree(w, data, _emit):
        items = tree_items(w)
        w.setCurrentItem(items.get(data[0]))
        for path, selected, expanded, checks in data[1]:
            item = items.get(path)
            if item is not None:
                item.setSelected(selected)
                item.setExpanded(expanded)
                for c, check in enumerate(checks):
                    item.setCheckState(c, Qt.CheckState(check))

    @staticmethod
    def capture_view(w):
        """Any other item view with a selection: its current index and selected indexes."""
        if w.selectionModel() is None:
            return None
        return (
            "view",
            index_path(w.currentIndex()),
            tuple(index_path(i) for i in w.selectionModel().selectedIndexes()),
        )

    @staticmethod
    def restore_view(w, data, _emit):
        if w.model() is None:
            return
        w.setCurrentIndex(model_index(w.model(), data[0]))
        selection = w.selectionModel()
        selection.clearSelection()
        for path in data[1]:
            selection.select(model_index(w.model(), path), QItemSelectionModel.SelectionFlag.Select)
