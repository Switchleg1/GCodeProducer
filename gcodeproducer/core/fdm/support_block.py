"""SupportBlock — fdm subsystem."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from gcodeproducer.core.fdm.fdm_constants import BLOCK_ON_BED
from gcodeproducer.core.jobs.model_frame import ModelFrame


@dataclass
class SupportBlock:
    """An axis-aligned support volume in world (bed) coordinates, mm, that stays with its model.

    The six numbers are the box as it stands now. ``anchor`` remembers the
    box as it was last set (drawn, dragged, typed or generated) and where the
    model was then (18 numbers: that box, then its ModelFrame); ``follow``
    takes the box from there to wherever the model is now. So turning the
    model and turning it back gives the same box again, however many steps
    lie between. Any edit of the box forgets the anchor: the box as edited
    is then the new starting point.
    """

    x0: float
    y0: float
    z0: float
    x1: float
    y1: float
    z1: float
    anchor: list | None = None

    def __post_init__(self):
        self.normalize()

    def normalize(self) -> SupportBlock:
        self.x0, self.x1 = sorted((float(self.x0), float(self.x1)))
        self.y0, self.y1 = sorted((float(self.y0), float(self.y1)))
        self.z0, self.z1 = sorted((float(self.z0), float(self.z1)))
        self.z0 = max(0.0, self.z0)
        return self

    # centre / size view used by the GUI
    @property
    def center(self):
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    @property
    def size(self):
        return (self.x1 - self.x0, self.y1 - self.y0, self.z1 - self.z0)

    def follow(self, before: ModelFrame, now: ModelFrame) -> None:
        """Move, turn and scale the box with its model: from where the model was to where it is ``now``.

        ``before`` is where the model was when the box was last edited, used
        if the box has no anchor yet. The box stays axis-aligned: it becomes
        the box round its eight corners carried along with the model, so
        after a turn that is not a right angle it is larger than the volume
        it marks (support is still only made under the model inside it). A
        box that stood on the bed keeps standing on it.
        """
        if self.anchor is None:
            self.anchor = [self.x0, self.y0, self.z0, self.x1, self.y1, self.z1, *before.numbers()]
        x0, y0, z0, x1, y1, z1 = self.anchor[:6]
        corners = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
        moved = now.to_world(ModelFrame.from_numbers(self.anchor[6:]).to_model(corners))
        lo, hi = moved.min(axis=0), moved.max(axis=0)
        self.x0, self.y0, self.x1, self.y1 = float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])
        self.z0 = 0.0 if z0 <= BLOCK_ON_BED else max(0.0, float(lo[2]))
        self.z1 = max(self.z0 + 0.1, float(hi[2]))

    def edited(self) -> None:
        """The box was changed by hand: it is the new starting point for following the model."""
        self.anchor = None

    def set_geometry(self, cx, cy, z0, w, d, h) -> None:
        self.anchor = None
        w, d, h = max(0.1, w), max(0.1, d), max(0.1, h)
        self.x0, self.x1 = cx - w / 2, cx + w / 2
        self.y0, self.y1 = cy - d / 2, cy + d / 2
        self.z0, self.z1 = max(0.0, z0), max(0.0, z0) + h

    def translate(self, dx=0.0, dy=0.0, dz=0.0) -> None:
        self.anchor = None
        self.x0 += dx
        self.x1 += dx
        self.y0 += dy
        self.y1 += dy
        self.z0 = max(0.0, self.z0 + dz)
        self.z1 = max(self.z0 + 0.1, self.z1 + dz)

    def to_dict(self) -> dict:
        box = {k: round(getattr(self, k), 4) for k in ("x0", "y0", "z0", "x1", "y1", "z1")}
        return box if self.anchor is None else {**box, "anchor": [float(v) for v in self.anchor]}

    @classmethod
    def from_dict(cls, d: dict) -> SupportBlock:
        anchor = d.get("anchor")
        if anchor is not None and len(anchor) != 18:
            raise ValueError("A support block's anchor is 18 numbers")
        return cls(*(float(d[k]) for k in ("x0", "y0", "z0", "x1", "y1", "z1")), anchor)
