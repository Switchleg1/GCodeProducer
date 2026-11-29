"""Tuning of the wavefront pocket clearing; values are in mm and degrees unless named otherwise.

The lengths here were tuned with a 4 mm cutter (PLANNED_RADIUS). The
application plans every pocket at that size: the pocket is scaled so its
cutter has that radius, planned, and the paths scaled back
(app_paths.clear_as_the_application_does). So each length below acts as a
share of the cutter, whatever the cutter: 0.4 mm here is a tenth of the
diameter. tools/benchmark_shapes.py prints the table (shape, limit, size) a
change to any of them is judged on; its rows at ``--scale 2`` equal those at
scale 1.

Evidence for the values tuned on measurements (0.2.86 to 0.2.91, 4 mm cutter;
"shapes" = rectangle, l-shape, boss, slot of examples/hsm-shapes; "Mini Yoda"
= the operator's model-limited Pocket, 2 mm depths):

- STEPOVER_SHARES, STEPOVER_FLOOR, SPIRAL_SHARE (0.2.86): a fixed ladder up to
  1 mm suited only a 2 mm cutter. Mini Yoda at 40 %: 1,116 to 1,028 s.
  SPIRAL_SHARE 1.0 was slower on the boss shape (the ring's front comes back
  onto a skin on the wall).
- RELIEF_* (0.2.87): Mini Yoda at 40 %: 1,028 to 875 s; mean width of the
  first depth 0.85 to 1.09 mm. A symmetric taper (RELIEF_RETURN = RELIEF_SLOPE)
  widened the cut on the way back out; easing the whole front, a tangential
  start and a finer ladder were each slower.
- WALL_SCRAP_LENGTH (0.2.91): Mini Yoda at 20 %: 2,834 to 2,355 s; paths of
  the first depth 25 to 4. A band one limit thick kept the scraps and was slower.
- END_ALLOWANCE, STEADY_STEPOVER, RAISE_PATIENCE*, ROLL_*, LINK_*: set on the
  shapes while the planner was written; no figure was kept. Judge a change
  on the table.
"""

PLANNED_RADIUS = 2.0  # mm; the cutter radius every pocket is planned at (see above)

