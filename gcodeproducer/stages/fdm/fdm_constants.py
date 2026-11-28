"""Shared fdm constants and declarative tables."""
from __future__ import annotations

_FEATURE_SPEED = {
    "outer_perimeter": "outer_wall_speed",
    "middle_perimeter": "inner_wall_speed",
    "inner_perimeter": "inner_wall_speed",
    "infill": "infill_speed",
    "solid_infill": "solid_infill_speed",
    "top_infill": "top_infill_speed",
    "support": "support_speed",
    "support_interface": "support_interface_speed",
    "skirt": "skirt_speed",
    "gap_fill": "gap_fill_speed",
}

from gcodeproducer.core.parameters.param import Param
from gcodeproducer.core.parameters.parameters_constants import AUTO
from gcodeproducer.core.geometry.geometry_constants import PATTERNS

def _speed(name, default, label, help=""):
    return Param(name, "float", default, label=label, unit="mm/s", min=1, max=2000, decimals=1,
                 group="Speeds", help=help)

FDMEMIT_PARAMS = [
        _speed("outer_wall_speed", 30.0, "Outer wall"),
        _speed("inner_wall_speed", 45.0, "Inner walls"),
        _speed("infill_speed", 60.0, "Infill"),
        _speed("solid_infill_speed", 40.0, "Solid infill", "Bottom / internal solid layers."),
        _speed("top_infill_speed", 30.0, "Top solid infill"),
        _speed("support_speed", 50.0, "Support"),
        _speed("support_interface_speed", 35.0, "Support interface"),
        _speed("skirt_speed", 30.0, "Skirt / brim"),
        _speed("gap_fill_speed", 30.0, "Gap fill", "Extra perimeters that fill gaps too small for infill."),
        _speed("print_speed", 50.0, "Other features", "Anything not listed above."),
        _speed("first_layer_speed", 20.0, "First layer", "Every printing move on the first layer."),
        _speed("travel_speed", 150.0, "Travel"),
        Param("acceleration", "float", 0.0, unit="mm/s\u00b2", min=0, max=100000, decimals=0, group="Speeds",
              help="Print acceleration (M204); 0 = leave the firmware setting. Capped at the machine's maximum."),
        Param("retraction_mode", "choice", "all", label="Retraction mode", group="Travel",
              choices=[("off", "Off"), ("all", "All travels"), ("open", "Open spaces only"),
                       ("separate", "Open spaces + long inside travels")],
              help="Choose which travels can retract. Retraction length and speed come from the material."),
        Param("min_travel_retract", "float", 1.5, label="Minimum travel to retract", unit="mm",
              min=0, decimals=2, group="Travel",
              help="Minimum length for eligible travels. In the two-distance mode this applies to open-space crossings."),
        Param("inside_travel_retract", "float", 10.0, label="Inside travel retraction distance", unit="mm",
              min=0, decimals=2, group="Travel",
              help="Independent threshold for travels staying inside the model, when long inside retraction is enabled."),
        Param("coast_length", "float", 0., label="Coast length", unit="mm", min=0, decimals=2, group="Travel",
              help="Follow the last part of each extrusion path without feeding filament. 0 disables coasting."),
        Param("travel_detour_time", "float", 0., label="Max time to avoid open spaces", unit="s",
              min=0, decimals=3, group="Travel",
              help="Maximum estimated extra time per travel to avoid gaps or shorten open-air jumps. 0 disables detours."),
        Param("travel_order", "bool", True, label="Order paths to shorten travel", group="Travel",
              help="Print each part island in turn: inner walls nearest first with each outer wall right after "
                   "the inner walls beside it, then its bridges, then all its other fill (sparse, solid, gap "
                   "fill) nearest first. "
                   "Off prints in generated order: all inner walls, all outer walls, then each fill feature."),
        Param("seam", "choice", "nearest", label="Perimeter start / stop", group="Seam",
              choices=[("nearest", "Fastest (nearest start)"), ("xy", "Toward XY point"),
                       ("origin", "Fixed (loop start)")],
              help="Choose where each perimeter starts and ends. Fastest minimizes the local approach distance."),
        Param("seam_x", "float", 0., label="Target X", unit="mm", decimals=2, group="Seam",
              help="Bed-coordinate target for Toward XY point. May be outside the part."),
        Param("seam_y", "float", 0., label="Target Y", unit="mm", decimals=2, group="Seam",
              help="Bed-coordinate target for Toward XY point. May be outside the part."),
    ]

