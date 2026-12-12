"""Shared editor choices and operation-override bindings."""

from gcodeproducer.core.cam.cam_constants import AREA_KINDS, KINDS, KINDS_OF, WORK_MODES

REFERENCE_DRAW_MODES = (
    ("Circle — center then rim", "circle", "center", "center", "point on the circle"),
    ("Circle — diameter endpoints", "circle", "edge", "first diameter endpoint", "opposite diameter endpoint"),
    ("Rectangle — center then corner", "rectangle", "center", "center", "corner"),
    ("Rectangle — opposite corners", "rectangle", "edge", "first corner", "opposite corner"),
    ("Line — two endpoints", "line", "edge", "first endpoint", "second endpoint"),
    (
        "Registration pins — box about the stock centre, then pin size",
        "pins",
        "center",
        "a corner of the pin box",
        "the pin size",
    ),
)

REFERENCE_MODES = {
    "draw": ("Draw", "Draw a new shape with two clicks in the Prepare view. Click again or press Esc to stop."),
    "move": ("Move", "Click a new center for the selected shape (on its own Z plane). Click again or Esc to stop."),
    "resize": (
        "Resize",
        "Click a new rim point (circle), corner (rectangle) or end (line) for the selected "
        "shape; the center stays. Click again or Esc to stop.",
    ),
}

REFERENCE_HINTS = {
    "idle": "Draw shapes on an XY plane, then pick them in an operation with Select edges/faces. "
    "Select a shape to move or resize it.",
    "move": "Click the new center.",
    "resize": "Click a new rim point / corner / end.",
    "leave": "Esc or the highlighted button ends this tool.",
    "edge_on": "The drawing plane is edge-on or behind the camera; change the view and click again.",
    "no_stock": "Registration pins are centred on the stock: allocate it first (Auto \u2014 fit material to part).",
}

RATE_FIELDS = {
    "rpm": ("Spindle RPM", 100000, "unlock_rpm", "rpm"),
    "feed": ("Normal cut base feed", 50000, "unlock_feed", "mm/min"),
    "lead_feed": ("Lead-in base feed", 50000, "unlock_lead_feed", "mm/min"),
    "plunge_feed": ("Plunge feed", 50000, "unlock_plunge_feed", "mm/min"),
}

# The value beside a percentage box (what the percentage comes to) is given at least this width (px), so the boxes
# of a form stay in a column as the values change.
DERIVED_LABEL_WIDTH = 96

STAGE_SUMMARY_TEMPLATES = {
    "fdm_perimeters": "{perimeters} loops",
    "fdm_top_bottom": "top {top_layers}, bottom {bottom_layers}",
    "fdm_infill": "{density:g}% {pattern}",
    "fdm_support": (
        "{density:g}% {pattern}, gap {z_gap_layers}/{bottom_z_gap_layers}, "
        "interface {interface_layers}/{bottom_interface_layers}"
    ),
    "fdm_emit": ("print {print_speed:g}, travel {travel_speed:g} mm/s"),
}

DEPTH_SOURCES = (
    ("Model top + offset", "top"),
    ("Model bottom + offset", "bottom"),
    ("Absolute Z", "absolute"),
    ("Selected geometry + offset", "geometry"),
    ("Material surface + offset", "stock_top"),
    ("Machining selection + offset", "selection"),
)

PICK_MODES = (("Navigate / place model", ""), ("Select faces", "face"), ("Select edges", "edge"))

DEPTH_ROWS = (("start", "Start Z"), ("end", "End Z"))

CUT_DIRECTIONS = (("Climb", "climb"), ("Conventional", "conventional"), ("Meander", "meander"))
# Operations whose cutting direction can be unlocked. For raster lines Meander cuts them both ways,
# joined without lifting; Climb and Conventional cut every line one way.
DIRECTED_KINDS = ("pocket", "profile", "contour")

