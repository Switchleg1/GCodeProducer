"""Build plate drawing shared by the Prepare and the Preview view.

Both views draw the same plate from the machine profile (bed / work area size,
origin and build height), so switching views never changes the dimensions:
a filled plate, a 10 mm grid (50 mm on very large beds), the plate outline and
the build-volume frame.
"""

from __future__ import annotations
from gcodeproducer.core.geometry.geometry_constants import BINARY_BOX_EDGES, BINARY_BOX_FACES
import math
import numpy as np
from .rendering_constants import ROTARY_MARK_COLOUR
from OpenGL import GL


def bed_geometry(rect):
    """Vertex arrays (plate quad, grid lines, outline loop, volume lines) for ``rect``."""
    x0, y0, x1, y1, h = rect
    plate = np.array([[x0, y0, -0.02], [x1, y0, -0.02], [x1, y1, -0.02], [x0, y1, -0.02]], np.float32)
    outline = np.array([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]], np.float32)
    step = 10.0 if max(x1 - x0, y1 - y0) <= 600 else 50.0
    pts = []
    for x in np.arange(math.ceil(x0 / step) * step, x1 + 1e-6, step):
        pts += [(x, y0, 0), (x, y1, 0)]
    for y in np.arange(math.ceil(y0 / step) * step, y1 + 1e-6, step):
        pts += [(x0, y, 0), (x1, y, 0)]
    grid = np.array(pts, np.float32).reshape(-1, 3)
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    vol = []
    for i in range(4):
        a, b = c[i], c[(i + 1) % 4]
        vol += [(a[0], a[1], h), (b[0], b[1], h), (a[0], a[1], 0), (a[0], a[1], h)]
    return plate, grid, outline, np.array(vol, np.float32)


def tab_geometry(bounds):
    """Line and triangle vertices for drawing holding-tab boxes."""
    edges, faces = [], []
    for lo, hi in bounds:
        c = np.array([[x, y, z] for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])])
        for a, b in BINARY_BOX_EDGES:
            edges.extend((c[a], c[b]))
        for a, b, d, e in BINARY_BOX_FACES:
            faces.extend((c[a], c[b], c[d], c[a], c[d], c[e]))
    return (np.asarray(faces, np.float32).reshape(-1, 3), np.asarray(edges, np.float32).reshape(-1, 3))


