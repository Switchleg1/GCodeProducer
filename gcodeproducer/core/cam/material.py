"""Persistent 2.5D material state: exact planar sweeps for planning, a height
field for progress display and motion checks. Neither models fixtures/holders.
"""

from gcodeproducer.core.cam.height_stock import HeightStock
from gcodeproducer.core.settings.preferences import pref
from gcodeproducer.core.cam.tabs import resolve_tabs
from gcodeproducer.core.gcode.simulation import simulate
from .material_simulation import MaterialSimulation


def height_stock_for(job, stock):
    """A fresh height-field model of the job's blank at the configured resolution, with its holding tabs."""

    state = HeightStock(stock, pref(job, "stock_resolution"), pref(job, "stock_max_cells"))
    if job.cam_setup is not None and job.cam_setup.tabs:
        state.tabs = resolve_tabs(job.mesh, job.cam_setup)
    return state


def simulate_material(job, program, log=None, *, sim=None):
    """Execute emitted moves in order, preserving material across all operations: (warnings, outputs)."""
    stock = getattr(job.cam_setup, "stock", None)
    if stock is None or not stock.allocated:
        return [], []
    state = height_stock_for(job, stock)
    return MaterialSimulation(job, program, state, simulate(program) if sim is None else sim).run(log)
