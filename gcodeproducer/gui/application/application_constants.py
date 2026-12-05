"""Shared application constants and declarative tables."""

from __future__ import annotations

_IMAGES = "*.png *.jpg *.jpeg *.bmp *.gif"
MODEL_FILTER = f"Models (*.stl {_IMAGES});;Meshes (*.stl);;Images as height maps ({_IMAGES})"
WORK_SESSION_VERSION = 2
WORK_SESSION_KEY = "workSession/default"
SESSION_VIEW_KEYS = ("geometry", "layout", "camera")  # parts of a session that are the view, not the work
WORK_SESSION_FILTER = "GCodeProducer work session (*.gcpsession);;JSON (*.json)"

SHOW_OPTIONS = (
    ("show_travel", "Travel / rapid moves", "colors"),
    ("show_retracts", "Retraction points", "colors"),
    ("show_extrude", "Toolpaths", "colors"),
    ("show_material", "Material", "view"),
    ("show_tool", "Tool head", "view"),
    ("show_grid", "Grid", "view"),
    ("dim_lower", "Dim layers below top", "view"),
)

ROTATION_BUTTONS = ((2, -90), (3, 90))

THEME_COLORS = {
    "dark": (45, 47, 52),
    "base": (32, 34, 38),
    "text": (220, 222, 226),
    "highlight": (60, 120, 200),
    "selected": (255, 255, 255),
    "disabled": (120, 120, 120),
}

THEME_ROLES = {
    "Window": "dark",
    "WindowText": "text",
    "Base": "base",
    "AlternateBase": "dark",
    "Text": "text",
    "Button": "dark",
    "ButtonText": "text",
    "ToolTipBase": "base",
    "ToolTipText": "text",
    "Highlight": "highlight",
    "HighlightedText": "selected",
}

THEME_STYLESHEET = (
    "QToolButton#sectionHeader { background: #3a3d44; border: none; border-radius: 3px;"
    "  padding: 3px 6px; text-align: left; font-weight: bold; color: #dde; }"
    "QToolButton#sectionHeader:hover { background: #454952; }"
    "QToolButton#sectionHeader:checked { background: #34557f; color: white; }"
    "QFrame#sectionBody { background: #2b2d32; border-radius: 3px; }"
    "QToolButton#subsectionHeader { background: #33363c; border: none; border-radius: 3px;"
    "  padding: 2px 6px; text-align: left; color: #cdd; }"
    "QToolButton#subsectionHeader:hover { background: #3d4048; }"
    "QToolButton#subsectionHeader:checked { background: #2f3f55; color: #e6ecf5; }"
    "QToolButton#modeButton { background: #34373d; border: 1px solid #44474e; padding: 5px 14px;"
    "  font-weight: bold; color: #ccd; }"
    "QToolButton#modeButton:checked { background: #3c78c8; color: white; border-color: #3c78c8; }"
    "QToolButton#modeButton:disabled { color: #666; }"
    "QPushButton:checked { background: #3c78c8; color: white; border: 1px solid #5a8fd8; }"
)

ACTION_BUTTON_HEIGHT = 34  # Slice / Generate paths and Save G-code
ACTION_BUTTON_STRETCH = (7, 3)  # width share of the two buttons

# Workflow drop-down: (label, choice). "cam2" is the CAM workflow with a two-sided setup.
TWO_SIDED_CHOICE = "cam2"
ROTARY_CHOICE = "cam4"  # the CAM workflow with a setup whose stock turns (4-axis)
LASER_CHOICE = "laser"  # the CAM workflow with a laser setup, on a laser machine
LASER_ROTARY_CHOICE = "laser4"  # and its stock turning
WORKFLOW_CHOICES = (
    ("FDM", "fdm"),
    ("CAM 3D", "cam"),
    ("CAM 3D 2Sided", TWO_SIDED_CHOICE),
    ("CAM 4 Axis", ROTARY_CHOICE),
    ("Laser 3D", LASER_CHOICE),
    ("Laser 4D", LASER_ROTARY_CHOICE),
)
CAM_CHOICES = ("cam", TWO_SIDED_CHOICE, ROTARY_CHOICE, LASER_CHOICE, LASER_ROTARY_CHOICE)
LASER_CHOICES = (LASER_CHOICE, LASER_ROTARY_CHOICE)
ROTARY_CHOICES = (ROTARY_CHOICE, LASER_ROTARY_CHOICE)  # the choices whose stock turns
ROTARY_AXIS_CHOICES = (("A: the stock turns about X", "a"), ("B: the stock turns about Y", "b"))
SIDE_CHOICES = (("Side A (top)", "a"), ("Side B (turned over)", "b"))
FLIP_CHOICES = (("Its X axis (front edge stays at the front)", "x"), ("Its Y axis (left edge stays on the left)", "y"))

SCALE_RANGE = (0.1, 100000)  # %: least and most a model may be scaled along an axis
LIVE_MATERIAL_INTERVAL_MS = 40  # least time between redraws of the material at the playback position
LIVE_MATERIAL_BUDGET_S = 0.03  # most time one redraw may spend replaying cuts; the rest follows on the next
