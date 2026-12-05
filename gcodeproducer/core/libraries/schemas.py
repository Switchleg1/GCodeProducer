"""Profiles and libraries.

GCodeProducer keeps four kinds of reusable *profile* and stores each kind in
its **own library** (a directory of JSON files), so they can be shared and
versioned independently:

======================  ========  ==================================================
kind                    workflow  holds
======================  ========  ==================================================
``machine``             fdm/cam   build volume, kinematics, **speeds / feeds**,
                                  start / end G-code and the list of consumables it
                                  *allows* (which nozzles / materials / tools are
                                  available on this machine)
``material``            fdm       filament: temperatures, flow, cooling, retraction
``nozzle``              fdm       hot-end orifice: diameter, max flow, line width
``tool``                cam       cutter: type, diameter, flutes, feeds & speeds
======================  ========  ==================================================

A **machine** picks which tools / materials / nozzles are available (via its
``allowed_*`` fields); the slice pipeline only offers the operator consumables
the selected machine allows.  Speeds and feeds live on the machine profile, so
a given machine runs every material / tool at its own rates.

Each kind has a declarative :class:`~gcodeproducer.core.parameters.param.Param` schema,
which is shared by the GUI forms and CLI options.
"""

from __future__ import annotations

from gcodeproducer.core.libraries.libraries_constants import (
    _MACHINE_CAM,
    _MACHINE_FDM,
    PROFILE_SCHEMAS,
    _SLUG_RE,
)
from pathlib import Path
from gcodeproducer.core.cam.cutting_parameters import material_parameters
from gcodeproducer.core.gcode.gcode_constants import DEFAULT_END, DEFAULT_START
from gcodeproducer.core.laser.laser_constants import MACHINE_LASER
from gcodeproducer.core.parameters.param import Param
import gcodeproducer.core.workflows as wf
import os

# Profile kinds and which workflow(s) they belong to


# Schemas


def machine_schema(workflow: str) -> list:
    """Machine settings of a workflow, then its start and end G-code."""
    w = wf.normalize(workflow)
    gcode = [
        Param(
            "start_gcode",
            "gcode",
            default=DEFAULT_START[w],
            label="Start G-code",
            group="G-code",
            help="Written before the job. A template: {variables}, {if ...}{else}{endif}. Empty = the default.",
        ),
        Param(
            "end_gcode",
            "gcode",
            default=DEFAULT_END[w],
            label="End G-code",
            group="G-code",
            help="Written after the job. A template like the start G-code. Empty = the default.",
        ),
    ]
    machine = {wf.CAM: _MACHINE_CAM, wf.LASER: MACHINE_LASER}.get(w, _MACHINE_FDM)
    return [*machine, *gcode]


def schema(kind: str, workflow: str = wf.FDM) -> list:
    """Return the :class:`Param` list for a profile ``kind``."""
    if kind == "machine":
        return machine_schema(workflow)
    try:
        params = list(PROFILE_SCHEMAS[kind])
    except KeyError:
        raise ValueError(f"unknown profile kind '{kind}'") from None
    return params + material_parameters() if kind == "tool" else params


def slugify(name: str) -> str:
    """A file-name-safe id from a profile name."""
    s = _SLUG_RE.sub("-", str(name).strip().lower()).strip("-")
    return s or "profile"


def default_root() -> Path:
    """The library folder: ``GCODEPRODUCER_LIBRARY`` if set, else ``~/.gcodeproducer``."""

    env = os.environ.get("GCODEPRODUCER_LIBRARY")
    if env:
        return Path(env)
    return Path.home() / ".gcodeproducer"
