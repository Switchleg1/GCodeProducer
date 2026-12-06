"""Messages panel (warnings/errors history) and pop-ups with "Don't show this again"."""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QMessageBox


def show_message(
    parent,
    prefs: dict,
    key: str,
    level: str,
    title: str,
    text: str,
    question: bool = False,
    default_no: bool = False,
    cancel: bool = False,
) -> bool | None:
    """Pop-up with "Don't show this again". Returns True for OK/Yes (and when disabled).

    Disabled messages are not shown; a disabled *question* permits the action as
    if the user chose Yes. Checking "Don't show this again" stores the preference
    in ``prefs['messages']``; the caller persists ``prefs``.

    ``cancel``: a question with Yes, No and Cancel (None), where No still goes on (Yes: do something first, such
    as saving). Its "Don't show this again" is remembered with No, and a disabled one answers No.
    """
    messages = prefs.setdefault("messages", {})
    if not messages.get(key, True):
        return not cancel
    box = QMessageBox(parent)
    box.setIcon(
        {"error": QMessageBox.Icon.Critical, "warning": QMessageBox.Icon.Warning}.get(
            level, QMessageBox.Icon.Information
        )
    )
    box.setWindowTitle(title)
    box.setText(text)
    if question:
        buttons = QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        box.setStandardButtons(buttons | QMessageBox.StandardButton.Cancel if cancel else buttons)
        box.setDefaultButton(QMessageBox.StandardButton.No if default_no else QMessageBox.StandardButton.Yes)
    check = QCheckBox("Don't show this again")
    check.setToolTip("Re-enable it in Settings \u2192 Messages. It is still recorded in the Messages panel.")
    box.setCheckBox(check)
    result = box.exec()
    if cancel:
        if result == QMessageBox.StandardButton.Cancel:
            return None
        if check.isChecked() and result == QMessageBox.StandardButton.No:
            messages[key] = False
        return result == QMessageBox.StandardButton.Yes
    accepted = not question or result == QMessageBox.StandardButton.Yes
    if check.isChecked() and (accepted or not question):
        # Remembering a "No" would silently cancel later actions; only accepted answers are remembered.
        messages[key] = False
    return accepted
