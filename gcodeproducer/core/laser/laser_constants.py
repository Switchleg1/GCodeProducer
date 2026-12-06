"""Shared laser constants and declarative tables."""

from __future__ import annotations

import gcodeproducer.core.workflows as wf

LASER_TOOL_ID = "laser"  # the id of the beam as the tool of a laser setup's operations

LASER_PROFILE_SPECS = (
    {
        "kind": "machine",
        "name": "Generic 400 Laser",
        "workflow": wf.LASER,
        "values": {"work_x": 400, "work_y": 400, "work_z": 0, "rapid_xy": 6000, "max_feed": 6000},
    },
    {
        "kind": "machine",
        "name": "Generic 400 Laser with Z and rotary",
        "workflow": wf.LASER,
        "values": {"work_x": 400, "work_y": 400, "work_z": 50, "rapid_xy": 6000, "max_feed": 6000},
    },
)

LASER_POWER_STEPS = 255  # a Contour's power is written in this many steps of the power asked for (as an image has)
LASER_LEAST_POWER = 0.004  # share of the power asked for below which a Contour move counts as off (1 of 255)
# The points of a laser Contour's spiral are at least this far apart along it (mm: within 0.03 mm of the true
# spiral a millimetre from its centre, less further out), so that a fine line distance does not make it too many.
LASER_SPIRAL_STEP = 0.5

# The material shown for laser work (LaserMaterial): a burning move is drawn at least this share of a cell of
# the material grid wide, as a radius (share: 0.75 always covers a cell's middle); the material after each
# operation is worked out up to this many burning moves (count: about 20 s of replay).
LASER_SHOWN_CELLS = 0.75
LASER_MATERIAL_MOVES = 600_000

# The CAM Contour patterns a laser Contour lays out flat: strategy -> the function of core.cam.surface_paths that
# makes it (lines along X or Y are the laser Contour's own).
LASER_PATTERNS = {"spiral": "surface_spiral", "wall_parallel": "surface_contours"}
