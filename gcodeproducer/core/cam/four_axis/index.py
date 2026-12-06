"""RotaryIndex — 4-axis work with the stock held at one angle: the part as it then lies on the machine.

A 4-axis Pocket turns the stock to one angle (A or B) and holds it there while
X, Y and Z move, as three-axis work does. At that angle the model, the
turning stock and the program share one frame: program coordinates. The
model is the placed model turned by the angle about the axis
(:meth:`RotaryAxis.on_part` the other way); the material is what the earlier
operations left of the turning stock, seen from above (each place of the
plane gets the highest the turning stock reaches over it). The three-axis
planner plans in that frame as it would on a block whose top is the highest
material there is.

**The angle.** With the angle taken from a picked face, the stock turns so
that the face's normal points straight up: its direction round the axis is
the angle (as :meth:`RotaryAxis.polar` measures it). A face along the axis
(its normal across it) can be turned to face up exactly; a face with its
normal partly along the axis is turned as near up as it can be.
"""

from __future__ import annotations

import copy
import math

import numpy as np

from gcodeproducer.core.cam.tabs import resolve_tabs
from gcodeproducer.core.geometry.mesh import Mesh


class RotaryIndex:
    """The part, the setup and the material at one held angle of 4-axis work (see the module)."""

    def __init__(self, job, axis, degrees, turning):
        """``turning``: the turning stock as the operations so far left it (RotaryStock)."""
        self.job, self.axis, self.degrees, self.turning = job, axis, float(degrees), turning
        # The holding tabs' rods: round on the axis, so their boxes are the same at every angle. The Pocket keeps
        # out of them below their tops as a three-axis Pocket keeps out of a tab.
        self.rods = resolve_tabs(job.mesh, job.cam_setup)
        mesh = job.mesh
        self.mesh = Mesh(axis.on_part(np.asarray(mesh.vertices, float), -self.degrees), mesh.triangles)
        self.top_view = self._top_view()
        self.stock = self._stock()
        setup = copy.copy(job.cam_setup)
        setup.stock, setup.rotary, setup.tabs, setup.reference_shapes = self.stock, "", [], []
        view = copy.copy(job)
        view.mesh, view.cam_setup = self.mesh, setup
        view.held_axis = axis  # (Safe and Clearance Z are the turning stock's: see work_datum)
        self.view = view  # the job as three-axis work at this angle (its warnings are the job's own)
        self._material = None

    @staticmethod
    def face_angle(job, axis, triangles):
        """Degrees to turn the stock to so that the picked faces (triangle indices) face straight up: their
        area-weighted normal's direction round the axis."""
        vertices = np.asarray(job.mesh.vertices, float)
        corners = vertices[np.asarray(job.mesh.triangles)[np.asarray(list(triangles), np.int64)]]
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]).sum(axis=0)
        side, up = normal[axis.side], normal[2]
        if math.hypot(side, up) < 1e-9 * max(float(np.linalg.norm(normal)), 1e-12):
            raise ValueError("The picked face looks along the turning axis: no angle turns it to face up")
        return math.degrees(math.atan2(axis.sign * side, up)) % 360.0

    def _top_view(self):
        """The highest the turning stock reaches over each place of the plane at this angle: (along places,
        across places, heights above the axis (nan: none)) on the turning stock's rows and a matching spacing
        across."""
        grid, axis = self.turning.grid, self.axis
        along = grid.positions()
        angles = np.arange(grid.columns) * grid.turn - math.radians(self.degrees)
        radius = np.asarray(grid.radius, float)
        across = axis.sign * radius * np.sin(angles)[None, :]  # (rows, columns), from the axis
        up = radius * np.cos(angles)[None, :]
        step = grid.step
        reach = float(np.nanmax(radius)) if radius.size else 0.0
        count = max(1, int(math.ceil(2 * reach / step)))
        places = -reach + (np.arange(count) + 0.5) * (2 * reach / count)
        cell = np.clip(((across + reach) / (2 * reach / count)).astype(np.int64), 0, count - 1)
        heights = np.full((len(along), count), -np.inf)
        rows = np.broadcast_to(np.arange(len(along))[:, None], cell.shape)
        np.maximum.at(heights, (rows.ravel(), cell.ravel()), up.ravel())
        return along, places, heights

    def _stock(self):
        """A block round the material at this angle: along the axis the stock's length, across and below it the
        swing, its top the highest material there is."""
        axis = self.axis
        _, _, heights = self.top_view
        top = axis.centre[1] + float(heights[np.isfinite(heights)].max())
        low = [0.0, 0.0]
        size = [0.0, 0.0]
        low[axis.along], size[axis.along] = axis.low, axis.high - axis.low
        low[axis.side], size[axis.side] = axis.centre[0] - axis.swing, 2 * axis.swing
        bottom = axis.centre[1] - axis.swing
        stock = copy.copy(self.job.cam_setup.stock)
        stock.shape = "block"
        stock.x, stock.y, stock.width, stock.depth = low[0], low[1], size[0], size[1]
        stock.top, stock.height = top, top - bottom
        return stock

    def material(self, model_class, log=None):
        """The planner's material at this angle (``model_class``: MaterialModel), made once: its height field
        the turning stock seen from above."""
        if self._material is None:
            self._material = model_class(self.view, self.stock, log=log)
            self.fill(self._material.height)
        return self._material

    def fill(self, height):
        """Set a height field (HeightStock, in this frame) to the material seen from above."""
        if height is None:
            return
        height.tabs = list(self.rods)  # (links and entries go over them)
        axis = self.axis
        along, places, heights = self.top_view
        x = np.asarray(height.x, float)
        y = np.asarray(height.y, float)
        lengthwise, across = (x, y) if axis.along == 0 else (y, x)
        row = np.clip(np.rint(np.interp(lengthwise, along, np.arange(len(along)))).astype(np.int64), 0, len(along) - 1)
        offset = across - axis.centre[0]
        cell = np.clip(np.rint(np.interp(offset, places, np.arange(len(places)))).astype(np.int64), 0, len(places) - 1)
        outside = (offset < places[0]) | (offset > places[-1])
        if axis.along == 0:
            view = heights[row[None, :], cell[:, None]]  # (ny, nx): y across, x along
            view[outside[:, None].repeat(len(x), axis=1)] = -np.inf
        else:
            view = heights[row[:, None], cell[None, :]]  # (ny, nx): y along, x across
            view[outside[None, :].repeat(len(y), axis=0)] = -np.inf
        top = np.where(np.isfinite(view), axis.centre[1] + view, height.bottom)
        height.heights[:] = np.minimum(top, height.heights).astype(np.float32)
