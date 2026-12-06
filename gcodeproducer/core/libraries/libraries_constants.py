"""Shared libraries constants and declarative tables."""

from __future__ import annotations
import re
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.parameters.param import Param

_SLUG_RE = re.compile(r"[^a-z0-9]+")

KINDS = ("machine", "material", "nozzle", "tool")

KIND_WORKFLOW = {"material": wf.FDM, "nozzle": wf.FDM, "tool": wf.CAM}  # machine: both

KIND_LABEL = {"machine": "Machine", "material": "Material", "nozzle": "Nozzle", "tool": "Tool"}


_MATERIAL_SCHEMA = [
    Param(
        "type",
        "choice",
        "PLA",
        group="General",
        choices=["PLA", "PETG", "ABS", "ASA", "TPU", "TPE", "Nylon", "PC", "HIPS", "PVA", "Other"],
    ),
    Param("filament_diameter", "float", 1.75, unit="mm", group="General"),
    Param("density", "float", 1.24, unit="g/cm\u00b3", group="General"),
    Param("temp_nozzle", "float", 205.0, unit="\u00b0C", group="Temperature"),
    Param("temp_nozzle_first", "float", 210.0, unit="\u00b0C", group="Temperature", label="First layer nozzle"),
    Param("temp_bed", "float", 60.0, unit="\u00b0C", group="Temperature"),
    Param("temp_bed_first", "float", 60.0, unit="\u00b0C", group="Temperature", label="First layer bed"),
    Param(
        "temp_chamber",
        "float",
        0.0,
        unit="\u00b0C",
        min=0,
        group="Temperature",
        label="Chamber",
        help="Chamber temperature for this material (0 = not needed). Only used on machines with a heated "
        "chamber; capped at the machine's maximum.",
    ),
    Param("flow", "float", 100.0, unit="%", group="Flow", help="Extrusion multiplier."),
    Param("fan_speed", "float", 100.0, unit="%", group="Cooling"),
    Param("fan_first_layers", "int", 1, group="Cooling", help="Layers with the fan off."),
    Param(
        "min_layer_time", "float", 8.0, unit="s", group="Cooling", help="Slow down thin layers to at least this time."
    ),
    Param(
        "bridge_min_area",
        "float",
        0.0,
        unit="mm²",
        min=0,
        group="Bridging",
        label="Minimum unsupported area",
        help="Minimum area of one unsupported patch before growth. 0 disables bridge generation.",
    ),
    Param(
        "bridge_speed_mode",
        "choice",
        "fixed",
        group="Bridging",
        label="Speed mode",
        choices=[("fixed", "Fixed speed"), ("modifier", "Percentage of solid infill speed")],
    ),
    Param("bridge_speed", "float", 25.0, unit="mm/s", min=1, group="Bridging", label="Fixed speed"),
    Param("bridge_speed_modifier", "float", 65.0, unit="%", min=1, max=300, group="Bridging", label="Speed modifier"),
    Param(
        "bridge_cooling_mode",
        "choice",
        "fixed",
        group="Bridging",
        label="Cooling mode",
        choices=[("fixed", "Fixed fan speed"), ("modifier", "Percentage of normal cooling")],
    ),
    Param("bridge_cooling", "float", 100.0, unit="%", min=0, max=100, group="Bridging", label="Fixed fan speed"),
    Param(
        "bridge_cooling_modifier", "float", 100.0, unit="%", min=0, max=500, group="Bridging", label="Cooling modifier"
    ),
    Param(
        "bridge_flow",
        "float",
        100.0,
        unit="%",
        min=1,
        max=300,
        group="Bridging",
        label="Flow modifier",
        help="Percentage of this material's normal extrusion flow.",
    ),
    Param(
        "bridge_growth",
        "float",
        0.8,
        unit="mm",
        min=0,
        group="Bridging",
        label="Anchor growth",
        help="Grow the unsupported patch in every direction, clipped to the printable fill area.",
    ),
    Param(
        "retract_length_modifier",
        "float",
        100.0,
        unit="%",
        min=0,
        max=1000,
        decimals=0,
        group="Retraction",
        label="Retraction length modifier",
        help="Percentage of the machine's retraction length for this material. Soft, stretchy filament "
        "(TPU, TPE) needs more; 0 switches retraction off for it.",
    ),
    Param(
        "retract_speed_modifier",
        "float",
        100.0,
        unit="%",
        min=5,
        max=400,
        decimals=0,
        group="Retraction",
        label="Retraction speed modifier",
        help="Percentage of the machine's retraction speed for this material. Soft filament buckles "
        "when it is driven fast: use less.",
    ),
    Param("zhop", "float", 0.0, unit="mm", group="Retraction"),
]

