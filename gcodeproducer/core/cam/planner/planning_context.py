"""PlanningContext — services the planner offers to operation generators.

Operations ask the context for current material, the model shadow, holding
tabs, stock limits, warnings and logging instead of reaching into the job.
"""

from __future__ import annotations
from gcodeproducer.core.cam.left_material import LeftMaterial
from gcodeproducer.core.cam.model_shadow import ModelShadow


class PlanningContext:
    """What the planner offers an operation generator: the job, the material, the model's shadow, tabs, logging and
    warnings.
    """

    def __init__(self, job, ctx, topo, material, tabs, skip_air):
        self.job = job
        self.ctx = ctx
        self.setup = job.cam_setup
        self.topo = topo
        self.material = material  # MaterialModel (planar history used here)
        self.tabs = tabs  # resolved holding-tab bounds
        self.skip_air = skip_air
        self.layers = []
        self.debug_partial = False
        self.rotary_stock = None  # 4-axis work: the turning stock as the operations so far left it (RotaryStock)
        self._left = None
        self._shadow = None

    @property
    def shadow(self):
        """XY shadow of all model material above a level (built once, on demand)."""
        if self._shadow is None:
            self._shadow = ModelShadow(self.job.mesh)
        return self._shadow

    def left(self, radius):
        """What the passes planned so far leave of the blank (LeftMaterial), for a cutter of ``radius`` that
        follows them; None before any pass, or without allocated stock."""
        stock = self.setup.stock
        if not self.layers or stock is None or not stock.allocated:
            return None
        if self._left is None:
            self._left = LeftMaterial(self.job, stock, self.tabs)
        return self._left.update(self.layers, radius)

    def log(self, message):
        self.ctx.log(message)

    def warn(self, message, prefix):
        if message not in self.job.warnings:
            self.job.warnings.append(message)
            self.ctx.log(f"{prefix} WARNING: {message}")

    def mark_partial(self, message):
        self.debug_partial = True
        self.warn(message, "ADAPTIVE")

    def add_warnings(self, warnings):
        for warning in warnings:
            if warning not in self.job.warnings:
                self.job.warnings.append(warning)
