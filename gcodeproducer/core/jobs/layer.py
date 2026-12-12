"""Layer — jobs subsystem."""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

from gcodeproducer.core.fdm.model_start import ModelStart


@dataclass
class Layer:
    """One layer of a job: its height and the outlines and paths planned at it."""

    index: int
    z: float  # top Z of the layer
    height: float
    contours: list = field(default_factory=list)  # region still to fill (innermost walls after perimeters)
    outline: list = field(default_factory=list)  # original slice polygons (n,2) - never modified
    paths: list = field(default_factory=list)  # list[Path] in print order
    solid_mask: object = None  # geometry.RegionMask: cells filled solid (top/bottom)
    bridge_region: object = None  # FDM: area occupied by bridge beads
    support_region: Any = None  # FDM: where support is printed on this layer (core.fdm.SupportFootprint)
    plan: Any = None  # CAM: what the layer is a pass of (core.cam.layer_plan.LayerPlan)
    model_start: ModelStart | None = None  # FDM: only at an object boundary in Print by model