CENTER_BUFFER_SEGMENTS = 32  # sides of a cutter-centre offset round a corner
STEPOVERS = (1.0, 0.8, 0.65, 0.5, 0.45, 0.4, 0.35, 0.3, 0.25, 0.2, 0.15, 0.12)
SWEEP_SEGMENTS = 16
CUT_SEGMENTS = 32  # keeps a cut's end cap within the link tolerance of a true disc
WALL_TOLERANCE = 0.02
CORNER_DEPTH = 0.3  # mm of stock a corner creep may meet at its deepest point
CORNER_TURN = 30.0  # degrees of wall turn that make a corner worth creeping into
CORNER_RUN_IN = 8.0  # mm of wall back from a corner where a creep may start
CORNER_STEPS = (2.0, 1.0, 0.4, 0.3, 0.2, 0.15, 0.1, 0.06)  # mm a corner creep goes deeper each time, tried in turn
SLIVER = 1e-3  # mm; half the thickness of a film of stock that is only polygon arithmetic
MIN_GAIN_MM2 = 1e-4
ELONGATED_ASPECT = 2.0
NECK_RATIO = 2.0  # a lobe is at least this much wider than the neck that separates it
HOLED_NECK_RATIO = 1.15  # the same round a boss
PROFILE_CHUNK = 8.0  # mm of wall judged at a time
GLANCE_TURN = 40.0  # degrees turned over a hook's length; more means the arc is curling onto an old hook
GLANCE_REACH = 6.0  # mm of wall an arc may run on along before reaching clean wall
GLANCE_ANGLE = 55.0  # degrees; an arc meeting the wall more squarely than this gets a hook
BOW_WIDTH_FACTOR = 2.6  # a channel narrower than this many full hook trims is crossed in one bow
BOW_SET_BACKS = 6  # tries at setting a bow back behind a curved front
BOW_EXCESS = 0.03  # mm a bow may stand out beyond its front
ROLL_STEPOVER = 0.35  # mm; at or below this an arc may roll off before the wall instead of sweeping it
SPAN_SLACK = 0.15  # cutter radii by which a spiral may miss the second wall and still span the channel
STEADY_STEPOVER = 0.4  # mm; from here up a refused larger stepover is not retried on every pass
RAISE_PATIENCE = 2  # passes at one stepover before a larger one is tried again
RAISE_PATIENCE_MAX = 8  # the wait doubles up to this each time the larger one is refused
BOW_PARALLEL = 8.0  # degrees; walls further from parallel than this get separate hooks
HOOK_SHARE = 0.45  # share of the channel width each end of a bow may round
MIN_HOOK_TRIM = 0.5  # mm; below this an arc end rolls off to the old front instead
HOOK_SEARCH = 25.0  # mm of arc searched back from the wall for a steady heading
HOOK_RADIUS_FACTOR = 2.0  # hook radius at the wall, in cutter radii
WALL_CORNER = 40.0  # degrees of wall turning within CORNER_WINDOW that end a wall
CORNER_WINDOW = 2.0  # mm
WALL_GAP = 0.8  # mm between cleared ground and the wall beyond which the wall is not followed
NEAR_WALL = 0.3  # mm; an arc end this close to the wall is carried onto it
WALL_REACH = 20.0  # mm; farthest an arc end follows the wall back looking for clean wall
LINK_TOLERANCE = 1e-3  # mm; buffered arcs make the cleared region slightly approximate
LINK_HANDLE = 3.0  # mm; longest handle of a link curve, so how widely it rounds a corner
LINK_HANDLE_SHARES = (0.4, 0.25, 0.12)  # handle as a share of the leg, tried in turn
LINK_STEP = 0.5  # mm between points of a link curve
# Machine model for the time estimate only; nothing is written for a machine.
MACHINE_DEFAULTS = {
    "cut_feed_mm_min": 1500.0,
    "link_feed_mm_min": 3000.0,
    "plunge_feed_mm_min": 500.0,
    "rapid_mm_min": 5000.0,
    "acceleration_mm_s2": 500.0,
    "junction_deviation_mm": 0.02,
    "retract_mm": 2.0,
}
WAVEFRONT_LEFT_MM2 = 0.5  # reachable stock left on one level above which the result is marked incomplete
WAVEFRONT_SIMPLIFY = 0.01  # mm; largest deviation when thinning the dense planned points for output
STUCK_SPOT = 1.0  # cutter radii round a spot no stepover can take that later fronts leave alone
SPIRAL_SCALES = (0.95, 0.85, 0.7, 0.55)  # margins tried on the spiral's lap spacing before a fixed spacing
MATERIAL_REACH = 0.05  # mm past a cutter's width beyond the material's edge that the pocket is kept
END_ALLOWANCE = (3.0, 1.25)  # mm at each end of a front, and how far over the width limit it may go there
RESTARTS = 12  # most fresh helix entries into stock the fronts could not reach
RESTART_MM2 = 2.0  # stock left below this is not worth a fresh entry
SPIRAL_LARGEST = (
    0.5  # mm; widest lap spacing of a spiral (wider left a skin on the wall where a ring's front comes back)
)
PROFILE_INSETS = (0.3, 0.0)  # mm from the wall: the wall finish passes under an angle (or wide) limit
REST_MM2 = 0.05  # stock left above this after the wall finish is taken by rest passes along the wall
REST_STEPOVER = 0.5  # mm; most a rest pass steps out into stock away from the wall (less under a narrow width limit)
REST_PASSES = 40  # most rounds of rest passes
PROBE_MARGIN = 5.0  # mm round a wall point within which the cleared area is measured to find which way it lies
CLEAR_SIMPLIFY = 0.001  # mm; the cleared region's outline is thinned to this after each cut
MIRROR_FOR_CLIMB = True  # the planner keeps stock on the left (conventional for M3); the app plans the mirror image
LINK_TURN_RADII = (1.0, 0.5, 0.25)  # turning circles a link may round on, as shares of the cutter radius
LINK_TURN_STRETCH = 2.0  # a turn-round link may be at most this many times the route plus two cutter widths
LINK_TURN_REACH = 3.0  # a link turns round onto the first point of its route at least this many turning radii away
LINK_TURN_BENDS = (
    0.0,
    30.0,
    60.0,
    90.0,
)  # degrees a turn-round link may leave or join a cut off its heading, least first
LINK_HEADING_SPAN = 0.2  # mm; a cut's heading at an end is taken toward its first point this far away
LINK_TANGENT = 30.0  # degrees a link's ends may differ from the cuts' headings and still count as tangent
LINK_INSETS = (
    0.5,
    0.25,
    0.0,
)  # a stay-down link walks round the cleared area this far in from its edge (cutter radii), first that fits
LINK_RUN_MIN = 0.5  # mm of a cut's own run-in or run-off a link may follow, at least
LINK_RUN_POINTS = 40  # points of it (about 4 mm at 0.1 mm spacing), at most
LINK_WALL_NEAR = 0.05  # mm; a cut starts on the wall if its first point is this close to it
LINK_WALL_RUN = 3.0  # mm of clean wall a link may come in along
LINK_WALL_TURN = -0.6  # cosine: the wall run may meet the cut at up to about 125 degrees
# cutter radii a front keeps running into air after its cut: a hook's turn off the wall stays in it, so the link can
# leave along it
FRONT_RUN_OUT = 1.5
WALL_HOOKS = False  # the application ends fronts by rolling off toward cleared ground, not by hooking along the wall
ROLL_TURN = 1.0  # cutter radii: radius of the turn a front rolls off on short of the wall (no wall hooks)
ROLL_BACK = 1.0  # cutter radii before the wall where it leaves its course
ROLL_STEPS = 12  # points on that quarter turn
NEAR_WALL_ROLL = 0.05  # mm; a front end this close to the wall is rolled off short of it
BOTH_WAYS_GAIN = 2.0  # cutter radii: cutting both ways, a front is reversed only if its far end is this much nearer
# The application's stepovers follow the cutter and the limit (app_paths.stepover_ladder): these shares
# of the engaged-width limit in mm, largest first, down to STEPOVER_FLOOR (a thinner peel only rubs).
STEPOVER_SHARES = (1.0, 0.8, 0.65, 0.5, 0.4, 0.3, 0.25, 0.2, 0.15, 0.12)
STEPOVER_FLOOR = 0.12  # mm; or STEPOVER_FLOOR_SHARE of the limit's width where that is less
STEPOVER_FLOOR_SHARE = 0.3
# widest spiral lap spacing as a share of the limit's width (never under SPIRAL_LARGEST if the limit allows it)
SPIRAL_SHARE = 0.75
# A stretch of a front that cuts wider than the limit is eased back toward cleared ground
# (relief.relieve) or left standing, before a smaller stepover is tried for the whole front.
RELIEF_ROUNDS = 4  # replays of one stretch, each easing what is still over the limit
RELIEF_TARGET = 0.9  # share of the limit a relieved stretch is aimed at (a moved path turns, which widens its cut)
RELIEF_SLOPE = 0.3  # mm the path may move back per mm travelled before a spot over the limit
RELIEF_RETURN = 0.06  # mm it may come back out per mm travelled after it (heading into the stock widens the cut)
RELIEF_GRID = 0.25  # mm between points where the path is moved
RELIEF_MARGIN = 1.0  # mm of unmoved path either side that is re-pointed with it
RELIEF_WORTH = 0.9  # an eased stretch must remove this share of what the next stepover down would, per mm
RELIEF_LEAVE = 4.0  # cutter radii; a longer stretch is not left standing: the whole front goes to a smaller stepover
WALL_SCRAP_LENGTH = (
    5.0  # cutter radii; a shorter stretch of front cutting only in the wall band is left for the wall pass
)

ADAPTIVE_PEEL_CHORD_ERROR = 0.01
ADAPTIVE_PEEL_MIN_SEGMENTS = 24
ADAPTIVE_ENTRY_RADIUS_FACTOR = 0.9  # less than cutter radius: the flat lap must cover the core
ADAPTIVE_ENTRY_LIMIT = 20_000
