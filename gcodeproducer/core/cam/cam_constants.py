"""Shared cam constants and declarative tables."""

from __future__ import annotations
import math

from gcodeproducer.core.cam.work_mode import WorkMode
from gcodeproducer.core.workflows.workflows_constants import CAM, LASER

KINDS = ("pocket", "profile", "drill", "contour")

# Which of a tool's per-material axial depths (``<material>_<name>_axial``, % of diameter) each kind takes
# while its depth of cut is automatic. Profile takes its own whatever its side; Drill takes Pocket's for now.
AXIAL_DEPTHS = (("pocket", 25.0), ("profile", 40.0), ("contour", 15.0))  # (name, default %)
AXIAL_DEPTH_FOR = {"pocket": "pocket", "profile": "profile", "contour": "contour", "drill": "pocket"}
V_ANGLE_TOOLS = ("vbit", "engraver")  # tool types whose V angle shapes the cutter (preview, material); others ignore it
KIND_LABELS = {"pocket": "Pocket", "profile": "Profile", "drill": "Drill", "contour": "Contour"}
# Profile: which side of the selected edge the cutter runs on. Middle follows the edge itself (a slot
# along it, or an engraving) and is the only side an open edge allows.
PROFILE_SIDES = ("outside", "inside", "middle")
PROFILE_SIDE_LABELS = (("Outside", "outside"), ("Inside", "inside"), ("Middle", "middle"))  # (label, key)

# Registration pins: the corners of the box centred on the stock, in the order the four circles are kept.
PIN_CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
SIDES = ("a", "b")  # two-sided machining: the side shown, planned and exported
FLIP_AXES = ("x", "y")  # the stock is turned over about its X or its Y axis for Side B

# Operations that work an area: their depths can come from the selection, and a flat selection
# starts at the material surface. Contour is always limited by the model surface (3-axis, no
# undercuts); Pocket is when its "Limit by the model surface" is on (Operation.limit_by_model).
AREA_KINDS = ("pocket", "contour")
# The kinds of work of the CAM workflow, in the Workflow box's order (CAMSetup.mode). Two-sided work offers
# CAM 3D's operations; the others their own (CAMSetup.work, the key of KINDS_OF and STRATEGIES_OF).
WORK_MODES = {
    mode.key: mode
    for mode in (
        WorkMode("cam", "CAM 3D", "cam", laser=False, turning=False, two_sided=False, machine_workflow=CAM),
        WorkMode("cam2", "CAM 3D 2Sided", "cam", laser=False, turning=False, two_sided=True, machine_workflow=CAM),
        WorkMode("cam4", "CAM 4D", "cam4", laser=False, turning=True, two_sided=False, machine_workflow=CAM),
        WorkMode("laser", "Laser 3D", "laser", laser=True, turning=False, two_sided=False, machine_workflow=LASER),
        WorkMode("laser4", "Laser 4D", "laser4", laser=True, turning=True, two_sided=False, machine_workflow=LASER),
    )
}
# The operation kinds each kind of work has, in the order of KINDS (the order they are listed in).
KINDS_OF = {
    "cam": ("pocket", "profile", "drill", "contour"),
    "cam4": ("pocket", "contour"),
    "laser": ("pocket", "profile", "contour"),
    "laser4": ("contour",),
}
# Cutting strategies: what each is called ({axis}: the turning axis's letter, {along}: the axis it lies along).
STRATEGY_LABELS = {
    "wall_parallel": "Wall-parallel contours",
    "raster_x": "Raster lines X",
    "raster_y": "Raster lines Y",
    "spiral": "Spiral from the centre",
    "adaptive": "Adaptive clearing",
    "around": "Raster around {axis}",
    "along": "Raster along {along}",
}
# The strategies each kind of work cuts each operation kind with, in the order they are listed: the first is the
# one a new operation gets. One order everywhere: contours, lines X, lines Y, spiral, adaptive; around, along.
# A kind not named has no strategies. (A 4-axis Pocket holds the stock still: it is cut as a three-axis one.)
STRATEGIES_OF = {
    ("cam", "pocket"): ("wall_parallel", "raster_x", "raster_y", "adaptive"),
    ("cam", "contour"): ("wall_parallel", "raster_x", "raster_y", "spiral"),
    ("cam4", "pocket"): ("wall_parallel", "raster_x", "raster_y", "adaptive"),
    ("cam4", "contour"): ("around", "along"),
    ("laser", "pocket"): ("wall_parallel", "raster_x", "raster_y"),
    ("laser", "contour"): ("wall_parallel", "raster_x", "raster_y", "spiral"),
    ("laser4", "contour"): ("around", "along"),
}
# Every strategy an operation kind can have in any kind of work (what a saved operation may hold), the first
# being the one an operation made without one gets. Other kinds have none.
STRATEGIES = {
    "pocket": ("wall_parallel", "raster_x", "raster_y", "adaptive"),
    "contour": ("wall_parallel", "raster_x", "raster_y", "spiral", "around", "along"),
}