_NOZZLE_SCHEMA = [
    Param("diameter", "float", 0.4, unit="mm", group="General"),
    Param(
        "line_width",
        "float",
        0.45,
        unit="mm",
        group="General",
        help="Default extrusion width (auto = 1.1 \u00d7 diameter).",
    ),
    Param("max_flow", "float", 12.0, unit="mm\u00b3/s", group="Limits"),
    Param("max_layer_height", "float", 0.32, unit="mm", group="Limits", help="Usually ~0.8 \u00d7 diameter."),
    Param("min_layer_height", "float", 0.08, unit="mm", group="Limits"),
    Param(
        "retract_length_modifier",
        "float",
        100.0,
        unit="%",
        min=0,
        max=1000,
        decimals=0,
        group="Retraction",
        label="Retraction length modifier",
        help="Percentage of the machine's retraction length with this nozzle: a wide nozzle oozes more and "
        "needs more, a fine one less.",
    ),
]

_TOOL_SCHEMA = [
    Param("tool_number", "int", 1, group="General", help="T-number / pocket."),
    Param(
        "type",
        "choice",
        "endmill",
        group="General",
        choices=["endmill", "ballnose", "vbit", "drill", "chamfer", "facemill", "engraver"],
    ),
    Param("diameter", "float", 6.0, unit="mm", group="General"),
    Param("flutes", "int", 2, group="General"),
    Param(
        "length",
        "float",
        20.0,
        unit="mm",
        min=0,
        group="General",
        label="Flute length",
        help="Length of the cutting flutes. Above them the shank is checked against the material, move by "
        "move: where it would rub, the moves are reported and shown as Collision. 0 = not checked.",
    ),
    Param(
        "shank_diameter",
        "float",
        0.0,
        unit="mm",
        min=0,
        group="General",
        label="Shank diameter",
        help="Diameter of the shank above the flutes. A small cutter on a 1/8 in or 6 mm shank cannot go "
        "deeper than its flutes into a pocket it cut itself: the shank meets the wall. 0 = as wide as the "
        "cutter.",
    ),
    Param(
        "stickout",
        "float",
        0.0,
        unit="mm",
        min=0,
        group="General",
        label="Stickout length",
        help="From the collet face to the tip, as the tool is set in the spindle. An operation may not reach "
        "deeper than this below the top of the stock (the collet would hit it). 0 = not set: not checked.",
    ),
    Param(
        "vangle",
        "float",
        0.0,
        unit="\u00b0",
        group="General",
        label="V angle",
        help="Included angle of the point. Shown for V-bits and engravers, the tools it shapes.",
    ),
    Param(
        "feed",
        "float",
        800.0,
        unit="mm/min",
        group="Fixed rates (calculation off)",
        label="Fixed cut feed",
        help="Used with SFM calculation off; operation unlocks can override calculated or fixed bases.",
    ),
    Param(
        "plunge_feed",
        "float",
        300.0,
        unit="mm/min",
        group="Fixed rates (calculation off)",
        label="Fixed lead-in feed",
        help="Lead-in ramps, arcs and lead-outs with calculation off. The plunge feed is the machine's Plunge feed "
        "modifier (operations may override).",
    ),
    Param(
        "spindle_rpm", "float", 18000.0, unit="rpm", group="Fixed rates (calculation off)", label="Fixed spindle RPM"
    ),
    Param(
        "max_doc",
        "float",
        2.0,
        unit="mm",
        min=0,
        group="Engagement",
        label="Max depth/pass",
        help="Positive values cap axial depth; 0 disables this cap, not a safety recommendation.",
    ),
    Param("stepover", "float", 40.0, unit="%", group="Engagement", help="Radial engagement as a % of diameter."),
    Param(
        "low_engagement_feed",
        "float",
        100.0,
        unit="%",
        min=1,
        max=300,
        decimals=0,
        label="HSM feed",
        group="Engagement feeds",
        help="HSM = low horizontal (radial) engagement. Percentage of base cutting feed; operations may "
        "override. Engagement is estimated.",
    ),
    Param(
        "standard_engagement_feed",
        "float",
        100.0,
        unit="%",
        min=1,
        max=300,
        decimals=0,
        label="Cut feed",
        group="Engagement feeds",
        help="May exceed 100% when calibrated for the cutter/material; capped by machine max feed.",
    ),
    Param(
        "high_engagement_feed",
        "float",
        75.0,
        unit="%",
        min=1,
        max=300,
        decimals=0,
        label="Legacy high engagement feed (machine now owns default)",
        group="Engagement feeds",
        hidden=True,
    ),
    Param(
        "slotting_feed",
        "float",
        50.0,
        unit="%",
        min=1,
        max=300,
        decimals=0,
        label="Legacy slot feed (machine now owns default)",
        group="Engagement feeds",
        hidden=True,
        help="Full-width slots have no single climb/conventional hand. Percentage of base cutting feed.",
    ),
]


PROFILE_SCHEMAS = {
    "material": _MATERIAL_SCHEMA,
    "nozzle": _NOZZLE_SCHEMA,
    "tool": _TOOL_SCHEMA,
}

_GENERIC_220 = {
    "bed_x": 220,
    "bed_y": 220,
    "height": 250,
    "max_print_speed": 200,
    "max_travel_speed": 300,
    "max_acceleration": 5000,
    "max_nozzle_temp": 280,
    "max_bed_temp": 110,
}

