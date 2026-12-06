"""OperationRun — one enabled operation with its resolved tool, depths and cutting data."""

from __future__ import annotations
from dataclasses import dataclass
from gcodeproducer.core.cam.layer_plan import LayerPlan
from gcodeproducer.core.jobs.layer import Layer


@dataclass
class OperationRun:
    """One enabled operation being planned, with its resolved tool, depths and cutting data."""

    op: object
    tool: object
    group: int
    index: int
    cutting: object
    start: float
    end: float
    step: float
    count: int
    direction: str

    @property
    def diameter(self):
        return float(self.tool.get("diameter", 0))

    @property
    def radius(self):
        return self.diameter / 2

    def depth(self, i):
        return max(self.end, self.start - (i + 1) * self.step)

    def add_layer(self, planning, planned, z, height, area):
        """Append one depth/area pass of this operation to the job's layers."""

        layer = Layer(len(planning.layers), z, height, paths=planned)
        layer.plan = LayerPlan(self.tool.id, self.group, (self.group, self.index), self.op, self.cutting, area)
        planning.layers.append(layer)
        return layer