SURFACE_TOLERANCE = 1e-3  # mm: model material this far above a level blocks the cutter at that level
SHADOW_SEAL = 1e-5  # mm: closes hairline gaps between projected triangles
# ModelShadow merges the triangles of a band along shared edges when there are at least this many and
# the merged area equals their summed area to this share (no overlaps). Set on the cat-paw relief
# (2 million triangles, 266,000 in one band): 0.55 s instead of 5 s, identical outline.
SHADOW_COVERAGE_LEAST = 2000
SHADOW_COVERAGE_AREA = 1e-9
# Operation outputs are drawn from exact cutter sweeps up to this many; a longer program is drawn from the
# material grid instead. Set on the same part: 300,000 sweeps took 97 s to section for a picture.
HYBRID_MAX_SWEEPS = 120_000
SURFACE_REUSE_MIN_POINTS = 16  # cache simplification only for longer spans
SURFACE_SIMPLIFY = 0.005  # mm: 3D polyline simplification tolerance
CONTOUR_CORNER_STEPOVER = 70  # %: above this, contours a stepover apart leave a pip at a square corner (1/sqrt 2)
CONTOUR_STEP_ACROSS = 2.5  # stepovers: staying down, the furthest a straight step to the next contour may be
SPIRAL_ON_WALL = 1e-4  # mm: a spiral stretch ends on an edge of the area when this close to it
SURFACE_WALL_SLOPE = 5.0  # Contour rises/descends vertically where the cutter climbs steeper than this
# The most points or moves one operation may plan, by what plans them (count): beyond it the operation is refused
# with "too many ..." (raise the stepover or line distance, or reduce the area). One value for each; all 8 M (a
# 190 mm square spiral 0.1 mm apart is 3.6 M). Memory grows with them: about 100 bytes a point while planning.
MAX_MOVES = {
    "contour": 8_000_000,  # a three-axis Contour's band, and a model-limited Pocket's: surface samples
    "pocket": 8_000_000,  # a Pocket's wall-parallel contours: vertices
    "rotary": 8_000_000,  # a 4-axis Contour: points of all its passes
    "laser": 8_000_000,  # one pass of a laser Contour: moves
}
# Working arrays are filled this many cells or samples at a time (a few hundred MB at most). How much is worked at
# once, not a limit on an operation: those are MAX_MOVES.
ARRAY_BATCH = 2_000_000
MATERIAL_MAX_CELLS = 2_000_000  # the material grid's cells, unless Settings say otherwise ("Maximum grid cells")
DROP_BATCH_CELLS = ARRAY_BATCH  # grid cells rasterised in one array operation
SURFACE_MOVE_STEP_RADIUS = 0.5

# cut_contact: the one measurement of how a moving cutter meets material
CONTACT_STEP_SHARE = 0.25  # a move is measured every this share of the cutter radius
CONTACT_CHUNK = 6.0  # mm of path measured against one local clip of the stock
CONTACT_ARC_SAMPLES = 64  # points tested along the forward half of the edge over height-field material
CONTACT_FLOOR = 0.01  # least width a move that touches material reads: it is never called air

ADAPTIVE_ENGAGEMENT_BATCH_DIAMETERS = 4.0
SLOT_ADVANCE_REACH = 3.0  # cutter radii to each side searched for the stock a full-width cut advances into
SLOT_ADVANCE_SHARE = 0.2  # least imbalance between the sides (or of the next path's points) that decides it
SLOT_ADVANCE_SAMPLES = 48  # points of the next path asked which side of the slot they lie on
HYBRID_BLOCK_MM = 0.5
HYBRID_TILE_MM = 4.0
HYBRID_SECTION_TOLERANCE = 0.005
HYBRID_DISPLAY_LEVELS = 12
HYBRID_PROFILE_BANDS = 12


