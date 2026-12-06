"""LayerPlan — what a CAM layer is a pass of: the tool, the operation, its cutting data, and the part of each kind
of work that planned it (4-axis turning or held angle, a laser pass)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class LayerPlan:
    """What one CAM layer (``Layer.plan``) is a pass of, declared for the motion planner and the program writers.

    Every CAM layer has the first five; one kind of work's part is set by the planner of that kind of work.
    """

    tool_id: str  # the tool profile's id
    group: int  # the tool change (group) the operation belongs to
    key: tuple  # (group, index of the operation in it)
    operation: Any  # the Operation
    cutting: Any = None  # its resolved CuttingData
    area: int = 0  # which area of the operation the pass works (area order)
    rotary: Any = None  # 4-axis Contour: the RotaryAxis the stock turns about under the cutter
    rotary_lift: float | None = None  # and the height its lines are joined at above all material (None: Safe Z)
    held: Any = None  # 4-axis Pocket: the RotaryIndex the stock is held at
    laser: Any = None  # laser work: the LaserPass of this layer

    @property
    def name(self):
        """The operation's name."""
        return self.operation.name
