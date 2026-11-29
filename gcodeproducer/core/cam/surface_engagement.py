"""Compatibility exports for XYZ engagement.

Measurement: :class:`gcodeproducer.core.cam.planner.height_sampler.HeightSampler`.
Classification: :class:`gcodeproducer.core.cam.planner.engagement_model.EngagementModel`.
"""

import math
import numpy as np
from .cam_constants import SURFACE_MOVE_STEP_RADIUS
from .planner.height_sampler import HeightSampler
from .planner.engagement_model import EngagementModel


def condition(state, a, b, radius, operation, tool, machine):
    """The CutCondition of one XYZ move over the height-field material."""

    return EngagementModel(operation, tool, machine).condition(HeightSampler(state), a, b, radius)


def sample_step(radius, resolution, spacing=0.0):
    """Engagement sub-move length; ``spacing`` 0 = automatic (half the tool radius)."""
    return max(resolution, spacing if spacing > 0 else radius * SURFACE_MOVE_STEP_RADIUS)


def split_move(a, b, radius, resolution, spacing=0.0):
    """Bound the XY/Z span over which one cutting classification is applied."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    step = sample_step(radius, resolution, spacing)
    count = max(1, int(math.ceil(max(np.linalg.norm(b[:2] - a[:2]), abs(b[2] - a[2])) / step)))
    for i in range(1, count + 1):
        yield a + (b - a) * (i / count)