# 4-axis work: the stock turns about a line through the middle of its cross-section.
ROTARY_AXES = {"a": ("A", 0), "b": ("B", 1)}  # setup choice -> (word in the program, the axis it lies along: X, Y)
STOCK_SHAPES = ("block", "cylinder")  # a round bar is only for 4-axis work; three-axis work reads it as its box
# How a controller reads F on a move that turns: over all axes together (a degree as a millimetre), or over
# XYZ alone with the turn keeping pace.
ROTARY_FEEDS = ("combined", "linear")
ROTARY_MARK = 0.25  # the circles marking the turning axis on the stock's ends: this share of its half-thickness
ROTARY_MARK_LEAST = 1.0  # mm: and at least this radius
ROTARY_WIRE_SIDES = 64  # a round bar is drawn with this many sides
ROTARY_SAMPLES_PER_CELL = 2  # points laid on a triangle per cell of the 4-axis surface grid, each way
ROTARY_BATCH_SAMPLES = ARRAY_BATCH  # of those worked in one array operation
# The 4-axis drop: spokes are looked at in blocks of this many nodes each way (a block that could not lift the
# cutter is passed over), points this many at a time, and the most promising blocks of a point this many at a
# time. Set on the Zombie Hunter head (90,000 triangles, 8 million nodes, 1/8 in ball).
ROTARY_DROP_BLOCK = 8
ROTARY_DROP_BATCH = 4096
ROTARY_DROP_ROUND = 2
# A spoke lifts a cutter offset to the side most somewhere within its cell's leans: looked at at this many evenly
# spread, and where the cutter's sides and middle meet the spoke's end (exact for a flat cutter; a ball's highest
# point between them is a share of a cell's lean of its curve lower).
ROTARY_OFFSET_LEANS = 5
ROTARY_OFFSET_STEP = 4  # columns: a turning move of a cutter offset to the side is cut into the stock this often
# The 4-axis drop from the model's triangles (RotaryDrop): bins of this many mm along the axis and this many round
# it, points this many at a time, and the triangles tried first are those that could hold the cutter above the
# distance model's height less this margin (mm; points lower than that are tried again with all).
ROTARY_EXACT_ALONG = 1.0
ROTARY_EXACT_BINS = 180
ROTARY_EXACT_BATCH = 2048
ROTARY_EXACT_MARGIN = 0.5
ROTARY_AIR_MARGIN = 0.05  # mm: and this far above (with the ball's ridges and the tolerance) a 4-axis move is in air
ROTARY_STOCK_CELLS = 3_000_000  # most cells of the turning stock replayed against a 4-axis program (or the cell limit)
ROTARY_REFRESH_CUTS = 400  # cuts after which the turning stock's block maxima are worked out again (speed only)
ROTARY_CHECK_DEGREES = 5.0  # a 4-axis move is checked for the tool above its flutes every this many degrees
ROTARY_CHECK_SAMPLES = 4000  # and at most at this many points
# The turning stock holds up to half a cell more than there is: what is checked against it, or measured on it,
# takes the cutter this many cells narrower (so beside a wall it is not held up on the wall).
ROTARY_CHECK_NARROWER = 1.5
# A 4-axis pass whose height changes by more than this share of the cutter's radius between two points of its
# spiral (it falls off an edge, or rides up a corner) goes across and then down, or up and then across, not
# straight (share of the radius; set on the Zombie Hunter head, where the 2 mm ball fell 5 mm between points
# 0.09 degrees apart and clipped the edge, and on the grooved bar of the tests, where at 0.5 the 3 mm flat
# cutter riding onto a fin cut its corner by 0.05 mm).
ROTARY_SQUARE_STEP = 0.1
# The outer passes of a 4-axis Contour spiral are cut in lines along the axis, at only the angles where they find
# material, while that is estimated to take less than this share of the spiral's time (share; set on the Zombie
# Hunter head in a 90 x 68 mm block, whose first passes find material only at its corners: the estimate counts
# the ramp in, the arc out and the way back of every line, not the rapids down to it).
ROTARY_LINES_GAIN = 0.9
# Leads out (LeadShape): an arc off the path rises to this share of its radius, then straight up (share: beyond
# it the arc is nearly vertical); drawn with this many moves (count: within 0.004 of the radius of the arc).
LEAD_ARC_SHARE = 0.99
LEAD_ARC_POINTS = 12
ROTARY_VIEW_CELLS = 250_000  # the turning stock is drawn from at most this many nodes
# 4-axis Contour, Reach into crevices (RotaryPasses.reach_into): the least the cutter over the axis must stay off
# the model (mm, or the ridges and tolerance of air if more) for going to the side to be tried, the steps it goes
# to the side in (this share of the cutter's radius), and the share of a turn a side is held for at least, bridged
# across and eased in and out over.
ROTARY_REST_LEAST = 0.1
ROTARY_REACH_STEP = 0.1
ROTARY_REACH_ACROSS = (-0.8, -0.4, 0.0, 0.4, 0.8)  # where the place to reach is under the cutter (shares of its radius)
ROTARY_REACH_EASE = 0.02
ROTARY_PASSES = 2000  # most depth passes of one 4-axis operation
ROTARY_THROUGH = 0.5  # mm from the axis: a pass this near it has cut the stock (all but) through, and says so

