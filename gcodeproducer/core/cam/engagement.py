"""2D in-operation removal/engagement estimate, not a 3D machining simulation.

Choose clearing hand from the material remaining on each side, not from the
final wall or a first full-width slot. Tool sweeps are subtracted after each
path/link. The caller supplies depth-aware removal history from earlier
operations; identical planar states may reuse plans. Flute shape, tooth-level
axial engagement, holders and fixtures are not modelled.
"""

from __future__ import annotations

import numpy as np

from gcodeproducer.core.cam.engagement_pass import EngagementPass


def over_limit(paths, limit):
    """(widest engagement, mm of feed wider than ``limit``, mm of feed in material) of measured paths.

    For paths plan_engagement has been through: their cut conditions hold the
    width the shared contact measurement gave each segment.
    """
    widest = over = cutting = 0.0
    for path in paths:
        points = np.asarray(path.points, float)[:, :2]
        if path.closed:
            points = np.vstack((points, points[:1]))
        for condition, length in zip(path.moves.conditions, np.linalg.norm(np.diff(points, axis=0), axis=1)):
            widest = max(widest, condition.engagement)
            cutting += float(length) if condition.engagement > 1e-6 else 0.0
            over += float(length) if condition.engagement > limit + 1e-9 else 0.0
    return widest, over, cutting


def plan_engagement(paths, job, operation, tool, log=None, initial_material=None, floor=None, skin=0.0):
    """Orient/annotate operation paths using incremental planar material removal.

    Measurement is the material model's planar sampler; classification is the
    shared :class:`EngagementModel` used by every operation and the XYZ sampler.

    floor: the depth of this pass. A path that follows the surface clears the
    plane only along its stretches at that depth; given it, those stretches are
    taken out of the material the later paths are measured against (without it
    such a path clears nothing there, and a flat pass beside it reads as a slot).

    skin: how far above the floor a stretch may ride and still count as having
    cleared it. A pass following a textured surface a few hundredths above the
    floor leaves a skin that thin; the flat pass beside it cuts its stepover
    and a film, not a slot.
    """
    return EngagementPass(job, operation, tool, log, floor, skin).run(paths, initial_material)
