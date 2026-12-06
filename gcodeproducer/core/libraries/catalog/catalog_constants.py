"""The tables the built-in tool catalogue is generated from (tool_catalog.catalog_specs)."""

from __future__ import annotations

# The built-in cutters are generated from these tables (tool_catalog.catalog_specs). Cutting data are for
# SOLID CARBIDE cutters, as STARTING VALUES, not a manufacturer's recommendation and not taken from any
# commercial calculator:
# - chip loads for wood and plastic are the low ends of the ranges published for solid-carbide spiral
#   router bits (CNC Router Store's chip-load chart, 1/8 to 1/2 in, from its makers' data); for aluminium
#   the same chart's values, which assume lubrication; for mild steel, values for two-flute carbide end
#   mills of these sizes (0.0005 to 0.002 in/tooth), steel not being on router charts;
# - surface speeds are carbide speeds: 1000 SFM for aluminium (900 to 1200 is common) and 350 for mild
#   steel (HSS is about a third of that), higher for wood and plastic, where the spindle's maximum
#   usually sets the speed anyway.
# Per material: surface speed (ft/min); chip load (in/tooth) at 1/8, 1/4, 3/8 and 1/2 in, interpolated in
# between, in proportion to the diameter below 1/8 in, held above 1/2 in; and the Pocket / Profile /
# Contour depth per pass (% of diameter).
CATALOG_CHIP_SIZES = (3.175, 6.35, 9.525, 12.7)  # mm: the diameters the chip loads below are given at
CATALOG_CUT_DATA = {
    "soft_wood": (2000.0, (0.004, 0.009, 0.015, 0.019), (25.0, 40.0, 15.0)),
    "hard_wood": (1600.0, (0.003, 0.008, 0.014, 0.018), (25.0, 40.0, 15.0)),
    "soft_plastic": (1200.0, (0.003, 0.007, 0.010, 0.012), (25.0, 40.0, 15.0)),
    "hard_plastic": (1000.0, (0.002, 0.006, 0.008, 0.010), (25.0, 40.0, 15.0)),
    "non_iron_metal": (1000.0, (0.002, 0.003, 0.004, 0.004), (10.0, 20.0, 10.0)),
    "steel": (350.0, (0.0005, 0.001, 0.0015, 0.002), (5.0, 10.0, 5.0)),
}
# (name of the size, diameter mm, flute length mm): two-flute carbide cutters as commonly sold.
CATALOG_METRIC = (
    ("1 mm", 1.0, 4.0),
    ("1.5 mm", 1.5, 5.0),
    ("2 mm", 2.0, 6.0),
    ("2.5 mm", 2.5, 8.0),
    ("3 mm", 3.0, 10.0),
    ("4 mm", 4.0, 12.0),
    ("5 mm", 5.0, 15.0),
    ("6 mm", 6.0, 18.0),
    ("8 mm", 8.0, 22.0),
    ("10 mm", 10.0, 25.0),
)
CATALOG_INCH = (
    ("1/16 in", 1.5875, 5.0),
    ("3/32 in", 2.38125, 8.0),
    ("1/8 in", 3.175, 12.0),
    ("3/16 in", 4.7625, 16.0),
    ("1/4 in", 6.35, 19.0),
    ("5/16 in", 7.9375, 21.0),
    ("3/8 in", 9.525, 22.0),
    ("1/2 in", 12.7, 25.0),
)
# V-bits: (included angle in degrees, name of the size, cutting diameter mm).
CATALOG_V_BITS = (
    (30.0, "1/4 in", 6.35),
    (60.0, "1/4 in", 6.35),
    (60.0, "1/2 in", 12.7),
    (90.0, "1/4 in", 6.35),
    (90.0, "1/2 in", 12.7),
    (60.0, "6 mm", 6.0),
    (90.0, "6 mm", 6.0),
)
# Engraving bits on a 1/8 in (3.175 mm) shank: (included angle in degrees, flat at the tip in mm).
CATALOG_ENGRAVERS = (
    (10.0, 0.1),
    (15.0, 0.1),
    (20.0, 0.1),
    (20.0, 0.2),
    (30.0, 0.1),
    (30.0, 0.2),
    (45.0, 0.2),
    (60.0, 0.1),
)
CATALOG_ENGRAVER_SHANK = 3.175  # mm
# A pointed cutter is fed for the small width it cuts at, not for its shank: chip load as for an end mill of
# this diameter (mm), times the share. Ball-nose cutters take the end mill's chip load times their share.
CATALOG_V_BIT_AS = (3.0, 0.5)
CATALOG_ENGRAVER_AS = (1.0, 0.5)
CATALOG_BALL_SHARE = 0.8
CATALOG_FLUTES = 2
CATALOG_SHANK = 3.175  # mm: the shank of catalogue cutters narrower than it (the common 1/8 in)
# O-flute (single-flute) end mills for plastics and aluminium, which weld to a cutter that cannot clear its chips:
# (name of the size, diameter mm, flute length mm). Chip load per tooth as a two-flute, so half the feed.
CATALOG_O_FLUTES = (
    ("2 mm", 2.0, 8.0),
    ("3 mm", 3.0, 12.0),
    ("4 mm", 4.0, 15.0),
    ("6 mm", 6.0, 22.0),
    ("8 mm", 8.0, 25.0),
    ("1/8 in", 3.175, 12.7),
    ("3/16 in", 4.7625, 15.9),
    ("1/4 in", 6.35, 22.2),
    ("3/8 in", 9.525, 25.4),
    ("1/2 in", 12.7, 31.8),
)
CATALOG_FIXED_RPM = 18000.0  # spindle speed the fixed (calculation off) feeds of a catalogue tool are worked out at
CATALOG_PLUNGE_SHARE = 0.3  # fixed plunge feed as a share of the fixed cut feed

# Files that carry profiles between libraries (exchange.py).