# Built-in filaments: (name, type, density g/cm3, nozzle C, first-layer nozzle C, bed C, chamber C, fan %,
# retraction length %, retraction speed %). Typical mid-range starting values, not one maker's data sheet;
# the retraction percentages scale the machine's own (soft filament: further and slower).
_FDM_MATERIAL_TABLE = (
    ("PLA", "PLA", 1.24, 205, 210, 60, 0, 100, 100, 100),
    ("PETG", "PETG", 1.27, 235, 240, 80, 0, 50, 125, 100),
    ("ABS", "ABS", 1.04, 245, 250, 100, 45, 20, 100, 100),
    ("ASA", "ASA", 1.07, 250, 255, 100, 45, 20, 100, 100),
    ("Nylon (PA)", "Nylon", 1.14, 255, 260, 80, 45, 20, 125, 100),
    ("PC", "PC", 1.20, 270, 275, 110, 60, 0, 100, 100),
    ("HIPS", "HIPS", 1.04, 240, 245, 100, 45, 20, 100, 100),
    ("PVA", "PVA", 1.23, 200, 205, 55, 0, 100, 125, 80),
    ("TPU 95A", "TPU", 1.21, 225, 230, 50, 0, 60, 200, 60),
    ("TPE 85A", "TPE", 1.15, 230, 235, 50, 0, 60, 250, 50),
)
_FDM_MATERIALS = tuple(
    {
        "kind": "material",
        "name": name,
        "values": {
            "type": kind,
            "density": density,
            "temp_nozzle": nozzle,
            "temp_nozzle_first": first,
            "temp_bed": bed,
            "temp_bed_first": bed,
            "temp_chamber": chamber,
            "fan_speed": fan,
            "retract_length_modifier": length,
            "retract_speed_modifier": speed,
        },
    }
    for name, kind, density, nozzle, first, bed, chamber, fan, length, speed in _FDM_MATERIAL_TABLE
)
# Built-in nozzles: (name, diameter mm, most flow mm3/s, retraction length %). The flow is what a standard
# (not high-flow) hot end can be expected to push through the bore: a fine nozzle is limited by back
# pressure, a wide one by how fast the hot end melts. Line width 1.125 x, layer height 0.2 to 0.8 x the bore.
_FDM_NOZZLE_TABLE = (
    ("0.2 mm", 0.2, 2.0, 60),
    ("0.25 mm", 0.25, 3.5, 70),
    ("0.3 mm", 0.3, 5.0, 85),
    ("0.4 mm", 0.4, 12.0, 100),
    ("0.5 mm", 0.5, 16.0, 110),
    ("0.6 mm", 0.6, 20.0, 120),
    ("0.8 mm", 0.8, 26.0, 140),
    ("1.0 mm", 1.0, 30.0, 160),
)
_FDM_NOZZLES = tuple(
    {
        "kind": "nozzle",
        "name": name,
        "values": {
            "diameter": diameter,
            "line_width": round(diameter * 1.125, 3),
            "max_flow": flow,
            "max_layer_height": round(diameter * 0.8, 3),
            "min_layer_height": round(diameter * 0.2, 3),
            "retract_length_modifier": length,
        },
    }
    for name, diameter, flow, length in _FDM_NOZZLE_TABLE
)

BUILTIN_PROFILE_SPECS = (
    {
        "kind": "machine",
        "name": "Generic 220 FDM direct drive",
        "id": "generic-220-fdm",
        "workflow": wf.FDM,
        "values": {**_GENERIC_220, "retract_length": 0.3, "retract_speed": 20},
    },
    {
        "kind": "machine",
        "name": "Generic 220 FDM Bowden",
        "id": "generic-220-fdm-bowden",
        "workflow": wf.FDM,
        "values": {**_GENERIC_220, "retract_length": 1.5, "retract_speed": 45},
    },
    {
        "kind": "machine",
        "name": "Generic 300 Router",
        "workflow": wf.CAM,
        "values": {
            "work_x": 300,
            "work_y": 300,
            "work_z": 100,
            "safe_z": 15,
            "rapid_xy": 3000,
            "rapid_z": 1000,
            "max_feed": 2000,
        },
    },
    *_FDM_MATERIALS,
    *_FDM_NOZZLES,
)

BUILTIN_FDM_PROCESSES = (
    {"name": "0.20 mm Standard", "layer_height": 0.2, "perimeters": 2, "density": 20, "pattern": "grid"},
    {
        "name": "0.30 mm Draft",
        "layer_height": 0.3,
        "first_layer_height": 0.3,
        "perimeters": 2,
        "density": 15,
        "pattern": "grid",
    },
    {
        "name": "0.12 mm Fine",
        "layer_height": 0.12,
        "perimeters": 3,
        "density": 20,
        "pattern": "triangles",
        "top": 6,
        "bottom": 5,
    },
    {
        "name": "Strong (cubic 40%)",
        "layer_height": 0.2,
        "perimeters": 4,
        "density": 40,
        "pattern": "cubic",
        "top": 5,
        "bottom": 5,
        "adhesion": "brim",
        "brim_width": 6.0,
    },
)

BUILTIN_CAM_PROCESSES = ("Profile cut",)

EXCHANGE_FORMAT = "gcodeproducer-profiles"
EXCHANGE_VERSION = 1
