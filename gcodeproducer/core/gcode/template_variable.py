"""Var — gcode subsystem."""

from __future__ import annotations
from dataclasses import dataclass
from gcodeproducer.core.workflows.workflows_constants import FDM, CAM


@dataclass(frozen=True)
class Var:
    """A variable a G-code template may use: name, category, description, an example value and the workflows it exists
    in.
    """

    name: str
    category: str
    description: str
    example: object
    workflows: tuple = (FDM, CAM)
