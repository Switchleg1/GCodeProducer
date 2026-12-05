"""Shared laser constants and declarative tables."""

from __future__ import annotations

import gcodeproducer.core.workflows as wf
from gcodeproducer.core.parameters.param import Param

LASER_TOOL_ID = "laser"  # the id of the beam as the tool of a laser setup's operations

# The settings of a laser machine (the library's machine form for the Laser workflow).
MACHINE_LASER = [
    Param("work_x", "float", 400.0, unit="mm", group="Work area"),
    Param("work_y", "float", 400.0, unit="mm", group="Work area"),
    Param(
        "work_z",
        "float",
        0.0,
        unit="mm",
        group="Work area",
        help="Travel of the Z axis. 0 = the machine has no Z axis: Z is never written, and the beam is taken "
        "to widen with the depth of each pass by its focal angle.",
    ),
    Param("rapid_xy", "float", 6000.0, unit="mm/min", group="Speeds & feeds"),
    Param("rapid_z", "float", 600.0, unit="mm/min", group="Speeds & feeds"),
    Param(
        "max_feed",
        "float",
        6000.0,
        unit="mm/min",
        group="Speeds & feeds",
        help="No operation is fed faster than this. 0 = no limit.",
    ),
    Param(
        "rotary_max_rate",
        "float",
        7200.0,
        min=0,
        unit="deg/min",
        group="Rotary axis",
        label="Rotary max rate",
        help="Laser 4D: the fastest the rotary axis may turn. 0 = no limit.",
    ),
    Param(
        "rotary_feed",
        "choice",
        "combined",
        group="Rotary axis",
        choices=["combined", "linear"],
        label="Feed on turning moves",
        help="How the controller reads F on a move that turns the stock: over all axes together (a degree "
        "counting as a millimetre), or over XYZ alone.",
    ),
    Param(
        "air_assist",
        "bool",
        True,
        group="Air assist",
        label="Air assist fitted",
        help="Whether the machine has air assist an operation can switch on.",
    ),
    Param("air_on", "str", "M8", group="Air assist", label="Air on", help="Written to switch the air on."),
    Param("air_off", "str", "M9", group="Air assist", label="Air off", help="Written to switch the air off."),
    Param(
        "laser_diameter",
        "float",
        0.2,
        min=0.01,
        unit="mm",
        group="Laser",
        label="Beam diameter at focus",
        help="The width of the beam where it is focused (at depth 0): the width of the line it burns.",
    ),
    Param(
        "laser_focal_angle",
        "float",
        10.0,
        min=0,
        max=120,
        unit="\u00b0",
        group="Laser",
        label="Focal angle",
        help="The full angle of the beam's cone about the focus. Away from the focus by a distance d the beam "
        "is wider by 2 d tan(angle / 2): on a machine without a Z axis, at the depth of each pass.",
    ),
    Param(
        "laser_max_power",
        "float",
        1000.0,
        min=1,
        group="Laser",
        label="S at full power",
        help="The S word that means 100 % power on this controller (GRBL: its $30, 1000 unless changed).",
    ),
    Param(
        "laser_on",
        "str",
        "M4",
        group="Laser",
        label="Laser on",
        help="Written once before an operation, with S0. M4: power follows the speed (GRBL laser mode); M3: "
        "constant power.",
    ),
    Param("laser_off", "str", "M5", group="Laser", label="Laser off", help="Written after an operation."),
    Param("units", "choice", "mm", choices=["mm", "inch"], group="Work area"),
]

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

# Operation kinds a laser setup has, and the strategies of each (never adaptive clearing).
LASER_KINDS = ("profile", "pocket", "contour")
LASER_STRATEGIES = {
    "pocket": (("Lines along X", "raster_x"), ("Lines along Y", "raster_y"), ("Wall contours", "contour")),
    "contour": (("Lines along X", "raster_x"), ("Lines along Y", "raster_y"), ("Spiral from the centre", "spiral")),
}
LASER_ROTARY_STRATEGIES = {
    "a": (("Lines along X", "along"), ("Lines around A", "around")),
    "b": (("Lines along Y", "along"), ("Lines around B", "around")),
}

LASER_POWER_STEPS = 255  # a Contour's power is written in this many steps of the power asked for (as an image has)
LASER_SKIP = 2.0  # mm: a stretch of a Contour line with no power longer than this is crossed as a rapid
LASER_LEAST_POWER = 0.004  # share of the power asked for below which a Contour move counts as off (1 of 255)
LASER_MAX_MOVES = 8_000_000  # most moves of one pass of a laser Contour (a 190 mm square spiral 0.1 mm apart: 3.6 M)
# The points of a laser Contour's spiral are at least this far apart along it (mm: within 0.03 mm of the true
# spiral a millimetre from its centre, less further out), so that a fine line distance does not make it too many.
LASER_SPIRAL_STEP = 0.5

# The material shown for laser work (LaserMaterial): a burning move is drawn at least this share of a cell of
# the material grid wide, as a radius (share: 0.75 always covers a cell's middle); the material after each
# operation is worked out up to this many burning moves (count: about 20 s of replay).
LASER_SHOWN_CELLS = 0.75
LASER_MATERIAL_MOVES = 600_000

# How a laser Contour's strategy is put in the log.
LINES = {"raster_x": "lines along X", "raster_y": "lines along Y", "spiral": "a spiral from the centre, its turns"}