# Version of the saved CAM setup. Raised when a later version saves something this one cannot read:
# a setup with a higher number is loaded as far as it is understood, and the user is told. 2 (0.3.43): an
# operation keeps each kind of work's settings in a group of its own ("laser", "four_axis").
SETUP_SCHEMA = 2
# An operation saved with any of these (the flat form before schema 2) is left out and reported, not converted.
FLAT_OPERATION_KEYS = (
    "laser_power",
    "laser_feed",
    "laser_passes",
    "laser_line_distance",
    "laser_air",
    "laser_model_only",
    "index_to_face",
    "index_angle",
    "edges_first",
    "reach_sides",
    "reach_max",
)

REFERENCE_KINDS = ("circle", "rectangle", "line")  # a line is open: picked as an edge, followed by Profile Middle
REFERENCE_CHORD_ERROR = 0.01  # mm; circles are polygonal, not fitted G2/G3 arcs
REFERENCE_MIN_SEGMENTS = 64
REFERENCE_MAX_SEGMENTS = 8192

MATERIALS = (
    ("soft_wood", "Soft wood", 600.0, 0.05),
    ("hard_wood", "Hard wood", 400.0, 0.04),
    ("soft_plastic", "Soft plastic", 300.0, 0.03),
    ("hard_plastic", "Hard plastic", 200.0, 0.02),
    ("non_iron_metal", "Non-iron metal", 300.0, 0.03),
    ("steel", "Steel", 80.0, 0.015),
)

MATERIAL_KEYS = {m[0] for m in MATERIALS}

FEED_FIELDS = {
    "hsm": ("low_engagement_feed", 100.0),
    "cut": ("standard_engagement_feed", 100.0),
    "high": ("high_engagement_feed", 75.0),
    "slot": ("slotting_feed", 50.0),
}
# Plunge (moves down into material) as a % of the tool feed: machine default, operation override.
PLUNGE_FEED_FIELD = ("plunge_feed_modifier", 30.0)

# Wall-parallel Pocket contours, where the fronts from two walls meet (paths.meeting_passes):
MEETING_OVER = 1.05  # a band left between them wider than this many stepovers gets a pass along its middle
MEETING_SHARE = 0.9  # share of a ring that must need it for the pass to go all the way round
MEETING_SHORTEST = 4.0  # stepovers; a shorter stretch needing it is left to the ring beside it

MAX_POINTS = 20000  # guard against absurdly many laps on a microscopic contour

