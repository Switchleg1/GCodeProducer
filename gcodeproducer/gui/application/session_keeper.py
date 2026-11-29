"""SessionKeeper — a stored work session that was not read in full is not overwritten until something changes."""

from __future__ import annotations

import json

from gcodeproducer.gui.application.application_constants import SESSION_VIEW_KEYS
from gcodeproducer.gui.application.work_session import capture


class SessionKeeper:
    """Holds the stored text of a session the window could only read in part, or not at all.

    Closing the window stores the session as it stands. After a partial
    read that would make the loss final: operations of a kind this version
    does not have, a model whose file was missing, a session a newer version
    wrote. So the stored text is kept, and written back unchanged on closing
    unless the user has changed the work since (moving the camera or the
    docks does not count).
    """

    def __init__(self, window):
        self.w = window
        self.raw = None  # stored text to preserve
        self.loaded = None  # the work as it stood right after reading it

    def work(self):
        """The session as it stands, less the view (window layout and camera), as comparable text."""
        data = capture(self.w)
        return json.dumps({key: value for key, value in data.items() if key not in SESSION_VIEW_KEYS}, sort_keys=True)

    def keep(self, raw):
        self.raw, self.loaded = raw, self.work()

    def release(self):
        self.raw = self.loaded = None

    def to_store(self):
        """The text to store on closing."""
        if self.raw is not None and self.work() == self.loaded:
            return self.raw
        return json.dumps(capture(self.w))
