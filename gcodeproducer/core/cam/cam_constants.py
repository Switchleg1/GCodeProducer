"""Shared cam constants and declarative tables."""

from __future__ import annotations
from gcodeproducer.core.parameters.param import Param
import math

KINDS = ("pocket", "profile", "drill", "contour")

KIND_LABELS = {"pocket": "Pocket", "profile": "Profile", "drill": "Drill", "contour": "Contour"}
# Profile: which side of the selected edge the cutter runs on. Middle follows the edge itself (a slot
# along it, or an engraving) and is the only side an open edge allows.
PROFILE_SIDES = ("outside", "inside", "middle")

# Registration pins: the corners of the box centred on the stock, in the order the four circles are kept.
PIN_CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
SIDES = ("a", "b")  # two-sided machining: the side shown, planned and exported
FLIP_AXES = ("x", "y")  # the stock is turned over about its X or its Y axis for Side B

# Operations that work an area: their depths can come from the selection, and a flat selection
# starts at the material surface. Contour is always limited by the model surface (3-axis, no
# undercuts); Pocket is when its "Limit by the model surface" is on (Operation.limit_by_model).
AREA_KINDS = ("pocket", "contour")
# Cutting strategies by kind, the first being the one a new operation gets. Other kinds have none.
STRATEGIES = {
    "pocket": ("contour", "raster_x", "raster_y", "adaptive"),
    "contour": ("wall_parallel", "raster_x", "raster_y", "spiral"),
}

SURFACE_TOLERANCE = 1e-3  # mm: model material this far above a level blocks the cutter at that level
SHADOW_SEAL = 1e-5  # mm: closes hairline gaps between projected triangles
SURFACE_MIN_RESOLUTION = 0.05  # mm: finest drop-cutter height grid
SURFACE_CELLS_PER_DIAMETER = 40
SURFACE_REUSE_MIN_POINTS = 16  # cache simplification only for longer spans
SURFACE_SIMPLIFY = 0.005  # mm: 3D polyline simplification tolerance
CONTOUR_CORNER_STEPOVER = 70  # %: above this, contours a stepover apart leave a pip at a square corner (1/sqrt 2)
CONTOUR_STEP_ACROSS = 2.5  # stepovers: staying down, the furthest a straight step to the next contour may be
SPIRAL_ON_WALL = 1e-4  # mm: a spiral stretch ends on an edge of the area when this close to it
SURFACE_WALL_SLOPE = 5.0  # Contour rises/descends vertically where the cutter climbs steeper than this
SURFACE_MAX_POINTS = 2_000_000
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

ADAPTIVE_PEEL_CHORD_ERROR = 0.01
ADAPTIVE_PEEL_MIN_SEGMENTS = 24
ADAPTIVE_ENTRY_RADIUS_FACTOR = 0.9  # less than cutter radius: the flat lap must cover the core
ADAPTIVE_ENTRY_LIMIT = 20_000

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

MAX_POINTS = 20000  # guard against absurdly many laps on a microscopic contour

RAMP_ANGLE = 10.0  # default for legacy setups
LEAD_ANGLE_RANGE = (0.1, 89.0)
LEAD_OUT_ANGLE_RANGE = (0.0, 89.0)  # 0: the lead-out stays on the path's own height

RAMP_TAN = math.tan(math.radians(RAMP_ANGLE))

DIRECTIONS = ("climb", "conventional", "meander")


FACE_NAMES = ("bottom", "top", "Y minimum", "Y maximum", "X minimum", "X maximum")


def material_parameters():
    params = [
        Param(
            "auto_cutting_data",
            "bool",
            False,
            label="Calculate from SFM / chip load",
            group="Cutting calculation",
            help="Enable after calibrating the per-material data. Legacy tools retain fixed feeds/RPM.",
        ),
        Param(
            "max_spindle_rpm",
            "float",
            24000.0,
            min=1,
            unit="rpm",
            group="Cutting calculation",
            help="Tool RPM ceiling, also respected for manual RPM requests.",
        ),
        Param(
            "lead_feed_percent",
            "float",
            35.0,
            min=1,
            max=100,
            unit="%",
            group="Cutting calculation",
            label="Lead-in feed",
            help="Automatic lead-in/ramp feed as a percentage of calculated normal feed. "
            "The plunge feed is the machine's Plunge feed modifier.",
        ),
    ]
    for key, label, sfm, chip in MATERIALS:
        group = f"Cut data: {label}"
        params += [
            Param(f"{key}_sfm", "float", sfm, min=0.1, unit="ft/min", group=group, label="SFM"),
            Param(
                f"{key}_chip_load",
                "float",
                chip,
                min=0.0001,
                unit="mm/tooth",
                decimals=4,
                group=group,
                label="Chip load",
            ),
        ]
        for process, percent in (("slot", 15.0), ("pocket", 25.0), ("profile", 40.0)):
            params.append(
                Param(
                    f"{key}_{process}_axial",
                    "float",
                    percent,
                    min=1,
                    max=200,
                    unit="% D",
                    group=group,
                    label=f"{process.title()} axial depth",
                    help=f"Automatic {process} stepdown for {label} only (choose the machining category in "
                    "Material / stock). "
                    "Percentage of tool diameter, capped by Max depth/pass; the operation depth override takes "
                    "precedence.",
                )
            )
    return params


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
LEAD_MODES = (("every", "Every entry"), ("layer", "Layer entry"), ("none", "None"))
LEAD_MODE_KEYS = frozenset(key for key, _ in LEAD_MODES)
PLANAR_SWEEP_CHUNK = 200  # points per stretch when a path's swept area is built from buffers

# Material at the playback position (LiveMaterial) and the tool drawn there (preview_tool).
LIVE_CHECKPOINTS = 48  # most saved material states to restart a backward seek from
LIVE_CHECKPOINT_BYTES = 32 * 1024 * 1024  # and the most memory they may take together (they cross to the window)
LIVE_MAX_CELLS = 400_000  # most cells of its height grid: for display, coarser than the planner's if need be
LIVE_DISPLAY_CELLS = 220  # cells along each side of the material drawn at the playback position
PREVIEW_TOOL_SEGMENTS = 40  # facets round the tool and the chuck
PREVIEW_BALL_RINGS = 8  # rings up the ball of a ball-nose cutter
