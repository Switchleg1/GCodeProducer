"""Shared jobs constants and declarative tables."""

from __future__ import annotations

# The height (mm) given to the work volume of a machine without a Z axis (a laser with work Z 0): no height to
# speak of, but below Z0 like any CAM work, so that the views draw no plate over it. A volume no higher than this
# limits X and Y only.
FLAT_VOLUME = 1e-6
