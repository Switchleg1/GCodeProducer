"""LevelSummary — the few figures of a planned Adaptive depth that the application reports."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LevelSummary:
    """Picklable: it comes back from the worker process that planned the depth."""

    left_mm2: float  # reachable stock left standing
    wall_mm2: float  # crescents left along the walls by design
    stop: str  # see ClearingReport.stop
    fronts: int
    corner_moves: int
    width_limit: float  # share of the cutter diameter
    seconds: float
