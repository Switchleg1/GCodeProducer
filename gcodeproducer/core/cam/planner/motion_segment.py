"""MotionSegment — one planned step of the CAM program.

Motion segments carry the phase, XYZ, engagement and rate; ``comment`` and
``command`` segments carry the non-motion lines (layer/operation markers,
spindle and tool changes) so the planner fully determines the program and the
G-code writer only serializes it.
"""

from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from gcodeproducer.core.jobs.cut_condition import CutCondition
from .planner_constants import NON_MOTION


@dataclass
class MotionSegment:
    """One planned step of the CAM program: a move with its phase, feed and engagement, or a command or comment."""

    phase: str  # see planner_constants.PHASES (+ "comment" / "command")
    start: np.ndarray | None  # XYZ before the move (None for non-motion)
    end: np.ndarray | None  # XYZ after the move
    condition: CutCondition | None  # measured / planned engagement (None = unknown)
    rate: float | None  # mm/min; None for Z rapids and non-motion
    feature: str  # Preview feature
    comment: str | None = None
    layer: int = 0  # job layer index (Preview layer)
    op: str | None = None  # operation label "group.index name"
    words: str | None = None  # comment text / command words for non-motion segments
    force_feed: bool = False  # always state F (first cut after an entry, links)
    payload: object = None  # split: (previous tool, cutting data, next tool, cutting data)
    turn: tuple | None = None  # 4-axis: (axis word, degrees before, degrees after) of the turning axis

    @property
    def motion(self):

        return self.phase not in NON_MOTION

    @property
    def note(self):
        c = self.condition
        if c is None:
            return None
        return f"{c.regime} {c.engagement * 100:.2f}% engagement; {c.hand}"
