"""CAM: the model-owned setup (stock, tabs, reference geometry, tool groups and operations) and its planning.

The package exports the data a setup is made of. Planning (`planning.generate`), picking and
topology are imported from their own modules, so that using a setup does not load the planner.
"""

from gcodeproducer.core.cam.cam_constants import KINDS
from gcodeproducer.core.cam.cam_setup import CAMSetup
from gcodeproducer.core.cam.depth import Depth
from gcodeproducer.core.cam.holding_tab import HoldingTab
from gcodeproducer.core.cam.operation import Operation
from gcodeproducer.core.cam.reference import Reference
from gcodeproducer.core.cam.reference_shape import ReferenceShape
from gcodeproducer.core.cam.stock import Stock
from gcodeproducer.core.cam.tool_group import ToolGroup

__all__ = ["CAMSetup", "Depth", "HoldingTab", "KINDS", "Operation", "Reference", "ReferenceShape", "Stock", "ToolGroup"]