# What earlier operations left of the blank (LeftMaterial): cells across a following cutter's radius (count: 5
# keeps the resting height of a 2 mm ball within 0.2 mm); a cutter is taken this share of a cell narrower when it
# is cut in (share: a cell is cut when its middle is inside the cutter, 0.71 at most).
LEFT_CELLS_PER_RADIUS = 5
LEFT_NARROWER = 0.75
# What a pass does where there is nothing to cut (core.cam.pass_rules: one rule, each kind of work's figures).
# A move cuts when it goes more than this below what is left (mm). Three-axis: what is left is a height grid of
# what earlier operations cut (LeftMaterial), coarser than the turning stock's (4-axis: rows of its spiral).
FOLLOW_CUT_LEAST = 0.02
ROTARY_CUT_LEAST = 0.01
# A pass lifts over a stretch with nothing to cut (left out at its ends) longer than this. They differ because
# what lifting costs differs: a three-axis Contour after other operations, in cutter diameters (count; set on the
# cat's paw relief finished with a 2 mm ball: below that, lifting and coming back down takes longer than going
# on); a 4-axis Contour after another, in turns of its spiral (turns; set on the Zombie Hunter head finished with
# a 2 mm ball after a 1/8 in one: below a few turns, lifting takes longer than turning on in air); any three-axis
# path through air in the motion planner, in cutter diameters (count: short air is fed through, cheaper than a
# retract); the laser, in mm (no Z to lift: an off stretch longer than this is crossed as a rapid).
FOLLOW_GAP_DIAMETERS = 10
ROTARY_FOLLOW_GAP = 3
AIR_GAP_DIAMETERS = 2.0
LASER_SKIP = 2.0
FOLLOW_PASSES = 10000  # most passes of a Contour after other operations
RAMP_ANGLE = 10.0  # default for legacy setups
LEAD_ANGLE_RANGE = (0.1, 89.0)
LEAD_OUT_ANGLE_RANGE = (0.0, 89.0)  # 0: the lead-out stays on the path's own height

RAMP_TAN = math.tan(math.radians(RAMP_ANGLE))

DIRECTIONS = ("climb", "conventional", "meander")


# Surface-following paths (Contour, a model-limited Pocket following the surface): dips narrower
# than SURFACE_DIP_FILL are filled, by at most SURFACE_DIP_DEPTH (raise only), so
# height-grid noise does not saw the cutter up and down while real corners are kept.
SURFACE_DIP_FILL = 0.5  # mm
SURFACE_DIP_DEPTH = 0.05  # mm
# Interpolated surface heights are used where the four nearest cells differ by at
# most this many cell sizes (slopes up to about 50 degrees); across a steeper step
# (a wall) the cell's own height is kept, so the path does not climb the wall early.
SURFACE_FOLLOW_SPREAD = 4.0
# Lead-in / lead-out: on every entry or exit, only the first entry / last exit of each
# layer (depth), or never.
LEAD_MODES = (("Every entry", "every"), ("Layer entry", "layer"), ("None", "none"))  # (label, key), as every list
LEAD_MODE_KEYS = frozenset(key for _, key in LEAD_MODES)
PLANAR_SWEEP_CHUNK = 200  # points per stretch when a path's swept area is built from buffers

# Material at the playback position (LiveMaterial) and the tool drawn there (preview_tool).
# mm of material a part of the tool above its flutes (shank, chuck, spindle) may meet before the move is flagged:
# the material grid is a height per cell, and a cell at the edge of the part reads a little high.
HOLDER_PARTS = {  # the parts of the tool above its flutes: (what they are called, what to do when one meets material)
    "shank": (
        "the shank above the flutes",
        "Use a tool with longer flutes, or clear the material beside the wall first",
    ),
    "chuck": ("the chuck", "Extend the tool's stickout (and enter it), or clear around the cut first"),
    "spindle": ("the spindle body", "Extend the tool's stickout, or cut less deep"),
}
HOLDER_TOLERANCE = 0.05
# mm: the chuck checked when the machine has no Chuck diameter: an ER11 collet nut, the smallest common one.
ASSUMED_CHUCK_DIAMETER = 19.0
LIVE_CHECKPOINTS = 48  # most saved material states to restart a backward seek from
LIVE_CHECKPOINT_BYTES = 32 * 1024 * 1024  # and the most memory they may take together (kept in the window)
LIVE_SEEK_ROWS = 200  # sweeps applied between looks at the clock while the material catches up
LIVE_MAX_CELLS = 400_000  # most cells of its height grid: for display, coarser than the planner's if need be
LIVE_DISPLAY_CELLS = 220  # cells along each side of the material drawn at the playback position
PREVIEW_TOOL_SEGMENTS = 40  # facets round the tool and the chuck
PREVIEW_BALL_RINGS = 8  # rings up the ball of a ball-nose cutter
