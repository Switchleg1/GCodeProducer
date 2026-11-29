"""One planned move of a wavefront pocket."""

from typing import NamedTuple


class Stroke(NamedTuple):
    """One planned move of a wavefront pocket: its kind, points, the stepover it took and its peak contact."""

    kind: str  # 'spiral', 'front', 'corner' or wall 'profile' cut, or a stay-down 'link' through cleared area
    points: list
    stepover_mm: float
    peak_deg: float