FDMINFILL_PARAMS = [
        Param("optimize_mixed_infill", "bool", True, label="Print nearby infill together", group="Lines",
              help="Interleave sparse, top and bottom solid fill on the same layer to reduce travel."),
        Param("density", "float", 20.0, unit="%", min=0, max=100, decimals=1, group="Pattern",
              help="0 = hollow (walls and shells only)."),
        Param("pattern", "choice", "grid", choices=list(PATTERNS), group="Pattern"),
        Param("angle", "float", 45.0, unit="\u00b0", min=-180, max=180, decimals=1, group="Pattern"),
        Param("line_width", "float", AUTO, unit="mm", min=0.05, max=3, allow_auto=True, hint=0.45,
              group="Lines", help="auto = wall line width."),
        Param("overlap", "float", 15.0, unit="%", min=-100, max=100, decimals=1, group="Lines",
              help="Overlap with the innermost wall (% of infill width)."),
        Param("min_length", "float", 0.5, unit="mm", min=0, decimals=2, group="Lines"),
        Param("connect", "bool", True, label="Shortest travel order", group="Lines",
              help="Order lines nearest-first to shorten travels."),
        Param("gap_fill", "bool", True, label="Fill small gaps with perimeters", group="Gap fill",
              help="Fill thin gaps left between perimeters (too narrow for infill lines) with an extra "
                   "perimeter whose width varies to fill the gap, plus the overlap above into the walls."),
        Param("gap_fill_width", "float", AUTO, label="Fill gaps narrower than", unit="mm", min=0.05, max=10,
              allow_auto=True, hint=0.9, group="Gap fill",
              help="auto = 2 wall line widths. Wider areas get normal infill."),
        Param("solid_islands", "bool", False, label="Solid small islands", group="Small islands",
              help="Fill the inside of every layer island (separate piece of the slice) smaller than the "
                   "area below completely with concentric perimeters, e.g. to make thin pillars stronger or "
                   "keep them from overheating."),
        Param("solid_island_area", "float", 25.0, label="Islands smaller than", unit="mm²", min=0.1,
              max=10000, decimals=1, group="Small islands",
              help="Island area (outer outline minus holes, per layer) below which Solid small islands "
                   "applies."),
    ]

FDMPERIMETERS_PARAMS = [
        Param("perimeters", "int", 2, label="Wall loops", min=1, max=20, group="Walls",
              help="Number of perimeter loops."),
        Param("line_width", "float", AUTO, label="Wall line width", unit="mm", min=0.05, max=3,
              allow_auto=True, hint=0.45, group="Walls", help="auto = nozzle line width."),
        Param("variable_width", "bool", True, label="Variable-width walls", group="Walls",
              help="Keep the normal wall loops but vary their flow: where a wall narrows below two line "
                   "widths the folded loop prints thinner so its sides do not overlap, and tips narrower "
                   "than one line width get a tapering centre bead (e.g. fan blade tips, lettering)."),
        Param("min_bead_width", "float", 50.0, label="Minimum bead width", unit="%", min=25, max=100,
              decimals=0, group="Walls",
              help="Narrowest variable-width bead, as % of the line width. Thinner tips are left empty. "
                   "Also used by gap fill."),
        Param("max_bead_width", "float", 150.0, label="Maximum bead width", unit="%", min=100, max=200,
              decimals=0, group="Walls",
              help="Widest centre bead gap fill (or a wall loop scrap merged into one bead) may use, as % "
                   "of the line width; wider gaps get a thinned loop."),
    ]

