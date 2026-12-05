"""Shared editor choices and operation-override bindings."""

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

STAGE_SUMMARY_TEMPLATES = {
    "fdm_perimeters": "{perimeters} loops",
    "fdm_top_bottom": "top {top_layers}, bottom {bottom_layers}",
    "fdm_infill": "{density:g}% {pattern}",
    "fdm_support": (
        "{density:g}% {pattern}, gap {z_gap_layers}/{bottom_z_gap_layers}, "
        "interface {interface_layers}/{bottom_interface_layers}"
    ),
    "fdm_emit": (
        "walls {outer_wall_speed:g}/{inner_wall_speed:g}, infill {infill_speed:g}, travel {travel_speed:g} mm/s"
    ),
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

OPERATION_SIDES = ("outside", "inside", "middle")

CLEARING_STRATEGIES = (
    ("Wall-parallel contours", "contour"),
    ("Raster lines X", "raster_x"),
    ("Raster lines Y", "raster_y"),
    ("Adaptive clearing", "adaptive"),
)
CUTTING_STRATEGIES = {
    "pocket": CLEARING_STRATEGIES,
    "contour": (
        ("Wall-parallel contours", "wall_parallel"),
        ("Raster lines X", "raster_x"),
        ("Raster lines Y", "raster_y"),
        ("Spiral from the centre", "spiral"),
    ),
}

# Contour in 4-axis work, by turning axis: (label, value) of its two strategies.
ROTARY_CUTTING_STRATEGIES = {
    "a": (("Raster around A (a spiral)", "around"), ("Raster along X", "along")),
    "b": (("Raster around B (a spiral)", "around"), ("Raster along Y", "along")),
}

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
ROTARY_TAB_DIRECTIONS = {
    "auto": "Towards the nearer end",
    "+x": "To the +X end",
    "-x": "To the -X end",
    "+y": "To the +Y end",
    "-y": "To the -Y end",
}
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

# The operation kinds of 4-axis work that have 4-axis choices (RotaryRow).
ROTARY_KINDS = ("contour", "pocket")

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
