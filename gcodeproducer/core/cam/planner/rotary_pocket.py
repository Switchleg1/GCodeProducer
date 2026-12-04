"""RotaryPocket — a Pocket of 4-axis work: the stock turned to one angle and held, the Pocket planned as three-axis
work on the part as it then lies (RotaryIndex).

The angle is the picked face's (turned to face straight up) or the one entered.
The Pocket is planned exactly as a three-axis Pocket on a block whose top is
the highest material left there, with its height field the turning stock as
the operations before it left it, seen from above. Its passes are cut into the
turning stock for the operations after it. Holding tabs (rods on the axis) and
reference shapes are not used by it.
"""

from __future__ import annotations

import numpy as np

from gcodeproducer.core.cam.operations.rotary_contour_generator import RotaryContourGenerator
from gcodeproducer.core.cam.rotary_index import RotaryIndex
from gcodeproducer.core.cam.rotary_stock import RotaryStock
from gcodeproducer.core.cam.cam_constants import ROTARY_STOCK_CELLS
from gcodeproducer.core.cam.topology import cached_topology
from gcodeproducer.core.settings.preferences import pref

from .material_model import MaterialModel
from .planning_context import PlanningContext


class RotaryPocket:
    """Plans one Pocket of 4-axis work at a held angle (see the module)."""

    def __init__(self, planning, axis):
        self.planning, self.axis = planning, axis

    def angle(self, op):
        """Degrees to hold the stock at: turned so the picked faces face up, or as entered."""
        planning = self.planning
        if not op.index_to_face:
            return float(op.index_angle) % 360.0
        faces = [ref for ref in op.geometry if ref.kind == "face"]
        if not faces:
            raise ValueError(f"{op.name}: pick a face of the model to turn up, or enter the angle to hold")
        triangles = set()
        for ref in faces:
            triangles.update(planning.topo.face(ref.indices[0]))
        return RotaryIndex.face_angle(planning.job, self.axis, triangles)

    def turning(self):
        """The turning stock as the operations so far left it (made as placed if none has cut it yet)."""
        planning = self.planning
        if planning.rotary_stock is None:
            job = planning.job
            cells = min(int(pref(job, "stock_max_cells")), ROTARY_STOCK_CELLS)
            planning.rotary_stock = RotaryStock(self.axis, float(pref(job, "stock_resolution")), cells)
        return planning.rotary_stock

    def plan(self, run_operation, tool, place, op):
        """Plan ``op`` (the group and index of it: ``place``) at its angle with ``run_operation`` (the
        sequencer's three-axis planning of one operation), and add its layers to the job's."""
        planning, axis = self.planning, self.axis
        degrees = self.angle(op)
        index = RotaryIndex(planning.job, axis, degrees, self.turning())
        view = index.view
        material = MaterialModel(view, index.stock)
        index.fill(material.height)
        held = PlanningContext(view, planning.ctx, cached_topology(view.mesh, []), material, [], planning.skip_air)
        planning.log(
            f"  {op.name}: 4-axis Pocket with {axis.letter} held at {degrees:.3f} degrees"
            + (" (the picked face up)" if op.index_to_face else "")
            + f"; the material there tops out at Z{index.stock.top:.3f}"
        )
        run_operation(view, held, tool, place[0], place[1], op)
        for layer in held.layers:
            layer.index = len(planning.layers)
            layer.cam_index = index
            planning.layers.append(layer)
        planning.debug_partial = planning.debug_partial or held.debug_partial
        if held.layers and RotaryContourGenerator.more_after(place, planning):
            self.leave_stock(held.layers, tool, degrees)

    def leave_stock(self, layers, tool, degrees):
        """Cut the Pocket's passes into the turning stock the next operation starts from."""
        stock = self.turning()
        cutter = float(tool.get("diameter", 0)) / 2, tool.get("type", "endmill") == "ballnose"
        for layer in layers:
            for path in layer.paths:
                points = np.asarray(path.points, float)
                if points.ndim != 2 or len(points) < 2:
                    continue
                if points.shape[1] == 2:
                    points = np.column_stack([points, np.full(len(points), float(layer.z))])
                for k in range(1, len(points)):
                    stock.cut(points[k - 1], points[k], (degrees, degrees), cutter, k == len(points) - 1)
        stock.grid.changed()
