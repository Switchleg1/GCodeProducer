"""The built-in cutters: end mills, ball-nose cutters, V-bits and engraving bits, with starting cutting data."""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.libraries.catalog.catalog_constants import (
    CATALOG_CHIP_SIZES,
    CATALOG_O_FLUTES,
    CATALOG_SHANK,
    CATALOG_BALL_SHARE,
    CATALOG_CUT_DATA,
    CATALOG_ENGRAVER_AS,
    CATALOG_ENGRAVER_SHANK,
    CATALOG_ENGRAVERS,
    CATALOG_FIXED_RPM,
    CATALOG_FLUTES,
    CATALOG_INCH,
    CATALOG_METRIC,
    CATALOG_PLUNGE_SHARE,
    CATALOG_V_BIT_AS,
    CATALOG_V_BITS,
)


def chip_load(chips, diameter):
    """Chip load (mm/tooth) for ``diameter`` mm from the in/tooth values at CATALOG_CHIP_SIZES.

    Interpolated between the sizes; below the smallest in proportion to the
    diameter (a 1 mm cutter takes a third of a 1/8 in one); above the largest,
    held.
    """
    sizes = CATALOG_CHIP_SIZES
    mm = [25.4 * c for c in chips]
    if diameter <= sizes[0]:
        return mm[0] * diameter / sizes[0]
    return float(np.interp(diameter, sizes, mm))


def cut_data(fed_as: float, share: float = 1.0) -> dict:
    """Per-material tool values for a cutter fed as a carbide end mill of ``fed_as`` mm, its chip load times ``share``.

    Surface speed, chip load and the depths per pass, from CATALOG_CUT_DATA:
    starting values for solid carbide, see there.
    """
    values = {}
    for material, (sfm, chips, (pocket, profile, contour)) in CATALOG_CUT_DATA.items():
        values[f"{material}_sfm"] = sfm
        values[f"{material}_chip_load"] = round(chip_load(chips, fed_as) * share, 4)
        values[f"{material}_pocket_axial"] = pocket
        values[f"{material}_profile_axial"] = profile
        values[f"{material}_contour_axial"] = contour
    return values


def tool(name, kind, diameter, length, number, data, angle=0.0, flutes=CATALOG_FLUTES) -> dict:
    """One built-in tool as a Profile specification. Stickout is left unset: it is measured in the spindle."""
    feed = round(CATALOG_FIXED_RPM * flutes * data["hard_wood_chip_load"], -1)
    return {
        "kind": "tool",
        "name": name,
        "values": {
            "tool_number": number,
            "type": kind,
            "diameter": diameter,
            "shank_diameter": max(diameter, CATALOG_SHANK),
            "flutes": flutes,
            "length": round(length, 1),
            "stickout": 0.0,
            "vangle": angle,
            "auto_cutting_data": True,
            "max_doc": round(diameter, 3),
            # Used only with the calculation switched off: the hard-wood figures at CATALOG_FIXED_RPM.
            "spindle_rpm": CATALOG_FIXED_RPM,
            "feed": max(50.0, feed),
            "plunge_feed": max(30.0, round(feed * CATALOG_PLUNGE_SHARE, -1)),
            **data,
        },
    }


def catalog_specs(first_number: int = 1) -> list:
    """Specifications of every catalogue cutter, numbered from ``first_number``.

    End mills and ball-nose cutters in the metric and inch sizes of
    CATALOG_METRIC / CATALOG_INCH, the single-flute O-flutes of
    CATALOG_O_FLUTES, the V-bits of CATALOG_V_BITS and the
    engraving bits of CATALOG_ENGRAVERS. A V-bit's flute length is the
    height of its cone; an engraving bit's the height of its cone above the
    flat at its tip.
    """
    specs = []

    def add(*args, **kwargs):
        specs.append(tool(*args[:4], first_number + len(specs), *args[4:], **kwargs))

    sizes = (*CATALOG_METRIC, *CATALOG_INCH)
    for size, diameter, length in sizes:
        add(f"End mill {size}", "endmill", diameter, length, cut_data(diameter))
    for size, diameter, length in sizes:
        add(f"Ball nose {size}", "ballnose", diameter, length, cut_data(diameter, CATALOG_BALL_SHARE))
    for size, diameter, length in CATALOG_O_FLUTES:
        add(f"O-flute {size}", "endmill", diameter, length, cut_data(diameter), flutes=1)
    for angle, size, diameter in CATALOG_V_BITS:
        cone = diameter / 2 / math.tan(math.radians(angle / 2))
        add(f"V-bit {angle:g}\u00b0 {size}", "vbit", diameter, cone, cut_data(*CATALOG_V_BIT_AS), angle=angle)
    for angle, tip in CATALOG_ENGRAVERS:
        cone = (CATALOG_ENGRAVER_SHANK - tip) / 2 / math.tan(math.radians(angle / 2))
        name = f"Engraver {angle:g}\u00b0 {tip:g} mm tip"
        add(name, "engraver", CATALOG_ENGRAVER_SHANK, cone, cut_data(*CATALOG_ENGRAVER_AS), angle=angle)
    return specs
