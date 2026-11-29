[Documentation](../README.md) / [CAM](README.md)

# Clearing toolpaths and cutting direction

Pocket **strategy** determines the XY geometry of clearing passes. **Cutting
direction** determines how those paths are traversed. They are separate
settings: selecting Climb does not by itself convert raster lines to contours.

## Adaptive clearing

Choose **Adaptive clearing** for Pocket or model-limited Pocket. It needs a flat
endmill, **Lead-in ramp**, **Stay down between contours** and the **Climb**
cutting direction. It is planned by the wavefront described in
[Wavefront clearing](wavefront-clearing.md): a helix and an outward spiral
at each start, then fronts that grow the cleared area by an even stepover
into every corner, ending along the walls so that no separate wall pass is
needed, with corner moves and a finish only where stock is left on a wall.
Every cut is replayed against the stock and refused if its sampled contact
angle exceeds the limit; a lighter stepover is tried instead.

With Adaptive clearing the **Stepover (%)** is the engagement limit (0.2.71;
before, a separate *Adaptive engagement* field): the largest engaged width, as
a share of the cutter diameter, how far across the cutter, square to its
travel, the material it touches reaches. Adaptive does not space its passes by
it; the spacing follows from the material. Saved Adaptive operations open with
their old engagement value as the stepover; other strategies keep theirs. New
operations start at 40 %, so set it before slicing an Adaptive job. A straight cut that wide is a
radial depth of that share of the diameter. In a hole the spiral widens,
and in concave curves, the same width comes at a smaller stepover. The
first and last 3 mm of each front may reach 1.25 times the limit, a short
transient where the cut joins the wall.

Each stay-down chain of cuts and links is one path. A chain that begins at
a start leads with one lap of its helix orbit as a closed contour, so the
normal CAM lead planner ramps down on it at the operation's lead-in angle;
the chain follows at depth without lifting. Model-limited Pocket plans each depth
from the stock left by earlier passes, and only up to a cutter's width past
the edge of that stock; a planar Pocket plans one depth from the full pocket
and repeats it.

Stock the plan cannot reach is never left silently. If more than 0.5 mm²
of reachable stock is left at a depth, the result is marked **DEBUG ONLY**
in Messages and the G-code, and later depths and operations are skipped. Do
not run that diagnostic program on a machine. Tab-protected areas and the
conventional direction are not supported and give an error. The contact
angle is not a bound on actual tool load and does not apply to leads.
Qualify depth per pass and feed for the actual cutter and setup; do not
carry an adaptive depth over to a different strategy without reviewing it.

The earlier peel-picking generator is kept in the source for reference
(`adaptive_paths`), with its [design and benchmark](adaptive-clearing-design.md).

## Wall-parallel contours (default clearing strategy)

The selected closed removal area includes an outer boundary and any retained
islands. The generator:

1. Validates closed polygons and nesting. Exact duplicate loops are deduplicated;
   self-intersections and overlapping non-nested boundaries are errors.
2. Offsets the entire region inward by cutter radius plus radial allowance,
   giving valid cutter-centre boundaries.
3. Emits those closed boundaries and repeatedly offsets the remaining region
   inward by the stepover distance. Island fronts expand into the pocket as
   outer fronts contract.
4. Handles fronts touching, splitting into disconnected regions or vanishing
   using Shapely/GEOS polygon topology. It does not keep shrinking an isolated
   outer polygon after it has crossed an island.
5. Orders nearby loops together and moves each closed loop's seam to the
   nearest point without changing its cutting direction. Short same-depth
   links are checked against the complete cutter-clearance region.

### Where the wall's contours meet an island's

In a pocket with an island the contours come in from the outer wall and out
from the island. They are cut one family at a time, so that the cutter does
not cross the pocket for every ring: the wall's from the wall inwards, then
the island's from the middle of the pocket back to the island. Since 0.2.98
three things keep every ring to one stepover where the families meet:

- **Order.** A ring round an island is cut only after everything deeper
  inside its front, and after its front's outer ring; the nearest loop is
  chosen among those whose turn has come. Before, the nearest loop was taken
  whatever it was.
- **A pass along the middle.** The band left between the last ring from the
  wall and the first from the island is whatever the pocket's width leaves:
  up to two stepovers. The island's first ring used to take all of it (80 %
  of the cutter at a 40 % stepover, shown as High engagement or Slot, as if
  a line had been skipped). A pass is now cut along the middle of a band
  wider than 1.05 stepovers, and it and the ring after it take half each.
  Where only a stretch of the ring needs it, the pass runs out and back
  along that stretch (stretches under 4 stepovers long are left).
