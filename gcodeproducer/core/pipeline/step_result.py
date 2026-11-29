"""StepResult — pipeline subsystem."""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class StepResult:
    """What one stage reported: a summary line and how long it took (or that it was skipped)."""

    stage: str
    summary: str
    seconds: float
    skipped: bool = False
