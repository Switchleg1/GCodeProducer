"""HeightSampler — engagement on the height-field material at the moving tip (XYZ moves)."""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import CONTACT_FLOOR
from gcodeproducer.core.cam.cut_contact import grid_contact
from .engagement_sampler import EngagementSampler


class HeightSampler(EngagementSampler):
    """Measures moves against the height field: the shared contact measurement, on grid cells.

    Material counts where it stands above the tip at the moment the cutter
    reaches it, so a ramp is measured at its own height. Two things the edge
    of the cutter alone cannot see are added: a plunge (no travel in plan)
    is a full-width cut, and newly swept area outside the starting disc keeps
    a short move into stock the edge has stepped over from reading as light.
    A grid estimate, not tooth-level or swept-solid simulation.
    """

    def __init__(self, state):
        self.state = state  # HeightStock

    def measure_move(self, a, b, radius):
        state = self.state
        a, b = np.asarray(a, float), np.asarray(b, float)
        if radius <= 0 or not math.isfinite(radius):
            raise ValueError("3D engagement requires a positive tool radius")
        delta = b - a
        distance = float(np.linalg.norm(delta[:2]))
        lengths = np.array([distance])
        if not state.contact(a, b, radius):
            return np.zeros(1), np.zeros(1), np.zeros(1), lengths
        if distance < 1e-9:
            return np.array([radius]), np.array([radius]), np.ones(1), lengths

        def occupied(x, y, t):
            ix = np.floor((x - state.stock.x) / state.dx).astype(int)
            iy = np.floor((y - state.stock.y) / state.dy).astype(int)
            valid = (ix >= 0) & (ix < state.nx) & (iy >= 0) & (iy < state.ny)
            heights = state.heights[np.clip(iy, 0, state.ny - 1), np.clip(ix, 0, state.nx - 1)]
            return valid & (heights > a[2] + t * delta[2] + 1e-3) & (heights > state.bottom + 1e-3)

        left, right, engagement, _ = grid_contact(a, b, radius, occupied)
        patch = state._patch(a, b, radius)
        if patch is not None:
            region, swept_distance, tip = patch
            x = state.x[region[1]][None, :]
            y = state.y[region[0]][:, None]
            outside_start = (x - a[0]) ** 2 + (y - a[1]) ** 2 > radius * radius + 1e-9
            fresh = (
                (swept_distance <= radius * radius)
                & outside_start
                & (state.heights[region] > tip + 1e-3)
                & (state.heights[region] > state.bottom + 1e-3)
            )
            area_fraction = min(1.0, float(fresh.sum()) * state.dx * state.dy / (2 * radius * distance))
            if area_fraction > engagement:
                # More was swept than the edge met: spread it over the sides as the edge saw them.
                share = left / (left + right) if left + right > 1e-9 else 0.5
                engagement = area_fraction
                left, right = 2 * radius * engagement * share, 2 * radius * engagement * (1 - share)
        if engagement <= 1e-6:
            # Do not call a sub-cell grazing cap contact air.
            engagement = CONTACT_FLOOR
            left = right = engagement * radius
        return np.array([left]), np.array([right]), np.array([engagement]), lengths

    def remove_move(self, a, b, radius):
        self.state.cut(np.asarray(a, float), np.asarray(b, float), radius)
