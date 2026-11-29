"""The cutting-data parameters every tool carries: per material, SFM, chip load and axial depths."""

from __future__ import annotations

from gcodeproducer.core.parameters.param import Param
from .cam_constants import AXIAL_DEPTH_FOR, AXIAL_DEPTHS, KIND_LABELS, MATERIALS


def axial_users(name):
    """Who takes the axial depth ``name``, for its help text: "Pocket and Drill operations"."""
    return " and ".join(KIND_LABELS[kind] for kind, used in AXIAL_DEPTH_FOR.items() if used == name) + " operations"


def material_parameters():
    """Parameters appended to the tool schema, one group per material of MATERIALS."""
    params = [
        Param(
            "auto_cutting_data",
            "bool",
            False,
            label="Calculate from SFM / chip load",
            group="Cutting calculation",
            help="Enable after calibrating the per-material data. Legacy tools retain fixed feeds/RPM.",
        ),
        Param(
            "max_spindle_rpm",
            "float",
            24000.0,
            min=1,
            unit="rpm",
            group="Cutting calculation",
            help="Tool RPM ceiling, also respected for manual RPM requests.",
        ),
        Param(
            "lead_feed_percent",
            "float",
            35.0,
            min=1,
            max=100,
            unit="%",
            group="Cutting calculation",
            label="Lead-in feed",
            help="Automatic lead-in/ramp feed as a percentage of calculated normal feed. "
            "The plunge feed is the machine's Plunge feed modifier.",
        ),
    ]
    for key, label, sfm, chip in MATERIALS:
        group = f"Cut data: {label}"
        params += [
            Param(f"{key}_sfm", "float", sfm, min=0.1, unit="ft/min", group=group, label="SFM"),
            Param(
                f"{key}_chip_load",
                "float",
                chip,
                min=0.0001,
                unit="mm/tooth",
                decimals=4,
                group=group,
                label="Chip load",
            ),
        ]
        for process, percent in AXIAL_DEPTHS:
            params.append(
                Param(
                    f"{key}_{process}_axial",
                    "float",
                    percent,
                    min=1,
                    max=200,
                    unit="% D",
                    group=group,
                    label=f"{process.title()} axial depth",
                    help=f"Automatic depth per pass of {axial_users(process)} for {label} only (choose the "
                    "machining category in Material / stock). "
                    "Percentage of tool diameter, capped by Max depth/pass; the operation depth override takes "
                    "precedence.",
                )
            )
    return params