FDMSKIRTBRIM_PARAMS = [
        Param("type", "choice", "skirt", group="",
              choices=[("none", "None"), ("skirt", "Skirt"), ("brim", "Brim"), ("both", "Skirt + brim")]),
        Param("skirt_loops", "int", 1, min=1, max=20, group="Skirt"),
        Param("skirt_distance", "float", 3.0, unit="mm", min=0, decimals=2, group="Skirt",
              help="Gap between the part (or brim) and the skirt."),
        Param("skirt_height", "int", 1, label="Skirt layers", min=1, max=1000, group="Skirt",
              help="Number of layers the skirt is printed on (tall skirt = draft shield)."),
        Param("brim_width", "float", 5.0, unit="mm", min=0, decimals=2, group="Brim"),
        Param("brim_gap", "float", 0.0, unit="mm", min=0, decimals=2, group="Brim",
              help="Gap between the part and the brim (makes it easier to remove)."),
        Param("line_width", "float", AUTO, unit="mm", min=0.05, max=3, allow_auto=True, hint=0.45,
              group="Lines", help="auto = nozzle line width."),
    ]

FDMSLICE_PARAMS = [
        Param("layer_height", "float", 0.2, unit="mm", min=0.01, max=2.0, step=0.02,
              group="Layer height", help="Height of every layer after the first."),
        Param("first_layer_height", "float", AUTO, unit="mm", min=0.01, max=2.0, step=0.02,
              allow_auto=True, hint=0.25, group="Layer height",
              help="auto = same as the layer height."),
        Param("merge_shells", "bool", False, label="Merge overlapping shells", group="Mesh repair",
              help="Merge overlapping closed solid shells during slicing instead of treating their overlap as a hole. "
                   "Original STL is unchanged; inspect the resulting layers in Preview."),
    ]

FDMSUPPORT_PARAMS = [
        Param("density", "float", 15.0, unit="%", min=1, max=100, decimals=1, group="Pattern"),
        Param("pattern", "choice", "lines", group="Pattern",
              choices=[("lines", "Lines"), ("grid", "Grid")]),
        Param("xy_distance", "float", 0.8, unit="mm", min=0, decimals=2, group="Distances",
              help="Horizontal gap between support and the model."),
        Param("z_gap_layers", "int", 1, label="Top Z gap (layers)", min=0, max=10, group="Distances",
              help="Empty layers between the top of the support and the overhang."),
        Param("bottom_z_gap_layers", "int", 1, label="Bottom Z gap (layers)", min=0, max=10, group="Distances",
              help="Empty layers between the model and support standing on it (Everywhere / manual "
                   "blocks). Support on the bed starts on the first layer."),
        Param("interface_layers", "int", 2, label="Top interface layers", min=0, max=20, group="Interface",
              help="Dense layers at the top of the support, under the overhang (0 = off)."),
        Param("bottom_interface_layers", "int", 2, label="Bottom interface layers", min=0, max=20,
              group="Interface",
              help="Dense layers at the bottom of the support, where it stands on the model or on the bed "
                   "(0 = off)."),
        Param("interface_density", "float", 70.0, unit="%", min=5, max=100, decimals=1, group="Interface"),
        Param("min_area", "float", 1.0, unit="mm\u00b2", min=0, decimals=2, group="Distances",
              help="Ignore overhang specks smaller than this."),
        Param("line_width", "float", AUTO, unit="mm", min=0.05, max=3, allow_auto=True, hint=0.45,
              group="Pattern", help="auto = nozzle line width."),
    ]

FDMTOPBOTTOM_PARAMS = [
        Param("top_layers", "int", 4, min=0, max=50, group="Shells",
              help="Number of solid top layers (0 = off)."),
        Param("bottom_layers", "int", 4, min=0, max=50, group="Shells",
              help="Number of solid bottom layers (0 = off)."),
        Param("pattern", "choice", "rectilinear", group="Solid fill",
              choices=[("rectilinear", "Rectilinear (alternating 90\u00b0)"),
                       ("lines", "Lines (same direction)"),
                       ("grid", "Grid")]),
        Param("angle", "float", 45.0, unit="\u00b0", min=-180, max=180, decimals=1, group="Solid fill"),
        Param("line_width", "float", AUTO, unit="mm", min=0.05, max=3, allow_auto=True, hint=0.45,
              group="Solid fill", help="auto = wall line width."),
        Param("overlap", "float", 25.0, unit="%", min=-100, max=100, decimals=1, group="Solid fill",
              help="Overlap with the innermost wall (% of line width)."),
        Param("min_length", "float", 0.4, unit="mm", min=0, decimals=2, group="Solid fill"),
    ]