ENGAGEMENT_CONTROLS = (
    ("low_engagement_feed", "HSM"),
    ("standard_engagement_feed", "Cut"),
    ("high_engagement_feed", "High engagement"),
    ("slotting_feed", "Slot"),
    ("lead_in_feed_modifier", "Lead-in"),
    ("plunge_feed_modifier", "Plunge"),
)
# Engagement feeds whose blank (0) value is the machine's default; the rest inherit the tool's.
MACHINE_FEED_DEFAULTS = ("high_engagement_feed", "slotting_feed", "plunge_feed_modifier")

TAB_DIRECTIONS = (
    ("Outward from side wall", "auto"),
    ("To +X edge", "+x"),
    ("To -X edge", "-x"),
    ("To +Y edge", "+y"),
    ("To -Y edge", "-y"),
)

# 4-axis work: the same choices, for a rod on the turning axis running to an end of the stock.
ROTARY_TAB_DIRECTIONS = (  # the same directions, as a rod on the turning axis runs
    ("Towards the nearer end", "auto"),
    ("To the +X end", "+x"),
    ("To the -X end", "-x"),
    ("To the +Y end", "+y"),
    ("To the -Y end", "-y"),
)
TAB_STATUS = (
    "Click a side wall to place a rail to an X/Y material edge. "
    "Width/height/direction also set the next tab. Esc leaves placement."
)
ROTARY_TAB_STATUS = (
    "4-axis: click the part where it should stay joined to the stock (an end of it): a rod on the turning axis "
    "runs from there to the end of the stock. Width is the rod's diameter. Esc leaves placement."
)

TEMPLATE_BLOCK_SNIPPETS = (
    ("{if ...}{endif} block", "{if chamber_temp > 0}\n{endif}"),
    ("{if ...}{else}{endif} block", "{if heated_chamber}\n{else}\n{endif}"),
)

STOCK_FIELDS = (
    ("density", "Density", 0, 100, "g/cm³"),
    ("margin", "Auto margin (sides / bottom)", 0, 1000, "mm"),
    ("x", "Minimum X", -10000, 10000, "mm"),
    ("y", "Minimum Y", -10000, 10000, "mm"),
    ("top", "Surface Z", -10000, 10000, "mm"),
    ("width", "Width X", 0, 10000, "mm"),
    ("depth", "Depth Y", 0, 10000, "mm"),
    ("height", "Thickness Z", 0, 10000, "mm"),
)

STOCK_SHAPE_CHOICES = (("Block", "block"), ("Round bar", "cylinder"))
# A round bar of 4-axis work, by turning axis: (the size shown as its Diameter, the size that follows it).
STOCK_ROUND_FIELDS = {"a": ("depth", "height"), "b": ("width", "height")}
STOCK_INFO = (
    "Auto keeps the stock surface at Z0 (or above a raised part), "
    "adds margin on each XY side and beneath the part. "
    "Density is descriptive; the machining category selects per-tool SFM, chip load and axial defaults."
)
STOCK_ROTARY_INFO = (
    "4-axis: the stock turns about the middle of its cross-section, wherever it is put; the axis is marked "
    "by a circle on each end. Auto centres the stock on the model and adds the margin all round. "
    "Density is descriptive; the machining category selects per-tool SFM, chip load and axial defaults."
)

SECTION_BODY_MARGINS = (6, 4, 4, 6)
SECTION_STATE_PREFIX = "sections/"


# Reference geometry: Snap to grid (the size field and its default; off until checked).
SNAP_DEFAULT_MM = 1.0
SNAP_RANGE_MM = (0.001, 1000.0)

EDGES_FIRST_TIP = (
    "4-axis Contour (Raster around): the outer passes, where material stands only part of the way round (the "
    "corners of a block), are cut in lines along the turning axis at just those angles, where that is clearly "
    "quicker than turning the stock round through air. Off: every pass is the spiral."
)

INDEX_TIP = (
    "4-axis Pocket: the stock is turned to one angle and held there while X, Y and Z move. Checked: turned so "
    "the picked face faces straight up. Unchecked: held at the angle entered."
)


