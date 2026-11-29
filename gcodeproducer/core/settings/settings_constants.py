"""Shared settings constants and declarative tables."""

from __future__ import annotations
import re
from gcodeproducer.core.parameters.param import Param

COLOR_PATTERN = re.compile(r"#[0-9a-f]{6}")

SCHEMA = [
    Param(
        "fdm_min_segment_length",
        "float",
        0.2,
        min=0,
        max=5,
        unit="mm",
        decimals=3,
        group="FDM paths",
        label="Minimum line segment length",
        help="Merge slice contour and print-path segments shorter than this into their neighbours, as long "
        "as no removed point moves more than the maximum deviation. Cuts G-code size and slicing time "
        "on finely tessellated models. 0 keeps every segment.",
    ),
    Param(
        "fdm_max_deviation",
        "float",
        0.02,
        min=0,
        max=1,
        unit="mm",
        decimals=3,
        group="FDM paths",
        label="Maximum path deviation",
        help="How far a simplified contour or print path may move from the sliced model. Points closer "
        "than this to a straight line are removed regardless of segment length. 0 disables simplification.",
    ),
    Param(
        "fdm_travel_simplification",
        "float",
        0.1,
        min=0,
        unit="mm",
        decimals=3,
        group="FDM travel",
        label="Travel waypoint simplification",
        help="Simplify the waypoints used to avoid open spaces. Paths are checked against the original "
        "outline, and detailed waypoints are tried if needed. 0 uses detailed waypoints only.",
    ),
    Param(
        "skip_air_cuts",
        "bool",
        True,
        group="CAM toolpaths",
        label="Remove air cutting",
        help="Start each operation at the first depth that still holds material (estimated from earlier "
        "operations) and drop pocket contours that lie entirely in already-removed material. "
        "Off keeps every requested depth pass.",
    ),
    Param(
        "short_retracts",
        "bool",
        True,
        group="CAM toolpaths",
        label="Short retracts within cleared material",
        help="Between entries, retract only to clearance above the CURRENT material along the travel (from the "
        "material simulation) and rapid down to the entry plane, instead of returning to safe Z and feeding "
        "down through air. Needs allocated stock. Fixtures/clamps are not modelled: turn off if they stand "
        "above the material.",
    ),
    Param(
        "retract_clearance",
        "float",
        1.0,
        min=0.1,
        max=100,
        unit="mm",
        group="CAM toolpaths",
        label="Short retract clearance",
        help="With short retracts, rapid travels pass this far above the highest current material under the "
        "cutter along the move (never above safe Z).",
    ),
    Param(
        "lead_clearance",
        "float",
        0.5,
        min=0.05,
        max=50,
        unit="mm",
        group="CAM toolpaths",
        label="Lead-in start above material",
        help="A lead-in ramp starts this far above the current local material (the tool rapids down to "
        "there). The machine clearance Z still sets the height of short rapid travels.",
    ),
    Param(
        "view_reduce",
        "bool",
        True,
        group="Large models",
        label="Draw large models with fewer triangles",
        help="In the Prepare view a model with more triangles than the limit below is drawn from a reduced copy, "
        "so moving and turning it stays quick. Only the picture: placement, picking, slicing and CAM use the "
        "model as it was loaded.",
    ),
    Param(
        "view_max_triangles",
        "int",
        250_000,
        min=10_000,
        max=20_000_000,
        unit="triangles",
        group="Large models",
        label="Most triangles drawn per model",
        help="The reduced copy has about this many triangles or fewer. Detail smaller than the merged cells "
        "is not drawn (on a 190 mm relief of 2 million triangles, 250,000 gives cells of about 0.45 mm).",
    ),
    Param(
        "process_reduce",
        "bool",
        False,
        group="Large models",
        label="Reduce models when they are loaded",
        help="Merge vertices closer together than the tolerance below as a model is loaded, for slicing and CAM "
        "as well as the picture. Off by default: the surface then deviates from the file by up to the "
        "tolerance, including downwards, so CAM may cut that much into the true model. Applies from the next "
        "time a model is loaded; a CAM setup saved for the model as it was no longer fits it and is cleared.",
    ),
    Param(
        "process_reduce_tolerance",
        "float",
        0.05,
        min=0.001,
        max=5,
        unit="mm",
        decimals=3,
        group="Large models",
        label="Reduction tolerance",
        help="No vertex moves further than this, in the model's own units (before it is scaled). Nothing is "
        "removed until this is about the size of the model's triangles.",
    ),
    Param(
        "stock_resolution",
        "float",
        0.2,
        min=0.02,
        max=5,
        unit="mm",
        group="Material simulation",
        label="Material grid resolution",
        help="Height-field cell size for current-material checks, lead entry heights and the Material display. "
        "Finer grids catch smaller contacts but cost memory/time; the cell limit below can coarsen it.",
    ),
    Param(
        "stock_max_cells",
        "int",
        2_000_000,
        min=10_000,
        max=50_000_000,
        group="Material simulation",
        label="Maximum grid cells",
        help="Upper bound on height-field cells. When width x depth / resolution^2 exceeds it the grid is "
        "coarsened and a warning is issued.",
    ),
    Param(
        "cam_surface_resolution",
        "float",
        0.0,
        min=0,
        max=5,
        unit="mm",
        decimals=3,
        group="CAM planner resolution",
        label="3D surface grid",
        help="Cell size of the model height grid used by Contour. 0 = auto: the material grid "
        "resolution, no coarser than tool diameter / 40 and no finer than 0.05 mm.",
    ),
    Param(
        "cam_surface_tolerance",
        "float",
        0.005,
        min=0.001,
        max=1,
        unit="mm",
        decimals=3,
        group="CAM planner resolution",
        label="3D path tolerance",
        help="Maximum deviation when simplifying Contour paths. Larger values write fewer points "
        "and can leave or remove up to this much more material along the surface.",
    ),
    Param(
        "cam_engagement_step",
        "float",
        0.0,
        min=0,
        max=50,
        unit="mm",
        decimals=3,
        group="CAM planner resolution",
        label="Engagement sample spacing",
        help="Length of each sub-move measured for engagement, feed and material removal on XYZ moves. "
        "0 = auto (half the tool radius, at least the material grid cell). Longer steps plan faster "
        "but average engagement over more distance.",
    ),
    Param(
        "cam_merge_moves",
        "bool",
        True,
        group="CAM planner resolution",
        label="Combine same-condition feed moves",
        help="Write consecutive measured sub-moves of one straight move as a single G1 when phase, feed "
        "and engagement band match. Every sub-move is still measured and removes material.",
    ),
    Param(
        "cam_feed_smoothing",
        "float",
        2.0,
        min=0,
        max=50,
        unit="mm",
        decimals=2,
        group="CAM planner resolution",
        label="Feed smoothing length",
        help="Along a continuous cut, a move shorter than this takes the lowest feed within half this length "
        "on either side, so short stretches do not jump between feeds. Feeds are only lowered. 0 = off.",
    ),
    Param(
        "highlight_conflicts",
        "bool",
        True,
        group="Warnings",
        label="Colour conflicts and collisions",
        help="Recolour flagged moves as Conflict / Collision features in Feature colour mode.",
    ),
    Param(
        "default_material_limit",
        "float",
        0.0,
        min=-1000,
        max=1000,
        unit="mm",
        group="Default operation settings",
        label="Material boundary limit",
        help="Initial value for new operations. Where a pocket region reaches the blank edge, the cutter's outer "
        "edge may travel this far relative to that edge: 0 touches it, -1 leaves 1 mm of material, "
        "+1 lets the tool pass 1 mm beyond it.",
    ),
    Param(
        "default_area_order",
        "choice",
        "area",
        group="Default operation settings",
        label="Area order",
        choices=[("area", "Each area to full depth"), ("depth", "Each depth across all areas")],
        help="Initial order for new operations with separate machining areas. Each area to full depth finishes "
        "one area before moving to the next; each depth visits all areas before stepping down.",
    ),
    Param(
        "default_overcut",
        "float",
        0.0,
        min=0,
        max=1000,
        unit="mm",
        group="Default operation settings",
        label="Overcut",
        help="Initial overcut for new Pocket operations.",
    ),
    Param(
        "preview_show_tool",
        "bool",
        True,
        group="Preview: tool and spindle",
        label="Show the tool",
        help="CAM Preview: draw the cutter at the playback position, from the tool's diameter, type, Flute "
        "length and Stickout length. Without a Stickout length only the flute length is drawn. Needs "
        "Show > Tool head.",
    ),
    Param(
        "preview_show_chuck",
        "bool",
        True,
        group="Preview: tool and spindle",
        label="Show the spindle chuck",
        help="CAM Preview: draw the chuck as a cylinder of the machine's Chuck diameter, its face a tool "
        "stickout above the tip and Chuck stickout tall. Not drawn while the machine has no Chuck "
        "diameter or the tool no Stickout length: its position would be a guess.",
    ),
    Param(
        "preview_flute_color",
        "color",
        "#e8c547",
        group="Preview: tool and spindle",
        label="Flute length colour",
        help="Colour of the cutting length of the tool.",
    ),
    Param(
        "preview_stickout_color",
        "color",
        "#9aa3ad",
        group="Preview: tool and spindle",
        label="Stickout colour",
        help="Colour of the tool between its flute length and the chuck's face.",
    ),
    Param(
        "preview_chuck_color",
        "color",
        "#4f6fa8",
        group="Preview: tool and spindle",
        label="Spindle colour",
        help="Colour of the spindle chuck.",
    ),
    Param(
        "preview_tool_transparency",
        "float",
        25.0,
        min=0,
        max=95,
        unit="%",
        decimals=0,
        step=5,
        group="Preview: tool and spindle",
        label="Tool transparency",
        help="0 % draws the tool solid; higher values let the toolpath and material show through it.",
    ),
    Param(
        "preview_chuck_transparency",
        "float",
        55.0,
        min=0,
        max=95,
        unit="%",
        decimals=0,
        step=5,
        group="Preview: tool and spindle",
        label="Spindle transparency",
        help="0 % draws the chuck solid; higher values let the toolpath and material show through it.",
    ),
]

