"""Shared rendering constants and declarative tables."""

from __future__ import annotations

import numpy as np
from PyQt6.QtCore import Qt

from gcodeproducer.core.gcode.toolpath import CUT, EXTRUDE, RAPID, TRAVEL

CAMERA_VIEW_KEYS = ("iso", "top", "front", "right")
CAMERA_VIEWS = tuple((name.title(), name) for name in CAMERA_VIEW_KEYS)
CAMERA_SHORTCUTS = dict(zip((Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3, Qt.Key.Key_4), CAMERA_VIEW_KEYS))

CAM_PICK_HINTS = {
    "tab_remove": "CAM: click a tab rail to remove • Esc = navigate",
    "sketch_move": "CAM: click the new center of the selected reference • Esc = done",
    "sketch_resize": "CAM: click a new rim point / corner of the selected reference • Esc = done",
    "sketch_modifier": "Infill modifier: click two points on the drawing plane, then click the top • Esc = done",
}
CAM_PICK_PREFIX_HINTS = (
    ("tab", "CAM: click side walls to place holding tabs to the material edge • Esc = navigate"),
    (
        "sketch_draw_pins",
        "CAM: registration pins • click a corner of the pin box (it is centred on the stock), "
        "then click to set the pin size • Esc cancels",
    ),
    ("sketch_", "CAM: draw reference on XY plane • click two points • Esc cancels"),
    ("reference_", "CAM: select reference geometry • Esc = navigate"),
    ("stock_", "CAM: select material {suffix}s • Esc = navigate"),
)

DEFAULT_RECT = (0.0, 0.0, 220.0, 220.0, 250.0)

MODEL_COLOR = (0.30, 0.58, 0.92)

REFERENCE_COLOR = (0.1, 0.85, 1.0, 1.0)
REFERENCE_SELECTION_COLOR = (1.0, 0.25, 1.0, 1.0)
REFERENCE_FOCUS_COLOR = (0.3, 1.0, 0.15, 1.0)  # bright lime: Reference geometry pane selection
REFERENCE_SELECTION_FILL = (1.0, 0.1, 0.8, 0.35)
REFERENCE_FOCUS_FILL = (0.3, 1.0, 0.15, 0.5)
MODIFIER_COLOR = (1.0, 0.55, 0.1, 1.0)  # orange: FDM infill modifier volumes (Model > Infill modifiers)
REFERENCE_ANCHOR_OFFSETS = ((-0.5, 0, 0), (0.5, 0, 0), (0, -0.5, 0), (0, 0.5, 0))

MATERIAL_SELECTION_COLOR = (0.15, 1.0, 0.35, 1.0)
MATERIAL_SELECTION_FILL = (0.15, 1.0, 0.35, 0.2)

OVERHANG_COLOR = (0.92, 0.30, 0.26)

OUTSIDE_COLOR = (0.95, 0.62, 0.20)

BLOCK_COLOR = (0.25, 0.85, 0.45)

BLOCK_SEL_COLOR = (1.0, 0.85, 0.2)

BLOCK_DEL_COLOR = (1.0, 0.25, 0.25)

# Place blocks: the block a click would place, and the square on the bed where it would place none (BlockPreview):
# the Settings colour of each (name, default), the faces' opacity (share), and how far above the bed the square is
# drawn so the bed does not hide it (mm).
PREVIEW_COLORS = {"block": ("support_preview_color", "#ff69b4"), "miss": ("support_miss_color", "#ff3030")}
PREVIEW_BLOCK_ALPHA = 0.35
PREVIEW_MISS_LIFT = 0.05

_BOX_FACES = [
    (0, 1, 2),
    (0, 2, 3),
    (4, 6, 5),
    (4, 7, 6),
    (0, 4, 5),
    (0, 5, 1),
    (1, 5, 6),
    (1, 6, 2),
    (2, 6, 7),
    (2, 7, 3),
    (3, 7, 4),
    (3, 4, 0),
]

_BOX_EDGES = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]


# A solid lit from the camera, its facets shaded from the surface itself (no normals stored): the
# tool and chuck drawn at the playback position.


