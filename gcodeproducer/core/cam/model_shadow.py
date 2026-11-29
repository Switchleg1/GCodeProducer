"""ModelShadow — XY footprint of all model material above a Z level (3-axis reachability)."""

from __future__ import annotations
import math
import numpy as np
from shapely import BufferJoinStyle, area, coverage_union_all, is_valid, polygons
from shapely.errors import GEOSException
from shapely.geometry import Polygon
from shapely.ops import unary_union
from .cam_constants import SHADOW_COVERAGE_AREA, SHADOW_COVERAGE_LEAST, SHADOW_SEAL, SURFACE_TOLERANCE


def clip_band(triangle, low, high):
    """XY polygon of the part of a 3D triangle with low <= Z <= high, or None."""
    points = [np.asarray(p, float) for p in triangle]
    for sign, limit in ((1.0, low), (-1.0, -high)):
        if not math.isfinite(limit):
            continue
        clipped = []
        for a, b in zip(points, points[1:] + points[:1]):
            da, db = sign * a[2] - limit, sign * b[2] - limit
            if da >= 0:
                clipped.append(a)
            if (da > 0 > db) or (da < 0 < db):
                clipped.append(a + (b - a) * (da / (da - db)))
        points = clipped
        if len(points) < 3:
            return None
    polygon = Polygon([p[:2] for p in points])
    return polygon if polygon.is_valid and polygon.area > 1e-12 else None


class ModelShadow:
    """A vertical cutter at level Z cannot enter the projection of material above Z.

    For a closed solid that projection equals the projection of its upward-facing
    surface above Z, so undercuts/overhangs are covered without sampling slices.

    Every level asked for is kept. A new level starts from the nearest kept
    level above it and adds only the band between the two, so asking for
    levels in any order (a depth, then the depth above it again, as following
    the surface does) never builds a footprint twice.
    """

    def __init__(self, mesh):
        triangles = np.asarray(mesh.vertices, float)[np.asarray(mesh.triangles)]
        normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
        length = np.linalg.norm(normal, axis=1)
        self.triangles = triangles[normal[:, 2] > 1e-7 * np.maximum(length, 1e-30)]
        self.low = self.triangles[:, :, 2].min(axis=1) if len(self.triangles) else np.empty(0)
        self.high = self.triangles[:, :, 2].max(axis=1) if len(self.triangles) else np.empty(0)
        self._levels = {}  # level: (footprint, sealed footprint)

    def band(self, low, high):
        """XY footprint of the upward-facing surface between two heights (``high`` may be infinite)."""
        chosen = (self.high > low) & (self.low < high)
        whole = chosen & (self.low >= low) & (self.high <= high)
        # A triangle wholly inside the band is its own projection; only those crossing an end are cut.
        pieces = polygons(self.triangles[whole][:, [0, 1, 2, 0], :2])
        sizes = area(pieces)
        keep = is_valid(pieces) & (sizes > 1e-12)
        pieces, total = pieces[keep], float(sizes[keep].sum())
        if len(pieces) > SHADOW_COVERAGE_LEAST:
            # Neighbouring triangles of a surface share whole edges, and where the surface does not fold
            # over itself they do not overlap: then merging them along shared edges is their union, at a
            # tenth of the cost. Overlaps would make the merged area fall short of the sum, so it is checked.
            try:
                merged = coverage_union_all(pieces)
            except GEOSException:  # triangles that cross each other: not a surface that can be merged this way
                merged = None
            if merged is not None and abs(merged.area - total) <= SHADOW_COVERAGE_AREA * total and merged.is_valid:
                pieces = np.array([merged], dtype=object)
        pieces = pieces.tolist()
        for triangle in self.triangles[chosen & ~whole]:
            piece = clip_band(triangle, low, high)
            if piece is not None:
                pieces.append(piece)
        return pieces

    def at(self, z):
        """Footprint of material more than the surface tolerance above ``z``."""
        level = float(z) + SURFACE_TOLERANCE
        if not math.isfinite(level):
            raise ValueError("Model shadow level must be finite")
        key = round(level, 9)
        if key not in self._levels:
            above = min((k for k in self._levels if k > key), default=None)
            raw = Polygon() if above is None else self._levels[above][0]
            pieces = self.band(level, math.inf if above is None else above)
            if pieces:
                raw = unary_union(pieces if raw.is_empty else [raw, *pieces])
            sealed = raw if raw.is_empty else raw.buffer(SHADOW_SEAL, join_style=BufferJoinStyle.mitre)
            self._levels[key] = raw, sealed
        return self._levels[key][1]
