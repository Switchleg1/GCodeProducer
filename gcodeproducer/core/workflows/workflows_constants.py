"""Shared workflows constants and declarative tables."""

from __future__ import annotations

FDM = "fdm"

CAM = "cam"

# Laser work is CAM work on a laser machine (core.laser): LASER is the workflow of a laser *machine*. Jobs,
# pipelines and process presets of laser work are CAM's, so ALL (the workflows with pipelines) does not hold it.
LASER = "laser"

ALL = (FDM, CAM)

MACHINE_WORKFLOWS = (FDM, CAM, LASER)  # what a machine profile can be for

LABELS = {FDM: "FDM (3D printing)", CAM: "CAM (machining)", LASER: "Laser (engraving and cutting)"}

SHORT = {FDM: "FDM", CAM: "CAM", LASER: "Laser"}

LIBRARIES = {
    FDM: ("machine", "material", "nozzle"),
    CAM: ("machine", "tool"),
    LASER: ("machine",),
}

_ALIASES = {
    "fdm": FDM,
    "fff": FDM,
    "fff/fdm": FDM,
    "printer": FDM,
    "3dp": FDM,
    "print": FDM,
    "cam": CAM,
    "cnc": CAM,
    "mill": CAM,
    "milling": CAM,
    "router": CAM,
    "machining": CAM,
    "laser": LASER,
    "engraver": LASER,
}