# Parts of the tool drawn at the playback position: (solid, colour preference, transparency preference,
# preference that switches it on), drawn in this order (furthest from the tip first).
TOOL_PARTS = (
    ("chuck", "preview_chuck_color", "preview_chuck_transparency", "preview_show_chuck"),
    ("stickout", "preview_stickout_color", "preview_tool_transparency", "preview_show_tool"),
    ("flute", "preview_flute_color", "preview_tool_transparency", "preview_show_tool"),
)


COLOR_MODES = [
    ("feature", "Feature type"),
    ("type", "Move type"),
    ("speed", "Speed / feed"),
    ("layer", "Layer"),
    ("changes", "Changes"),
    ("operation", "Operation (CAM)"),
    ("engagement", "Tool engagement (CAM)"),
    ("power", "Laser power"),
]
# The modes offered in the View pane's Color by list, in order.
COLOR_BY = ("feature", "type", "speed", "layer", "engagement", "power")
# The modes that belong to one kind of work only ("cutter": CAM with a cutter; "laser"); the rest are for all.
COLOR_MODE_WORK = {"engagement": "cutter", "power": "laser"}
# How each mode colours a move: the ViewState method; the legend shown with it (Speed's is worked out from the
# feeds); and the modes whose travel and rapids keep their own colours instead of the travel and rapid colours.
COLORINGS = {
    "feature": "by_feature",
    "type": "by_type",
    "speed": "by_speed",
    "layer": "by_layer",
    "operation": "by_operation",
    "engagement": "by_share",
    "power": "by_share",
    "changes": "by_change",
}
COLOR_LEGENDS = {
    "engagement": "Estimated radial engagement: blue = 0%, red = 100%. Full slots are hand-neutral.",
    "power": "Laser power: blue = off \u2026 red = the operation's Max power. Moves are drawn at the bottom of what "
    "they burn: the pass's depth, or the model where it is above that.",
    "layer": "Layer: blue = first \u2026 red = last",
}
OWN_TRAVEL_COLORS = ("type", "changes")

KIND_COLORS = {EXTRUDE: (1.0, 0.55, 0.15), TRAVEL: (0.35, 0.65, 1.0), CUT: (1.0, 0.75, 0.2), RAPID: (1.0, 0.25, 0.25)}

TRAVEL_COLOR = (0.35, 0.65, 1.0)

RAPID_COLOR = (1.0, 0.3, 0.3)

CHANGED_COLOR = (1.0, 0.1, 0.9)

UNCHANGED_COLOR = (0.42, 0.42, 0.45)

_RAMP = np.array([[0.1, 0.2, 0.9], [0.0, 0.8, 0.9], [0.1, 0.85, 0.2], [1.0, 0.9, 0.0], [1.0, 0.15, 0.1]], np.float32)

HIGHLIGHT_PASSES = ((False, 0.35), (True, 1.0))

CAMERA_ANGLES = {
    "iso": (-60, 35),
    "top": (-90, 89.9),
    "bottom": (-90, -89.9),
    "front": (-90, 0),
    "back": (90, 0),
    "left": (180, 0),
    "right": (0, 0),
}

ROTARY_MARK_COLOUR = (0.2, 0.9, 1.0, 1.0)  # the turning axis of 4-axis work, marked on the stock

# The Prepare viewer's modes, first first: what it says in each (cam_pick_mode: worked out from what is picked),
# and what Esc does in each (ViewerModes): ("call", method, arguments) or ("emit", signal, arguments) steps.
VIEWER_HINTS = (
    ("pick_seam", "Click the bed to set the perimeter seam target \u2022 Esc cancels"),
    ("empty", "Import a model (Ctrl+O) or drop an STL here"),
    ("cam_pick_mode", ""),
    ("place_on_face", "Click a face of the model to place it on the bed  (Esc = cancel)"),
    ("place_block", "Click the bed or the model to place a support block  \u2022  Esc = done"),
    ("remove_block", "Click a support block to remove it  \u2022  Esc = done"),
)
VIEWER_ESCAPES = (
    (("pick_seam",), (("call", "set_seam_pick", (False,)),)),
    (("cam_pick_mode",), (("call", "set_cam_mode", ("",)), ("emit", "camSelectionExited", ()))),
    (("place_on_face",), (("emit", "faceClicked", (None,)),)),
    (("place_block", "remove_block"), (("emit", "placeModeExited", ()),)),
)