class BedRenderer:
    """Owns the GL buffers of the plate; create it inside ``initializeGL``."""

    def __init__(self, mesh_cls):
        self.m_plate = mesh_cls(False)
        self.m_grid = mesh_cls(False)
        self.m_outline = mesh_cls(False)
        self.m_volume = mesh_cls(False)
        self.m_stock = mesh_cls(False)
        self.m_axis = mesh_cls(False)  # 4-axis work: the turning axis marked on the stock
        self.m_tabs = mesh_cls(False)
        self.m_tab_edges = mesh_cls(False)
        self.m_material = [mesh_cls(False) for _ in range(3)]
        self.rect = None

    def upload(self, rect) -> None:
        self.rect = tuple(rect)
        plate, grid, outline, vol = bed_geometry(rect)
        self.m_plate.upload(plate)
        self.m_grid.upload(grid)
        self.m_outline.upload(outline)
        self.m_volume.upload(vol)

    def upload_stock(self, stock, axis=None):
        """The stock to draw, and for 4-axis work its turning ``axis`` (a RotaryAxis): a round bar is drawn round,
        and the axis is marked with a circle on each end of the stock.
        """
        points = []
        faces = []
        self.m_axis.upload(
            np.zeros((0, 3), np.float32) if axis is None else np.asarray(axis.mark(), np.float32).reshape(-1, 3)
        )
        if axis is not None and axis.round:
            points, faces = axis.wire(), axis.skin()
        elif stock is not None and stock.allocated:
            lo, hi = stock.bounds
            c = np.array([[x, y, z] for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])])
            for a, b in BINARY_BOX_EDGES:
                points.extend((c[a], c[b]))
            for a, b, d, e in BINARY_BOX_FACES:
                faces.extend((c[a], c[b], c[d], c[a], c[d], c[e]))
        self.upload_material(np.asarray(faces, np.float32).reshape(-1, 3))
        self.m_stock.upload(np.asarray(points, np.float32).reshape(-1, 3))

    def upload_tabs(self, bounds):
        faces, edges = tab_geometry(bounds)
        self.m_tabs.upload(faces)
        self.m_tab_edges.upload(edges)

    def draw_tabs(self, prog, mvp):
        GL.glUseProgram(prog)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(prog, "uMVP"), 1, GL.GL_TRUE, mvp)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthMask(GL.GL_FALSE)
        GL.glUniform4f(GL.glGetUniformLocation(prog, "uColor"), 0.65, 0.25, 1.0, 0.35)
        self.m_tabs.draw(GL.GL_TRIANGLES)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)
        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glUniform4f(GL.glGetUniformLocation(prog, "uColor"), 0.85, 0.45, 1.0, 1.0)
        self.m_tab_edges.draw(GL.GL_LINES)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def upload_material(self, positions):
        triangles = np.asarray(positions, np.float32).reshape(-1, 3, 3)
        normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        axes = np.argmax(np.abs(normal), axis=1) if len(triangles) else np.zeros(0, int)
        for axis, mesh in enumerate(self.m_material):
            mesh.upload(triangles[axes == axis].reshape(-1, 3))

    def draw_material(self, prog, mvp):
        GL.glUseProgram(prog)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(prog, "uMVP"), 1, GL.GL_TRUE, mvp)
        GL.glEnable(GL.GL_BLEND)
        GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
        GL.glDepthMask(GL.GL_FALSE)
        for mesh, color in zip(
            self.m_material, ((0.50, 0.35, 0.16, 0.45), (0.70, 0.48, 0.20, 0.42), (0.90, 0.70, 0.35, 0.35))
        ):
            GL.glUniform4f(GL.glGetUniformLocation(prog, "uColor"), *color)
            mesh.draw(GL.GL_TRIANGLES)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)

    def draw_stock(self, prog, mvp):
        GL.glUseProgram(prog)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(prog, "uMVP"), 1, GL.GL_TRUE, mvp)
        GL.glUniform4f(GL.glGetUniformLocation(prog, "uColor"), 0.95, 0.65, 0.22, 1.0)
        self.m_stock.draw(GL.GL_LINES)
        if self.m_axis.count:  # seen through the stock and the model: it is a mark, not a thing
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glUniform4f(GL.glGetUniformLocation(prog, "uColor"), *ROTARY_MARK_COLOUR)
            self.m_axis.draw(GL.GL_LINES)
            GL.glEnable(GL.GL_DEPTH_TEST)

    def draw_plate(self, prog, mvp, alpha: float = 1.0) -> None:
        if self.rect is not None and self.rect[4] < 0:
            return  # CAM surface is Z0, not an opaque plate hiding the part below it
        GL.glUseProgram(prog)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(prog, "uMVP"), 1, GL.GL_TRUE, mvp)
        ucol = GL.glGetUniformLocation(prog, "uColor")
        if alpha < 1.0:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDepthMask(GL.GL_FALSE)
        GL.glEnable(GL.GL_POLYGON_OFFSET_FILL)
        GL.glPolygonOffset(1.0, 1.0)
        GL.glUniform4f(ucol, 0.19, 0.20, 0.23, alpha)
        self.m_plate.draw(GL.GL_TRIANGLE_FAN)
        GL.glDisable(GL.GL_POLYGON_OFFSET_FILL)
        GL.glDepthMask(GL.GL_TRUE)
        GL.glDisable(GL.GL_BLEND)

    def draw_lines(self, prog, mvp, grid: bool = True) -> None:
        GL.glUseProgram(prog)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(prog, "uMVP"), 1, GL.GL_TRUE, mvp)
        ucol = GL.glGetUniformLocation(prog, "uColor")
        if grid:
            GL.glUniform4f(ucol, 0.29, 0.30, 0.34, 1.0)
            self.m_grid.draw(GL.GL_LINES)
        GL.glUniform4f(ucol, 0.55, 0.57, 0.62, 1.0)
        self.m_outline.draw(GL.GL_LINE_LOOP)
        GL.glUniform4f(ucol, 0.33, 0.35, 0.40, 1.0)
        self.m_volume.draw(GL.GL_LINES)