- **No specks.** A part of a level so small that the ring round it has
  already swept it (no deeper than the cutter radius less the stepover) is
  left out, instead of being cut as a loop a few tenths of a millimetre long.

Checked on a ring-shaped pocket like the operator's (90 mm across, island
43.6 mm, 4 mm cutter, 40 %): the island family's first ring went from 80 %
mean width to 40 %, with one more ring (13 instead of 12) and the same stock
left. With the island 1.2 mm off centre: from 77 % to under 50 %.

*Still open:* where the band is wider than the cutter in one place and
narrower in another, the next level is a crescent, and the side of it facing
the island still meets more than a stepover (about 60 % at worst in that
check). A channel between two islands is a slot for whichever pass goes
through first; no order avoids that.
6. With **Stay down between contours** enabled (default), traverses valid links
   at cutting feed rather than retracting/replunging for each loop. Each new
   depth/operation/tool still begins with a safe-height entry.

For the flange and cylindrical boss, every cutting contour is a circular-style
loop, concentric with the walls:

![Connected wall-parallel pocket loops with short feed links](../pictures/cam-pocket-stay-down.png)

The paths follow the tessellated STL wall shape. Output uses closed sequences
of `G1` line segments, **not** analytic circles emitted as `G2/G3`. On straight
walls they are straight segments; circular walls produce polygonal approximations
at source/offset resolution. The screenshot shows short green cutting-feed
connections between adjacent loops; initial entry and safe-height rapid moves
are hidden for clarity. This is connected contour clearing, not a mathematically
continuous spiral, helix or ramp.

### Square boundary and circular island

![Mixed square/circle contour fronts](../pictures/cam-pocket-square-circle.png)

This constructed example uses a square outer boundary and circular retained
island. Early passes follow the square and circle separately. As fronts reach
the opposing wall, they join/split into corner-region contours combining
straight walls with curved island offsets. This is the required transition
between shapes—not an assumption that the whole pocket must be circular or
square. Disconnected remaining regions are handled independently.

### Stay-down ordering and link checks

The old offset-generation order alternated outer and inner boundary fronts.
Execution now chooses nearby loops (among those whose turn has come, see above)
instead of jumping across the pocket width.
Seams may be inserted along a contour segment to minimize the connection distance;
closed-loop shape is retained. The subsequent engagement plan chooses winding
from remaining material; Meander alternates successive one-sided hands rather
than counting neutral full-slot loops.

Every permitted connector is a straight **G1 at the tool's cutting feed**, not
a rapid at cutting depth. Its entire centreline must lie inside the removal
region offset by cutter radius plus stock allowance, including all islands.
This is stronger than checking only endpoints or a rectangular bounding box.
If no direct admissible next-loop connection exists, the emitter retracts to
safe Z, positions and plunges as before. Disconnected pockets never acquire a
cutting bridge through the material between them. This is direct-link routing,
not a search for a curved path around every obstruction.

Permissions are limited to one depth pass. The emitter also verifies the
expected preceding XY endpoint, falling back to a retract if path edits have
made that link metadata stale. No permission carries into another depth pass,
operation or tool change. Profiles, Raster and Drill retain their own
entry/retract behaviour; this option currently applies to wall-parallel pockets.

Disable **Stay down between contours** to force a safe-height entry for every
loop; proximity ordering still reduces unnecessary XY travel. The setting is
saved on the operation. Older operations without this field default to enabled.
The log reports stay-down links and required safe-height entries per depth pass.

A feed connector may intentionally cut remaining pocket material. This does
not simulate previously removed stock, tool engagement, holders or fixtures,
and does not guarantee pure climb engagement during a connection. Verify
entries, links and all warnings before machining.

### Stepover and limits

Stepover is a percentage of diameter; default 40%. Contour generation limits
spacing to at most **50% diameter** and logs the cap for larger requests.
This bounds gaps where two fronts vanish between offset samples. Raster can
still use up to 100% spacing. Smaller stepover means more loops and longer
calculation/output. Guards reject more than 10,000 offset levels or more than
two million contour vertices rather than creating an unbounded job.

Shapely is a runtime dependency (`python -m pip install -e .`). Robust 2D offsets are not a 3D retained-part/fixture collision
proof, chip-load model or rest-machining system.

## Machine default and per-operation override

**Libraries → CAM machine → Toolpaths → Default cutting direction** stores:

