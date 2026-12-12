"""The settings of each kind of machine (the library's machine form by workflow).

The start and end G-code follow them (schemas.machine_schema): they differ by workflow.
"""

from __future__ import annotations

from dataclasses import replace

from gcodeproducer.core.parameters.param import Param
from gcodeproducer.core.parameters.parameters_constants import ALL_ITEMS

# A CAM machine (a router or mill) and an FDM printer.
MACHINE_CAM = [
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

# No assumed dimensions: 0 mm means not measured. A round carriage is centred on the nozzle.
CARRIAGE_FIELDS = {
    "rectangle": {
        "carriage_left": "Left of nozzle (−X)",
        "carriage_right": "Right of nozzle (+X)",
        "carriage_front": "Front of nozzle (−Y)",
        "carriage_back": "Back of nozzle (+Y)",
    },
    "round": {"carriage_radius": "Radius from nozzle"},
}

MACHINE_FDM = [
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
    Param(
        "carriage_shape",
        "choice",
        "rectangle",
        label="Shape",
        choices=[("rectangle", "Rectangle"), ("round", "Round")],
        group="Carriage",
        help="For Print by model. Measure from the nozzle, including fans and probes. Zero means not measured.",
    ),
    *[
        Param(name, "float", 0.0, label=label, unit="mm", min=0, decimals=2, group="Carriage")
        for fields in CARRIAGE_FIELDS.values()
        for name, label in fields.items()
    ],
    Param(
        "gantry_clearance",
        "float",
        0.0,
        label="Gantry clearance (Z)",
        help="From nozzle tip to the lowest part of the gantry. Only the last model may reach this height. "
        "Zero means not measured.",
        unit="mm",
        min=0,
        decimals=2,
        group="Carriage",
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
        help="Fastest travel (non-printing) move. Vertical travel has an additional Z limit.",
    ),
    Param(
        "max_travel_speed_z",
        "float",
        10.0,  # mm/s: the existing default end lift used F600 mm/min
        label="Max travel speed Z",
        unit="mm/s",
        min=0.01,
        decimals=2,
        group="Speed limits",
        help="Maximum speed of vertical moves: layer changes, Z-hop, transfers between models and the default "
        "end lift. A lower Travel speed still wins.",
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


_CAM = {param.name: param for param in MACHINE_CAM}
# A laser: the CAM machine's work area, rapids, Max feed and rotary settings (its own defaults), then
# its own.
MACHINE_LASER = [
    replace(_CAM["work_x"], default=400.0),
    replace(_CAM["work_y"], default=400.0),
    replace(
        _CAM["work_z"],
        default=0.0,
        help="Travel of the Z axis. 0 = the machine has no Z axis: Z is never written, and the beam is taken "
        "to widen with the depth of each pass by its focal angle.",
    ),
    replace(_CAM["rapid_xy"], default=6000.0),
    replace(_CAM["rapid_z"], default=600.0),
    replace(_CAM["max_feed"], default=6000.0, help="No operation is fed faster than this. 0 = no limit."),
    replace(_CAM["rotary_max_rate"], help="Laser 4D: the fastest the rotary axis may turn. 0 = no limit."),
    _CAM["rotary_feed"],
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
    _CAM["units"],
]
