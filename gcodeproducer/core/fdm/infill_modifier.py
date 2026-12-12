"""InfillModifier — a volume of a model printed with its own infill density."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from shapely.geometry import Polygon

from gcodeproducer.core.fdm.fdm_constants import INFILL_MODIFIER_SEGMENTS, INFILL_MODIFIER_SHAPES, INFILL_MODIFIER_SOLID
from gcodeproducer.core.fdm.support_block import SupportBlock
from gcodeproducer.core.jobs.model_frame import ModelFrame


@dataclass
class InfillModifier:
    """A rectangle or circle drawn on the bed and raised to a height: inside it the model gets its own infill.

    ``density`` is a percentage: 100 fills the volume solid (solid infill
    lines, as a bottom surface), 0 leaves it empty (hollow, walls and the
    model's own top and bottom surfaces stay), anything between is sparse
    infill of the process's pattern at that density. Like a support block it
    belongs to the model, is kept in bed coordinates in ``box`` and follows
    the model when it is moved, turned or scaled. A circle is the ellipse
    inside the box, so it stays a circle until the model is turned by an
    angle that is not a right angle or scaled unevenly.
    """

    box: SupportBlock
    shape: str = "rectangle"
    density: float = INFILL_MODIFIER_SOLID
    name: str = ""

    def __post_init__(self):
        if self.shape not in {key for _, key in INFILL_MODIFIER_SHAPES}:
            raise ValueError(f"infill modifier shape '{self.shape}' is not rectangle or circle")
        self.density = min(INFILL_MODIFIER_SOLID, max(0.0, float(self.density)))

    @property
    def solid(self) -> bool:
        return self.density >= INFILL_MODIFIER_SOLID

    def at(self, z: float) -> bool:
        """Whether the volume reaches the height ``z`` (mm, bed coordinates)."""
        return self.box.z0 <= z <= self.box.z1

    def ring(self) -> np.ndarray:
        """The outline in X and Y as an (N, 2) ring, counter-clockwise, not closed."""
        b = self.box
        if self.shape == "rectangle":
            return np.array([[b.x0, b.y0], [b.x1, b.y0], [b.x1, b.y1], [b.x0, b.y1]], float)
        t = np.linspace(0.0, 2.0 * np.pi, INFILL_MODIFIER_SEGMENTS, endpoint=False)
        (cx, cy), (w, d, _) = b.center, b.size
        return np.column_stack((cx + w / 2 * np.cos(t), cy + d / 2 * np.sin(t)))

    def polygon(self) -> Polygon:
        return Polygon(self.ring())

    def edges(self) -> np.ndarray:
        """The volume as GL line pairs (M, 3): its bottom and top outlines and four sides."""
        ring = self.ring()
        nxt = np.roll(ring, -1, axis=0)
        out = []
        for z in (self.box.z0, self.box.z1):
            zs = np.full((len(ring), 1), z)
            out.append(np.stack((np.hstack((ring, zs)), np.hstack((nxt, zs))), axis=1).reshape(-1, 3))
        for k in np.linspace(0, len(ring), 4, endpoint=False).astype(int):
            x, y = ring[k]
            out.append(np.array([[x, y, self.box.z0], [x, y, self.box.z1]]))
        return np.vstack(out)

    def follow(self, before: ModelFrame, now: ModelFrame) -> None:
        """Move, turn and scale with the model (see :meth:`SupportBlock.follow`)."""
        self.box.follow(before, now)

    def summary(self) -> str:
        w, d, _ = self.box.size
        size = f"\u00d8{w:.3g}" if self.shape == "circle" and abs(w - d) < 1e-6 else f"{w:.3g} \u00d7 {d:.3g}"
        fill = "solid" if self.solid else "empty" if self.density <= 0 else f"{self.density:g} %"
        return f"{size} mm, Z {self.box.z0:.3g}\u2013{self.box.z1:.3g}: {fill}"

    def to_dict(self) -> dict:
        return {"box": self.box.to_dict(), "shape": self.shape, "density": self.density, "name": self.name}

    @classmethod
    def from_dict(cls, d: dict) -> InfillModifier:
        return cls(SupportBlock.from_dict(d["box"]), str(d["shape"]), float(d["density"]), str(d.get("name", "")))


def vertical_height(origin, direction, x: float, y: float) -> float | None:
    """The Z on the vertical line through (x, y) nearest to a view ray, or None when the ray is vertical."""
    o, d = np.asarray(origin, float), np.asarray(direction, float)
    # closest points of the lines o + s d and (x, y, 0) + t ez
    w = o - np.array([x, y, 0.0])
    b, dd = d[2], float(d @ d)
    denom = dd - b * b
    if denom < 1e-12:
        return None
    return float((dd * w[2] - b * float(d @ w)) / denom)  # t on the vertical line, which starts at Z0


def solid_cells(base, modifiers, z: float) -> np.ndarray:
    """The cells of the grid ``base`` (a RegionMask) inside a solid modifier that reaches ``z``."""
    rings = [m.ring() for m in modifiers if m.solid and m.at(z)]
    grid = np.zeros_like(base.grid)
    for ring in rings:  # one fill each: overlapping modifiers must not cancel (even-odd)
        grid |= base.like().fill([ring]).grid
    return grid


def layer_zones(modifiers, z: float) -> list:
    """(outline Polygon, density %) of every modifier that is not solid and reaches ``z``, in drawing order."""
    return [(m.polygon(), m.density) for m in modifiers if not m.solid and m.at(z)]


def fill_zones(region, zones, density: float) -> list:
    """``region`` split into (part, density as a share) for sparse infill: the process's density first.

    ``zones`` are :func:`layer_zones`; where they overlap the one drawn last
    decides. With no zones this is ``[(region, density)]``.
    """
    claimed = None
    parts = []
    for poly, percent in reversed(zones):
        part = region.intersection(poly)
        if claimed is not None:
            part = part.difference(claimed)
        claimed = poly if claimed is None else claimed.union(poly)
        parts.append((part, percent / 100.0))
    rest = region if claimed is None else region.difference(claimed)
    return [(rest, density), *parts]
