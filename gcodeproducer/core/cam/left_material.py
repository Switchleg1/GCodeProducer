"""LeftMaterial — what the operations planned so far leave of the blank, for an operation that follows them.

A Contour after other operations (a finishing cutter after roughing) takes
its depth of cut off what they left, not off the top of the blank again. The
passes planned so far are cut into a height field of the blank, on the safe
side: never less material than there is.

- A flat cutter is taken narrower by three quarters of a cell (a cell is cut
  when its middle is inside the cutter).
- A ball nose is taken as a flat cutter of that width at the height of its
  equator: it removes less than the ball.
- A cutter of another shape (V-bit, chamfer) is taken to have removed nothing.
- Leads, links and plunges are not planned yet and are left out: they only
  remove more.

:meth:`rest` gives, on that field, how low the tip of a cutter can come before
it meets the material: the highest material anywhere under it. A ball nose is
taken as flat there too, as the checks of the finished program take it
(material.py): on a slope that is more material than the ball meets, never
less.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.settings.preferences import pref

from .cam_constants import LEFT_CELLS_PER_RADIUS, LEFT_NARROWER
from .height_stock import HeightStock


class LeftMaterial:
    """The blank as the passes planned so far leave it, never less than there is (see the module)."""

    def __init__(self, job, stock, tabs=()):
        self.job, self.stock, self.tabs = job, stock, list(tabs)
        self.field = None
        self.done = 0  # layers cut into the field so far
        self._rest = {}

    def update(self, layers, radius):
        """Cut the layers not yet cut into the field (made on first use, fine enough for a cutter of ``radius``)."""
        if self.field is None:
            job = self.job
            wanted = max(float(pref(job, "stock_resolution")), float(radius) / LEFT_CELLS_PER_RADIUS)
            self.field = HeightStock(self.stock, wanted, int(pref(job, "stock_max_cells")))
            self.field.tabs = self.tabs
        if self.done >= len(layers):
            return self
        tools = {tool.id: tool for tool in self.job.tools}
        narrower = LEFT_NARROWER * self.field.resolution
        for layer in layers[self.done :]:
            tool = tools.get(layer.plan.tool_id if layer.plan else None)
            if tool is None:
                continue
            kind = tool.get("type", "endmill")
            cutter = float(tool.get("diameter", 0)) / 2
            if kind not in ("endmill", "ballnose", "drill") or cutter - narrower <= 0:
                continue  # a shape not modelled: taken to have removed nothing
            raise_by = cutter if kind == "ballnose" else 0.0
            for path in layer.paths:
                points = np.asarray(path.points, float)
                if points.ndim != 2 or not len(points):
                    continue
                if points.shape[1] == 2:
                    points = np.column_stack([points, np.full(len(points), float(layer.z))])
                points = points[:, :3] + [0.0, 0.0, raise_by]
                if path.closed and len(points) > 1:
                    points = np.vstack([points, points[:1]])
                if len(points) == 1:
                    points = np.vstack([points, points])
                for a, b in zip(points, points[1:]):
                    self.field.cut(a, b, cutter - narrower)
        self.done = len(layers)
        self._rest.clear()
        return self

    def rest(self, radius):
        """A lookup ``xy (N, 2) -> Z``: how low the tip of a cutter of ``radius`` can come over each point before
        it meets the material left. Outside the blank: its underside."""
        key = round(float(radius), 6)
        if key not in self._rest:
            self._rest[key] = self._dilated(float(radius))
        grid, field = self._rest[key], self.field
        x0, y0 = float(field.x[0]), float(field.y[0])
        reach = (grid.shape[0] - field.ny) // 2

        def lookup(xy):
            xy = np.asarray(xy, float)
            column = np.rint((xy[:, 0] - x0) / field.dx).astype(np.int64)
            row = np.rint((xy[:, 1] - y0) / field.dy).astype(np.int64)
            inside = (column >= -reach) & (column < field.nx + reach) & (row >= -reach) & (row < field.ny + reach)
            out = np.full(len(xy), float(field.bottom))
            out[inside] = grid[row[inside] + reach, column[inside] + reach]
            return out

        return lookup

    def _dilated(self, radius):
        """The tip's resting height over every cell (and a cutter's reach beyond the blank): the highest cell
        under the cutter, a cell and a half further out than its radius (cells are read at their middles, and
        the lookup takes the nearest)."""
        field = self.field
        cell = max(field.dx, field.dy)
        wide = radius + 1.5 * cell
        reach = int(math.ceil(wide / min(field.dx, field.dy)))
        bottom = np.float32(field.bottom)
        padded = np.full((field.ny + 4 * reach, field.nx + 4 * reach), bottom, np.float32)
        padded[2 * reach : 2 * reach + field.ny, 2 * reach : 2 * reach + field.nx] = field.heights
        rows, columns = field.ny + 2 * reach, field.nx + 2 * reach
        out = np.full((rows, columns), bottom, np.float32)
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                if math.hypot(dx * field.dx, dy * field.dy) > wide:
                    continue
                shifted = padded[reach + dy : reach + dy + rows, reach + dx : reach + dx + columns]
                np.maximum(out, shifted, out=out)
        return np.maximum(out, bottom)
