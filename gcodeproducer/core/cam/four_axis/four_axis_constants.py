"""Constants of 4-axis work (core.cam.four_axis): the turning stock, the drop round the axis, the Contour's passes."""

from __future__ import annotations

from gcodeproducer.core.cam.cam_constants import ARRAY_BATCH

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

# The kinds of move of a 4-axis Contour pass (index into its cutting conditions).
ROTARY_FULL_WIDTH, ROTARY_CUT, ROTARY_AIR, ROTARY_LEAD_IN, ROTARY_LEAD_OUT = 0, 1, 2, 3, 4
# The planner's phase of the moves of the kinds that have their own (the rest are "cut").
ROTARY_PHASES = {ROTARY_LEAD_IN: "lead_in", ROTARY_LEAD_OUT: "lead_out"}
