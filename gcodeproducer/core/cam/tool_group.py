"""ToolGroup — cam subsystem."""

from __future__ import annotations
from dataclasses import dataclass, field
from gcodeproducer.core.cam.operation import Operation


@dataclass
class ToolGroup:
    """One tool change: a tool from the library and the operations it performs, in order."""

    tool_id: str
    operations: list[Operation] = field(default_factory=list)
