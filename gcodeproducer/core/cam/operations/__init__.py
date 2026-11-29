"""Operation generators: one module per kind of geometry, called by the CAM planner."""

from __future__ import annotations
import importlib
from .operations_constants import GENERATORS, SURFACE_POCKET


def generator_for(op):
    """The generator instance responsible for an Operation.

    A Pocket limited by the model surface has a generator of its own: its
    area changes with depth, which the planar generator's one set of paths
    repeated at every depth cannot express.
    """
    if op.kind not in GENERATORS:
        raise ValueError(f"Unknown CAM operation kind '{op.kind}'")
    module, name = SURFACE_POCKET if op.kind == "pocket" and op.limit_by_model else GENERATORS[op.kind]
    return getattr(importlib.import_module(f"{__name__}.{module}"), name)()


__all__ = [
    "GENERATORS",
    "SURFACE_POCKET",
    "importlib",
]