REACH_TIP = (
    "4-axis Contour: where the cutter over the turning axis cannot get down to the model (beside a steep face, in "
    "a crevice), it moves to the side in Y (X for B), upright, sliding in from where it fits, and back again; the "
    "stock turns to suit. Only where that gets it noticeably lower, never further to the side than this nor than "
    "the stock reaches, eased in and out. Made by Raster around only."
)

# Tooltips of the laser settings of an operation (LaserRow).
LASER_TIPS = {
    "depth": "How deep one pass burns. With a Z axis the head goes down by this before each pass; without one "
    "the beam is taken to be wider at each pass's depth, by its focal angle.",
    "passes": "How many times the paths are burnt, each pass a depth of cut deeper. Contour: the most passes; "
    "0 = as many as the model's depth needs.",
    "power": "Percent of the machine's full power. A Contour burns with this where the model is a whole depth "
    "of cut below the pass, with nothing where the pass above already reached the model, and with the share "
    "between.",
    "feed": "How fast the beam moves while burning (no faster than the machine's Max feed).",
    "distance": "Between neighbouring lines of a Pocket or a Contour. The beam's width fills a Pocket solid; "
    "wall contours can be no further apart than that.",
    "air": "Switch the machine's air assist on for this operation (if the machine has it).",
    "model_only": "Pocket and Contour: unchecked, the whole selected area is burnt, and where no model is under "
    "the beam every pass burns at full power. Checked, the beam is off there: only over the model.",
}

# Tooltips of the Arc boxes beside Lead-in and Lead-out (LeadArcs), in that order.
LEAD_ARC_TIPS = (
    "Lead in by an arc that meets the path tangent to it, with the lead length (the cutter's diameter unless "
    "one is entered) as its radius, where the drop onto the path fits in that arc. Unchecked, or where it does "
    "not fit: a straight ramp at the Lead-in angle.",
    "Lead out by an arc off the path, with the lead length as its radius, where the way out is at least that "
    "long. Unchecked, or where it is shorter: a straight ramp at the Lead-out angle.",
)

# The Operation pane: which rows show, by row (a name the CAM editor knows the row's widgets by): the kinds of
# work that have it, the operation kinds (None: every kind), and an Operation flag that must be set as well.
CUTTER_WORK = tuple(dict.fromkeys(mode.offers for mode in WORK_MODES.values() if not mode.laser))  # cam, cam4
LASER_WORK = tuple(dict.fromkeys(mode.offers for mode in WORK_MODES.values() if mode.laser))  # laser, laser4
OPERATION_ROWS = {
    "area_order": ((), None, None),  # decided by the operation (a model-limited Pocket works each depth at once)
    "side": (CUTTER_WORK + LASER_WORK, ("profile",), None),
    "overcut": (CUTTER_WORK + LASER_WORK, ("pocket",), None),
    "limit_by_model": (CUTTER_WORK, ("pocket",), None),
    "follow_surface": (CUTTER_WORK, ("pocket",), "limit_by_model"),
    "stay_down": (CUTTER_WORK, None, None),
    "cutter": (CUTTER_WORK, None, None),  # every row of CutterRows
    "selection_depths": (CUTTER_WORK, AREA_KINDS, None),
    "rotary": (("cam4",), KINDS_OF["cam4"], None),
    "laser": (LASER_WORK, None, None),
}
# And which rows are enabled where they show, by row: (operation kind, strategy or None: any) pairs.
OPERATION_ENABLED = {
    "material_limit": tuple((kind, None) for kind in AREA_KINDS),
    "stepover": tuple((kind, None) for kind in AREA_KINDS),
    "side": (("profile", None),),
    "direction": tuple((kind, None) for kind in ("pocket", "profile", "contour")),
    "feeds": tuple((kind, None) for kind in KINDS if kind != "drill"),
    "stay_down": (("pocket", "wall_parallel"), ("pocket", "adaptive"), ("contour", None)),
}
# What a new operation starts with besides its kind's own defaults (Operation) and those from Settings and its
# tool (CAMEditor.add_operation), by (kinds of work, operation kind or None: every kind), applied in this order.
NEW_OPERATIONS = (
    (CUTTER_WORK, "pocket", {"limit_by_model": True}),
    (LASER_WORK, None, {"auto_stepdown": False, "stepdown": 0.1, "limit_by_model": False}),
    (LASER_WORK, "contour", {"laser.passes": 0}),  # as many passes as the model needs
    (LASER_WORK, "profile", {"side": "middle"}),  # on the line: an engraving
)

