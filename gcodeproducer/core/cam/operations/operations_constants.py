"""Operation-kind registry: kind -> generator class (module, class name)."""

GENERATORS = {
    "pocket": ("pocket_generator", "PocketGenerator"),
    "profile": ("profile_generator", "ProfileGenerator"),
    "drill": ("drill_generator", "DrillGenerator"),
    "contour": ("contour_generator", "ContourGenerator"),
}
# Pocket with "Limit by the model surface" on.
SURFACE_POCKET = ("surface_pocket_generator", "SurfacePocketGenerator")
# Adaptive model-limited Pocket following the surface: passes stepping up the slope between depths.
SLOPE_STEP_MIN = 0.1  # mm; least step between them
SLOPE_PASSES = 200  # most of them at one depth
SLOPE_JOIN_STEPS = 3.0  # a slope pass joins the one before when it starts within this many steps of its end
SLOPE_AIR = 0.01  # mm; a slope pass riding this close to the depth above is in air the pass above cleared
SLOPE_SLANT = 3.0  # steps along the next slope pass it is joined at when there is no room to turn round onto its start
ADAPTIVE_STEP_UPS = (
    3  # adaptive step-up levels between two depths when following the surface (stairs a quarter of the step)
)
STEP_UP_TALL_MARGIN = 0.05  # mm kept from stock that stands above the depth above a step-up level
DEEP_CUT_MM2 = 1.0  # warn when a depth sweeps more than this of stock still standing at the depth above
STEP_UP_SHORTEST = 0.2  # mm; shorter stretches of a step-in pass are not cut
SLOPE_SAME = 1e-4  # mm; a stretch of a step-in pass this close to the pass before is the same stretch
STEP_UP_CLEAR = 0.02  # mm; the step-in passes start this clear of the stock
RASTER_LINK_STEPS = 2.5  # Meander raster lines join the next without lifting when it starts within this many stepovers
STEP_UP_LEAST_MM2 = (
    1.0  # a step-in or wall pass taking no more stock than this is not made (a lap through air, a dot at a corner)
)

SURFACE_MIN_RESOLUTION = 0.05  # mm: finest drop-cutter height grid
SURFACE_CELLS_PER_DIAMETER = 40
# A pass that follows the surface counts as having cleared the floor of its depth where it rides no more
# than this share of the depth of cut above it: what it leaves there is a film, and the flat pass beside it
# is not a slot. Set on the cat-paw relief (wood-grain texture 0.03 to 0.07 mm above a 1.59 mm depth's
# floor: the next ring's first side read Slot at half feed).
SURFACE_SKIN = 0.1

# The kinds of move of a 4-axis Contour pass (index into its cutting conditions).
ROTARY_FULL_WIDTH, ROTARY_CUT, ROTARY_AIR, ROTARY_LEAD_IN, ROTARY_LEAD_OUT = 0, 1, 2, 3, 4
# The planner's phase of the moves of the kinds that have their own (the rest are "cut").
ROTARY_PHASES = {ROTARY_LEAD_IN: "lead_in", ROTARY_LEAD_OUT: "lead_out"}
