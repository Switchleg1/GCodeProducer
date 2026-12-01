"""Shared libraries constants and declarative tables."""

from __future__ import annotations
import re
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.parameters.parameters_constants import ALL_ITEMS
from gcodeproducer.core.parameters.param import Param

_SLUG_RE = re.compile(r"[^a-z0-9]+")

KINDS = ("machine", "material", "nozzle", "tool")

KIND_WORKFLOW = {"material": wf.FDM, "nozzle": wf.FDM, "tool": wf.CAM}  # machine: both

KIND_LABEL = {"machine": "Machine", "material": "Material", "nozzle": "Nozzle", "tool": "Tool"}


# Machine settings by workflow. The start and end G-code (schemas.machine_schema) follow: they differ by workflow.
_MACHINE_CAM = [
    Param("work_x", "float", 300.0, unit="mm", group="Work area"),
    Param("work_y", "float", 300.0, unit="mm", group="Work area"),
    Param("work_z", "float", 100.0, unit="mm", group="Work area"),
    Param(
        "origin",
        "choice",
        "front-left-bottom",
        group="Work area",
        choices=["front-left-bottom", "center", "front-left-top"],
    ),
    Param(
        "cam_z0_at_bed",
        "bool",
        False,
        group="Work area",
        label="Z0 at bed",
        help="Use the underside of the allocated stock as work Z0. Safe Z is measured above its top. "
        "Prepare keeps the saved setup coordinates; Preview and NC use bed coordinates.",
    ),
    Param(
        "safe_z",
        "float",
        15.0,
        unit="mm",
        group="Clearance",
        help="Retract height for rapids between features.",
    ),
    Param(
        "clearance_z",
        "float",
        5.0,
        unit="mm",
        group="Clearance",
        help="With Z0 at bed, minimum rapid height above the stock top on moves to a new entry; feed "
        "below it. Otherwise entries use global clearances.",
    ),
    Param("rapid_xy", "float", 3000.0, unit="mm/min", group="Speeds & feeds"),
    Param("rapid_z", "float", 1000.0, unit="mm/min", group="Speeds & feeds"),
    Param(
        "max_feed",
        "float",
        2000.0,
        unit="mm/min",
        min=0,
        group="Speeds & feeds",
        help="Caps cutting, engagement-adjusted/link and plunge G1 feeds; 0 = no cap. Not a spindle or G0 limit.",
    ),
    Param(
        "rotary_max_rate",
        "float",
        7200.0,
        unit="deg/min",
        min=0,
        group="Rotary axis",
        label="Rotary top speed",
        help="4-axis: the fastest the rotary axis may turn while cutting; faster moves are slowed. 0 = no limit.",
    ),
    Param(
        "rotary_feed",
        "choice",
        "combined",
        group="Rotary axis",
        label="Feed on turning moves",
        choices=[("combined", "All axes together (GRBL, FluidNC)"), ("linear", "XYZ only (LinuxCNC, Mach)")],
        help="How the controller reads F on a move that turns the rotary axis: over all axes (a degree counting "
        "as a millimetre), or over XYZ alone. The wrong choice turns the stock much too fast or too slowly.",
    ),
    Param(
        "auto_tool_change",
        "bool",
        True,
        label="Automatic tool changer",
        group="Tool changes",
        help="On: tool groups are joined in one program with M5 / T M6 / M3. Off: one G-code file "
        "per tool group, each wrapped in the start and end G-code, for manual tool changes.",
    ),
    Param(
        "max_tool_number",
        "int",
        0,
        min=0,
        max=999,
        label="Highest tool number",
        group="Tool changes",
        help="Largest T number the tool changer can load (pockets / slots). Generation warns when a "
        "tool group uses a higher one. 0 = no limit. Ignored without an automatic tool changer.",
    ),
    Param("spindle_min", "float", 6000.0, unit="rpm", group="Spindle"),
    Param("spindle_max", "float", 24000.0, unit="rpm", group="Spindle"),
    Param(
        "chuck_diameter",
        "float",
        0.0,
        unit="mm",
        min=0,
        group="Spindle",
        label="Chuck diameter",
        help="Widest diameter of the chuck or collet nut. With it set, the chuck may go down into the "
        "part: every move is checked so that the chuck (its face a tool stickout above the tip) "
        "never meets material. 0 = not set: the chuck may not go below the top of the stock.",
    ),
    Param(
        "chuck_stickout",
        "float",
        0.0,
        unit="mm",
        min=0,
        group="Spindle",
        label="Chuck stickout",
        help="How far the chuck or collet nut stands out below the spindle body. The chuck may go this "
        "far below the top of the stock before the spindle body would meet it. Used with Chuck "
        "diameter.",
    ),
    Param("units", "choice", "mm", choices=["mm", "inch"], group="Work area"),
    Param(
        "cut_direction",
        "choice",
        "climb",
        label="Default cutting direction",
        group="Toolpaths",
        choices=[("climb", "Climb"), ("conventional", "Conventional"), ("meander", "Meander")],
        help="Requested one-sided hand for CAM pockets/profiles (M3). Remaining material chooses "
        "direction; full slots are neutral. Operations may override. Meander alternates one-sided passes.",
    ),
    Param(
        "hsm_engagement_threshold",
        "float",
        15.0,
        min=1,
        max=79,
        unit="%",
        group="Engagement",
        label="HSM / Cut boundary",
        help="Radial engagement below this is HSM (light, high-speed-style cutting). Keep it well away "
        "from your usual stepover: a stepover equal to the boundary flips HSM/Cut on grid noise.",
    ),
    Param(
        "high_engagement_threshold",
        "float",
        80.0,
        min=1,
        max=99,
        unit="%",
        group="Engagement",
        label="High engagement above",
    ),
    Param(
        "slot_engagement_threshold",
        "float",
        95.0,
        min=1,
        max=100,
        unit="%",
        group="Engagement",
        label="Slot at / above",
    ),
    Param(
        "high_engagement_feed",
        "float",
        75.0,
        min=1,
        max=300,
        unit="%",
        group="Engagement",
        label="High engagement feed modifier",
    ),
    Param("slotting_feed", "float", 50.0, min=1, max=300, unit="%", group="Engagement", label="Slot feed modifier"),
    Param(
        "plunge_feed_modifier",
        "float",
        30.0,
        min=1,
        max=100,
        unit="%",
        group="Engagement",
        label="Plunge feed modifier",
        help="Feed straight down into material, as a % of the tool feed. Descents between level and "
        "straight down blend from the cut feed through the lead-in feed to this. Operations may override.",
    ),
    Param(
        "stock_resolution",
        "float",
        0.5,
        min=0.02,
        max=5,
        unit="mm",
        group="Material simulation",
        hidden=True,
        label="Legacy stock resolution (global settings now own this)",
        help="Ignored. The material grid resolution is a global application setting (Settings dialog).",
    ),
    Param(
        "allowed_tools",
        "multi",
        ALL_ITEMS,
        choices_from="tool",
        group="Allowed consumables",
        help="Tools from the tool library that are mounted / available.",
    ),
]

