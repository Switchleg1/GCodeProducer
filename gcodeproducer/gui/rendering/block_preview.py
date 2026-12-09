"""BlockPreview — in Place blocks mode, what a click would place, shown under the mouse before it is clicked.

The block that would be placed is drawn in the preview colour (Settings: Support block preview, pink by default);
where a click would place nothing (no model above the point, or the top of the model) a square of the block's
size is drawn on the bed in the miss colour (red by default). The block itself is worked out by the window
(SupportBlocks), from the point the viewer reports (``ModelViewer.placeBlockHovered``).
"""

from __future__ import annotations

import numpy as np
from OpenGL import GL
from PyQt6.QtGui import QColor

from gcodeproducer.core.jobs.placement import face_normals
from gcodeproducer.gui.rendering.box_geometry import box_corners
from gcodeproducer.gui.rendering.gl_mesh import _Mesh
from gcodeproducer.gui.rendering.rendering_constants import (
    _BOX_EDGES,
    _BOX_FACES,
    PREVIEW_BLOCK_ALPHA,
    PREVIEW_COLORS,
    PREVIEW_MISS_LIFT,
)


class BlockPreview:
    """The block a click would place, or the square where it would place none (see the module); owned by the
    ModelViewer."""

    def __init__(self, viewer):
        self.viewer = viewer
        self.block = None  # the SupportBlock a click would place
        self.miss = None  # (x, y, size): a click there places none
        self.target = None  # the last point reported, so a still mouse is not worked out again
        self.colors = {key: QColor(default).getRgbF()[:3] for key, (_name, default) in PREVIEW_COLORS.items()}
        self.faces = self.edges = None
        self._dirty = True

    def init_gl(self):
        """Make the buffers (in the viewer's GL context)."""
        self.faces, self.edges = _Mesh(False), _Mesh(False)
        self._dirty = True

    def set_colors(self, preferences):
        """The colours from Settings (``PREVIEW_COLORS``)."""
        for key, (name, default) in PREVIEW_COLORS.items():
            self.colors[key] = QColor(str(preferences.get(name, default))).getRgbF()[:3]
        self.viewer.update()

    # ------------------------------------------------------------------ state
    def point(self, mx, my):
        """Where a click at (mx, my) places a block from: (x, y, z, the face there points down), or None."""
        viewer = self.viewer
        pt, tri = viewer.pick(mx, my)
        if tri >= 0:
            normal, _ = face_normals(viewer.vertices, viewer.triangles[tri : tri + 1])
            return float(pt[0]), float(pt[1]), float(pt[2]), bool(normal[0][2] < -0.1)
        origin, _direction = viewer.ray(mx, my)
        p = viewer._plane_point(mx, my, 0.0) if origin[2] > 0 else None
        return None if p is None else (float(p[0]), float(p[1]), 0.0, False)

    def hover(self, mx, my):
        """The mouse moved in Place blocks mode: report the point under it (None: off the bed and the model)."""
        target = self.point(mx, my)
        key = None if target is None else tuple(round(v, 3) for v in target[:3]) + (target[3],)
        if key != self.target:
            self.target = key
            self.viewer.placeBlockHovered.emit(target)

    def show(self, block=None, miss=None):
        """Show ``block`` (a click places it) or ``miss`` ((x, y, size): a click there places none); neither:
        nothing."""
        self.block, self.miss = block, miss
        self._dirty = True
        self.viewer.update()

    def clear(self):
        """Nothing to show (the mode ended, or the mouse left the bed)."""
        self.target = None
        self.show()

    # ------------------------------------------------------------------ drawing
    def draw(self, mvp, program):
        """Draw the block (faces see-through, edges solid) or the miss square, with ``program`` (flat colour)."""
        if self.faces is None or (self.block is None and self.miss is None):
            return
        if self._dirty:
            self._upload()
        color = self.colors["block" if self.block is not None else "miss"]
        GL.glUseProgram(program)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(program, "uMVP"), 1, GL.GL_TRUE, mvp)
        ucol = GL.glGetUniformLocation(program, "uColor")
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glUniform4f(ucol, *color, PREVIEW_BLOCK_ALPHA)
        self.faces.draw(GL.GL_TRIANGLES)
        GL.glDisable(GL.GL_DEPTH_TEST)  # its outline shows through the model
        GL.glUniform4f(ucol, *color, 1.0)
        self.edges.draw(GL.GL_LINES)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)

    def _upload(self):
        self._dirty = False
        if self.block is not None:
            corners = box_corners(self.block)
            self.faces.upload(corners[np.array(_BOX_FACES).ravel()])
            self.edges.upload(corners[np.array(_BOX_EDGES).ravel()])
            return
        x, y, size = self.miss
        h = size / 2
        square = np.array(
            [[x - h, y - h, 0], [x + h, y - h, 0], [x + h, y + h, 0], [x - h, y + h, 0]], np.float32
        ) + np.array([0, 0, PREVIEW_MISS_LIFT], np.float32)
        self.faces.upload(square[[0, 1, 2, 0, 2, 3]])
        self.edges.upload(square[[0, 1, 1, 2, 2, 3, 3, 0]])
