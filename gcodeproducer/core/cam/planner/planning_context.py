"""PlanningContext — services the planner offers to operation generators.

Operations ask the context for current material, the model shadow, holding
tabs, stock limits, warnings and logging instead of reaching into the job.
"""

from __future__ import annotations
from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_STOCK_CELLS
from gcodeproducer.core.cam.left_material import LeftMaterial
from gcodeproducer.core.cam.four_axis.stock import RotaryStock
from gcodeproducer.core.settings.preferences import pref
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

    def turning_stock(self, axis):
        """4-axis work: the turning stock as the operations so far left it (RotaryStock about ``axis``: never less
        stock than there is, to half a cell; made as placed if none has cut it yet). Three-axis work asks
        ``left``."""
        if self.rotary_stock is None:
            cells = min(int(pref(self.job, "stock_max_cells")), ROTARY_STOCK_CELLS)
            self.rotary_stock = RotaryStock(axis, float(pref(self.job, "stock_resolution")), cells)
        return self.rotary_stock

    def more_after(self, place):
        """Whether an enabled operation comes after the one at ``place`` (its group and index): it then starts
        from what this one leaves."""
        group, index = place
        groups = self.setup.groups
        later = list(groups[group].operations[index + 1 :])
        later += [op for later_group in groups[group + 1 :] for op in later_group.operations]
        return any(op.enabled for op in later)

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