# Tooltips of the cutter's rows (CutterRows).
CUTTER_TIPS = {
    "stepover": "Distance between neighbouring passes, as a percentage of the cutter diameter. With Adaptive "
    "clearing it is the engagement limit instead: the most of the cutter's width (measured square to its travel) "
    "any cut may engage; the spacing of the passes follows from the material. Does not apply to the lead-in.",
    "stock": "Pocket/Profile: radial material left on walls/islands. Contour: axial stock above the surface.",
    "use_reference": "Use the selected reference row (or last viewport pick) as a live height reference, with an "
    "offset",
    "selection_depths": "Start at the highest selected face/edge Z; end at the lowest. Replaces both depth "
    "definitions. With 'Remove air cutting' (Settings) the start also drops below material removed by earlier "
    "operations.",
    "depth_of_cut": "Override this operation's axial depth per pass in mm. Unchecked uses the tool/material "
    "Slot/Pocket/Profile axial default. Tool Max depth/pass still caps the request.",
    "direction_override": "Unchecked inherits the machine cutting direction. Checked overrides it for this operation.",
    "direction": "M3: choose hand from remaining material. A full-width first slot has no unique climb/"
    "conventional hand. Raster lines: Meander cuts them both ways, joined without lifting; Climb and Conventional "
    "cut every line the same way.",
    "lead_in": "Ramp along the path (helix around a closed path, zigzag along an open one) when an entry meets "
    "remaining material: on every entry, only the first entry of each layer (depth), or never (entries then plunge "
    "at the plunge feed). Already-clear entries never ramp. The same rule for flat and surface-following paths.",
    "lead_out": "After cutting, follow an already-cut part of the path before retracting: on every exit, only the "
    "last exit of each layer, or never. Retracts instead where remaining material makes the exit uncertain.",
    "lead_angle": "Maximum descent angle of the lead-in ramp. Shallower angles need more horizontal travel.",
    "lead_out_angle": "The lead-out leaves by an arc off the path (its radius the lead length). Where the way out "
    "is shorter than that arc it climbs at this angle instead; 0 keeps it level.",
    "low_engagement_feed": "HSM = low horizontal (radial) engagement. ",
    "lead_in_feed_modifier": "Lead-in ramps, arcs and lead-outs. ",
    "plunge_feed_modifier": "Straight down into material; steeper descents blend toward it. ",
    "engagement_feed": "100% is base tool feed; values above 100% increase it, subject to machine max feed. "
    "Unlocked lead-in / plunge feeds above override these.",
    "engagement_note": "Approximate remaining-material estimate, not machine telemetry. Full slots have no unique "
    "cutting hand.",
}

# Model > Infill modifiers (FDM): the view tool and what the pane says at each step of drawing.
MODIFIER_MODE = "sketch_modifier"  # the view's pick mode while drawing (hover rays go to the pane)
MODIFIER_MIN_SIZE = 0.1  # mm: smallest width, depth or height a modifier is drawn or typed with
MODIFIER_HINTS = {
    "idle": "Draw a rectangle or circle on the drawing plane, then raise it: inside it the model gets "
    "this infill (100 % solid, 0 % empty).",
    "first": {"rectangle": "Click a corner", "circle": "Click the centre"},
    "second": {"rectangle": "Click the opposite corner", "circle": "Click a point on the rim"},
    "height": "Move up or down and click to set the top.",
    "leave": "Esc or Draw ends drawing.",
    "edge_on": "The drawing plane is edge-on or behind the camera; turn the view and click again.",
}