# Preferences that only change how the Preview is drawn: changing them does not make the G-code out of date.
DISPLAY_ONLY = (
    "view_reduce",
    "view_max_triangles",
    "process_reduce",
    "process_reduce_tolerance",
    "preview_show_tool",
    "preview_show_chuck",
    "preview_flute_color",
    "preview_stickout_color",
    "preview_chuck_color",
    "preview_tool_transparency",
    "preview_chuck_transparency",
    "highlight_conflicts",
)

MESSAGES = {
    "cam_warnings": "CAM material / engagement warnings after generation",
    "fdm_mesh_warnings": "FDM mesh warnings after slicing",
    "cam_stale_export": "Confirm saving out-of-date G-code (unchecked: save without asking)",
    "cam_warnings_export": "Confirm exporting with CAM warnings (unchecked: export without asking)",
    "cannot_slice": "Cannot slice / generate (setup error)",
    "slice_failed": "Slicing / generation failed",
    "auto_generate_failed": "Automatic support generation failed",
    "import_failed": "Model import failed",
    "session_import_failed": "Work session import failed",
    "session_export_failed": "Work session export failed",
    "setup_left_out": "Saved setup or session not read in full",
    "no_model": "No model loaded",
    "no_machine": "No machine for this workflow",
    "outside_volume": "Model outside the build volume (unchecked: continue without asking)",
    "plate_overlap": "Models may overlap (unchecked: continue without asking)",
    "plate_full": "No free plate space",
    "model_in_use": "Model is referenced by a CAM operation",
    "delete_reference": "Confirm deleting reference geometry (unchecked: delete without asking)",
    "settings_save_failed": "Settings could not be saved",
    "opengl": "OpenGL errors",
}

DEFAULTS = {p.name: p.default for p in SCHEMA}

DEFAULTS["messages"] = {key: True for key in MESSAGES}