| Setting | Meaning |
|---|---|
| **Climb** (default) | Orient one-sided clearing against the remaining material, assuming `M3` |
| Conventional | Request the opposite remaining-material hand |
| Meander | Alternate the hand of successive one-sided passes; neutral slots do not choose/advance it |

Pocket/Profile **Unlock cutting direction**, immediately below
the plunge feed unlock, defaults to unchecked: the disabled box then shows
the machine's direction that will be used. Check it to choose an explicit
direction for that operation. Unchecking restores inheritance.
Previously saved explicit directions reopen with the checkbox checked. Changing machines or
editing a machine's default affects inheriting operations on regeneration,
not already exported code. Choices persist in machine JSON and CAM setup state.

The field is deliberately labelled Meander (alternating paths); it is not a
new constant-engagement machining strategy or a synonym for a spiral.

### Winding convention: clockwise spindle

With `M3`, **uncut material on the right of travel is climb**, and on the
left is conventional. The planner subtracts completed cutter sweeps and
selects each path's direction from the remaining material.

A full-width slot has stock on both flanks, so its own engagement names no
hand. With Climb or Conventional it is cut **the way the passes that follow
it will be cut** (0.2.68): with the stock it advances into on the climb (or
conventional) side. That side is where more stock lies within three cutter
radii of the path; where both sides are alike (a wall of the part on one),
it is the side the next path lies on. So the first ring along the edge of
the blank goes the same way round as the rings inside it, instead of the
other way as before. (Meander leaves slots as planned.)

Model-limited Pocket paths that follow the surface clear the plane only along their
stretches at the depth of the pass; those stretches now count as cut for the
paths after them, so a flat ring beside one is no longer read, and fed, as a
slot. A ring that would ride at the depth above all the way round cuts
nothing and is left out.

A finishing pass against an outside retained island is normally CW for climb;
a finishing pass inside an outer retained wall is normally CCW. Those wall
examples must **not** be blindly applied to intermediate clearing loops.
For the annular outside-to-inside case, uncut material lies inward, so the
first slot and the climb passes after it are all **CW**. Meander alternates
one-sided hands, not a slot-index-based CW/CCW rule.

See [remaining-material direction and engagement feeds](engagement-and-feeds.md)
for the estimator, neutral entries, mixed-side warnings and inspection tools.

During clearing a cutter can engage material on both sides, especially at entry
or narrow regions. Winding alone does not guarantee pure climb engagement on
every tooth throughout a pass. This setting does not infer spindle direction
from arbitrary custom G-code: **M4/reverse-spindle posts are not automatically
compensated**. Verify controller orientation, rotation and material side.

### Raster and other operations

**Cutting strategy → Raster lines X / Y** keeps parallel scan lines along
the chosen work-coordinate axis plus contour boundary passes. In an
operation-driven setup, the same remaining-material analysis can reverse open
scan lines when the next uncut side requires it. A scan's label or initial
ordering alone is not a proof of climb engagement.

Drill has no XY contour handedness. Profile side **Middle** follows the selected
edge itself and cuts the cutter's full width, so there is no retained side: the
cutting direction only decides which way round a closed edge is followed, and an
open edge is cut from its first end to its last. Profile Middle still receives
estimated engagement/feed factors.
Legacy single-tool CLI profiles inherit a wall-based machine direction without
the operation removal/engagement plan; they do not claim slot-aware clearing.

## Existing projects and migration

A saved operation without a strategy field takes its kind's first choice
(**Wall-parallel contours**). One whose strategy or kind this version does not
have — old strategy names such as `raster` or `trochoidal`, and the retired
3D Pocket, 3D Contour, Slot and Engrave kinds — is left out when the setup
opens, and a message names it (0.2.93, 0.2.94). Missing cutting-direction fields inherit the machine;
old machine profiles without the new field resolve to Climb. Existing depth
definitions are retained independently of the new path strategy.

Inspect regenerated output rather than assuming it is byte-identical to a
previous raster program. Review stepdown, stock allowances, entries, winding,
remaining regions and stock warnings before exporting.

## Raster comparison

![Previous raster strategy for comparison](../pictures/cam-pocket-raster-pass.png)

Raster is still useful for deliberate straight-line clearing. This earlier
capture includes magenta entry/retract motion, unlike the contour-only images
above. All are toolpath inspections, not material-removal simulations.

[Operation settings](operations.md) · [Depth selection](selection-and-depths.md) ·
[Stock checks and limitations](stock-and-safety.md)
