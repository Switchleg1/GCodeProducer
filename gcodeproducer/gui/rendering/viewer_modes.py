"""ViewerModes — what the Prepare viewer says and what Esc does in each of its modes (picking, placing, ...).

The modes are the viewer's own flags; which come first, what each says and how each is left are the tables
VIEWER_HINTS and VIEWER_ESCAPES (rendering_constants).
"""

from __future__ import annotations

from gcodeproducer.gui.rendering.rendering_constants import VIEWER_ESCAPES, VIEWER_HINTS


class ViewerModes:
    """Reads a ModelViewer's mode flags (see the module); owned by the viewer."""

    def __init__(self, viewer):
        self.viewer = viewer

    def active(self, name):
        """Whether the viewer is in mode ``name`` ("empty": no model loaded)."""
        viewer = self.viewer
        return viewer.vertices is None if name == "empty" else bool(getattr(viewer, name))

    def hint(self):
        """The line shown over the viewer: the first mode that is on says it."""
        viewer = self.viewer
        for name, text in VIEWER_HINTS:
            if not self.active(name):
                continue
            if name != "cam_pick_mode":
                return text
            hint = viewer._cam_pick_hint(viewer.cam_pick_mode)
            return viewer.tool_readout + "\n" + hint if viewer.tool_readout else hint
        if viewer.stock is not None and viewer.stock.allocated:
            return (
                "Ctrl+drag moves the model, Alt+drag the material, Ctrl+Alt+drag both  \u2022  "
                "drag to orbit, right-drag to pan"
            )
        return "Ctrl+drag the model to move it  \u2022  drag to orbit, right-drag to pan"

    def escape(self):
        """Esc: leave the first mode that is on; whether there was one."""
        viewer = self.viewer
        for names, steps in VIEWER_ESCAPES:
            if not any(self.active(name) for name in names):
                continue
            for kind, target, arguments in steps:
                if kind == "call":
                    getattr(viewer, target)(*arguments)
                else:  # "emit": a signal of the viewer
                    getattr(viewer, target).emit(*arguments)
            return True
        return False