_MACHINE_FDM = [
    Param("bed_x", "float", 220.0, unit="mm", group="Build volume"),
    Param("bed_y", "float", 220.0, unit="mm", group="Build volume"),
    Param("height", "float", 250.0, unit="mm", group="Build volume"),
    Param(
        "origin_center",
        "bool",
        False,
        group="Build volume",
        help="Origin at bed centre (delta / some corexy) instead of front-left.",
    ),
    # limits: what the machine can do. The *requested* speeds are process settings
    # (Process > Speed & travel); the slicer caps them at these values.
    Param(
        "max_print_speed",
        "float",
        200.0,
        unit="mm/s",
        min=1,
        decimals=0,
        group="Speed limits",
        help="Fastest printing move. Process speeds above this are capped.",
    ),
    Param(
        "max_travel_speed",
        "float",
        300.0,
        unit="mm/s",
        min=1,
        decimals=0,
        group="Speed limits",
        help="Fastest travel (non-printing) move.",
    ),
    Param(
        "max_acceleration",
        "float",
        5000.0,
        unit="mm/s\u00b2",
        min=0,
        decimals=0,
        group="Speed limits",
        help="Highest acceleration the process may request (0 = no limit).",
    ),
    Param(
        "print_acceleration",
        "float",
        1500.0,
        unit="mm/s\u00b2",
        min=1,
        decimals=0,
        group="Motion",
        label="Firmware print acceleration",
        help="Acceleration the firmware uses for printing moves when the process does not set one (M204 P/S). "
        "Used for the print time estimate.",
    ),
    Param(
        "travel_acceleration",
        "float",
        0.0,
        unit="mm/s\u00b2",
        min=0,
        decimals=0,
        group="Motion",
        label="Firmware travel acceleration",
        help="Acceleration for non-printing moves (M204 T); 0 = same as print acceleration. "
        "Used for the print time estimate.",
    ),
    Param(
        "junction_deviation",
        "float",
        0.013,
        unit="mm",
        min=0,
        decimals=3,
        group="Motion",
        label="Junction deviation",
        help="Cornering setting of the firmware (Marlin default 0.013 mm). Klipper: square_corner_velocity\u00b2 "
        "\u00d7 0.414 / acceleration. Used for the print time estimate.",
    ),
    Param(
        "max_flow",
        "float",
        0.0,
        unit="mm\u00b3/s",
        min=0,
        decimals=1,
        group="Speed limits",
        help="Machine (hot-end / extruder) volumetric limit; 0 = only the nozzle's limit applies.",
    ),
    Param(
        "max_nozzle_temp",
        "float",
        280.0,
        unit="\u00b0C",
        min=0,
        decimals=0,
        group="Temperature limits",
        help="Material nozzle temperatures above this are capped.",
    ),
    Param("max_bed_temp", "float", 110.0, unit="\u00b0C", min=0, decimals=0, group="Temperature limits"),
    Param(
        "heated_chamber",
        "bool",
        False,
        group="Chamber",
        help="The machine has a heated / controlled chamber (M141).",
    ),
    Param(
        "max_chamber_temp",
        "float",
        60.0,
        unit="\u00b0C",
        min=0,
        decimals=0,
        group="Chamber",
        help="Material chamber temperatures above this are capped.",
    ),
    Param(
        "wait_for_chamber",
        "bool",
        False,
        group="Chamber",
        help="Wait for the chamber to reach temperature before printing (M191).",
    ),
    Param("relative_e", "bool", True, group="Motion", help="Use M83 relative extrusion."),
    Param(
        "retract_length",
        "float",
        1.0,
        unit="mm",
        min=0,
        max=20,
        decimals=2,
        group="Retraction",
        label="Retraction length",
        help="How far the filament is pulled back before a travel on this machine: short for a direct-drive "
        "extruder, longer for a Bowden tube. The material and the nozzle each scale it by their own "
        "percentage. 0 switches retraction off.",
    ),
    Param(
        "retract_speed",
        "float",
        35.0,
        unit="mm/s",
        min=1,
        max=200,
        decimals=1,
        group="Retraction",
        label="Retraction speed",
        help="Speed of the pull back and of the push forward again. The material scales it by its own percentage.",
    ),
    Param("allowed_nozzles", "multi", ALL_ITEMS, choices_from="nozzle", group="Allowed consumables"),
    Param("allowed_materials", "multi", ALL_ITEMS, choices_from="material", group="Allowed consumables"),
]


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

# ---------------------------------------------------------------- tool catalogue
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
EXCHANGE_FORMAT = "gcodeproducer-profiles"
EXCHANGE_VERSION = 1
