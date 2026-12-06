[Documentation](../README.md) / [CAM](README.md)

# Current material, operation outputs, leads and movement checks

The CAM workflow now carries **calculated material state forward**, rather
than treating every operation as starting in the original blank.

## Two related representations

1. **Planning history:** completed cutter sweeps are recorded with their cut
   depths. A later operation at a shallower/already-cleared level sees that
   removal; a deeper level still sees material below the previous cut. This
   planar history guides engagement, direction and feed planning across
   operations/tool changes. It is exact 2D polygon geometry at represented
   depth levels, not a general solid model. Contour passes (varying Z) are
   not recorded in it.
2. **Emitted-motion simulation:** generated G1 movements remove material from
   a rectangular height field in execution order. Current-state rapid/contact
   checks and the material display use this representation, including lead
   movements. Tool changes do not reset the blank.

Neither representation models fixtures, holders, flute reach, undercuts,
ballnose/V-bit shape, deformation or actual machine offsets. Height-field
geometry is a **2.5D approximation**, not verified physical stock.

### Which one decides what

| Question | Decided by | Module |
|---|---|---|
| Where may a planar pass cut, which hand, which band and feed? | Planning history (polygons per depth) | `planar_stock.py`, through `planner/material_model.py` |
| Band and feed of a Contour move, of leads and of links | Height field, in the order of the emitted moves | `height_stock.py` |
| How deep may a Contour after other operations go, and where does it cut? | The passes planned so far cut into a height field that never holds less than there is | `left_material.py` |
| May a move be made as Air, or stay down across a gap? | Height field; a level move it reads as Air is also checked against the recorded sweeps, which can only refuse | `height_stock.py`, then `hybrid_stock.py` |
| Warnings about rapids, plunges and tabs in the finished program | Height field, replayed from the program | `material_simulation.py` |
| Material drawn in Preview after each operation | Recorded sweeps (falls back to the height field) | `hybrid_stock.py`, `sweep_surface.py` |
| Material drawn at the playback position | A display-resolution height field replayed from the same sweeps | `live_material.py` |

The planning history is the authority for planning; the height field for
anything judged from the moves as emitted; the recorded sweeps and the live
material are for display and may only veto, never permit. All of them are
measured with the same function (`cut_contact.py`, see
[engagement](engagement-and-feeds.md#estimation-method-and-links)).

## Showing calculated material

**View → Show → Material** is checked **on by default**. It controls both the
translucent stock surface and its outline; switching it off does not disable
collision checks or remove saved stock data. **Toolpaths** is independently
selectable in the same Show group.

After generation, **Calculated operation output** offers:

- **At the playback position** (0.2.90; selected after slicing) — the material
  as it stands where the [playback](../gui.md#inspecting-generated-paths)
  cursor is: every cut of the program up to that line, and the move in
  progress as far as the tool has come along it. It follows the cursor while
  playing, stepping and scrubbing, forwards and back.
- **Initial material** — the allocated blank before machining.
- An entry for each operation, in execution order — material after that
  operation has completed all its depth passes.

Selecting an operation's result shows
that material surface and limits visible path layers to its operation boundary.
Initial material hides generated paths/tool marker and disables the layer
slider and [playback bar](../gui.md#inspecting-generated-paths) until a machined
result is selected. With an operation's result selected the layer slider and
playback can inspect different paths, but the material stays that operation's
snapshot; only **At the playback position** follows the cursor.

The material at the playback position is a height field: one flat column of
material per grid cell, at the [material grid resolution](../settings.md#material-grid-resolution)
or coarser (at most 400,000 cells, and drawn at about 220 cells a side). It
shows no undercuts and no detail finer than a cell. Ball and V cutters are
replayed as stacks of cylinders and arcs as chords, as in the operation
results. The operation results are drawn from exact sweeps and are finer.
The window replays the cuts itself, a few hundredths of a second at a time:
after slicing a long program the material is seen being cut up to the cursor
for a moment (about 2 s for a 55,000-move program) while the window stays
responsive. As the replay passes them it keeps up to 48 states (32 MB
together); going back restarts from the nearest one before the cursor.

Snapshot labels include group/operation indices so repeated
operation names are distinguishable.

Prepare shows the original blank with the placed model. Preview shows the
selected calculated output. After model/material/setup edits, calculated
outputs are invalidated until regeneration; stale surfaces must not appear
as current machining results.

### Example: blank, then pocket output

![Calculated initial material](../pictures/cam-material-initial.png)

![Calculated material after the annular pocket](../pictures/cam-material-after-pocket.png)

The first result is the rectangular blank; the next shows the annulus removed
to Z-15. The boss, raw outside corners, central bore stock and bolt-hole stock
remain because this operation does not machine those later features. Toolpaths
are hidden in these two captures, not deleted from output.

![Material with the generated cutting and lead movements](../pictures/cam-material-lead-paths.png)

This view adds one generated depth pass and its leads. The illustrated tool
uses demonstration non-iron-metal data (3 mm diameter, 200 SFM, 0.025 mm/tooth)
and automatic Pocket axial depth 25% D. It is not a manufacturer-qualified
recipe. All images are actual application captures with isolated settings;
the checking grid was 0.5 mm at capture time (the default is now 0.2 mm) and
the visible surface is display-decimated. This capture predates short retracts
and stay-down entries, so its entry/travel moves still rise to safe Z; current
output enters as described under [Lead-in](#lead-in).

## Resolution and display limits

The global **Material grid resolution** setting ([Settings](../settings.md))
requests the height-field cell size (default 0.2 mm). The **Maximum grid
cells** limit (default 2,000,000) coarsens larger blanks and warns when it
does. The previous machine `stock_resolution` field is ignored. The actual
resolution is logged and shown with the selected output. The display mesh is further bounded to roughly 100×100 cells;
its visual sampling is not the complete checking grid.

Sub-cell features can be missed or represented imperfectly. Centre-sampled
cylindrical cutter sweeps are not exact swept-volume collision tests. Use a
finer requested resolution for small tooling/features, review performance,
and independently verify actual tooling/fixtures. There is no safe inference
from a smooth-looking or warning-free display.

## Lead-in

Operations expose **Lead-in** and **Lead-out** (*Every entry*, *Layer
entry*, *None*), a lead length, the lead-in angle and the **lead-out angle**.
The lead-out carries on **forward** from the end of the cut, at the cutting
feed, rising by an **arc** off the path whose radius is the lead length (the cutter's diameter unless a length is entered), to 0.99 of that radius (since 0.3.30;
never above safe Z), so the cutter neither stops nor slows where it leaves
the wall and lifts off tangent to its cut. Where the way out is shorter than
the arc (a closed contour shorter than it, a section cut short by a tab) it
climbs at the **lead-out angle** instead (default 10°; 0 keeps it level).
Three-axis and 4-axis leads have the same shape (`lead_shape.py`).

**Arc** (a box beside Lead-in and beside Lead-out, since 0.3.33) chooses the
shape of each lead:

| | Arc unchecked | Arc checked |
|---|---|---|
| Lead-in (default: unchecked) | A straight ramp at the lead-in angle. | An arc that meets the path tangent to it at its start, its radius the lead length, where the drop onto the path fits in that arc (up to 0.86 of the radius); else the ramp. |
| Lead-out (default: checked) | A straight ramp at the lead-out angle (0: level). | The arc off the path described above, where the way out is at least as long; else the ramp. | A closed path carries on around past its start (already cut); an open
path carries on straight along its final direction. A lead-out only ever
passes over space already cut: if any of it would meet material — mostly a
slot, an open path ending at a wall, a tab or uncut stock — there is no
lead-out and the tool retracts straight up. (Pulling sideways away from the
wall would be the ideal exit; it is not attempted yet.) Zero length requests an automatic lead.
Drill/one-point paths keep their vertical drilling entry.

Every operation — Pocket (flat or limited by the model surface), Profile, Drill
and Contour — uses the same entry/exit rules from the shared CAM motion planner
([architecture](architecture.md)):

- **A lead-in replaces a plunge only when the descent would enter material.**
  If the cutter column at the path start is already clear down to the cutting
  depth (for example a repeat pass in a cleared pocket), the tool descends
  through verified air as an **approach** move (lead-in base feed, Preview
  feature *Air cut*) and no ramp is emitted. Without allocated stock the
  material is unknown: the entry is treated as entering material.
- **One lead rule for flat and surface paths** (`leads.path_ramp`, used by
  `EntryExitPlanner.entry`): the ramp walks back along the path itself —
  around a closed path (a helix) or back and forth along an open one (a
  zigzag) — descending at the lead-in angle and never below the path, so a
  flat Pocket contour, a model-limited Pocket path following the surface and a
  Contour line all enter the same way. Exits (`EntryExitPlanner.exit`) follow
  the already-cut path back by the same rule.
- **Lead-in** and **Lead-out** are each *Every entry*, *Layer entry* (lead-in
  only on the first entry of each layer/depth, lead-out only on its last exit)
  or *None* (entries plunge at the plunge feed; exits retract). Files saved
  with the former checkboxes open as *Every entry* (checked) or *None*.
- Exits follow already-cut geometry only, and are skipped after a path that
  removed no material. See [Contour leads and engagement](surface-operations.md#contour).

For each entry (start of a pass, or a path that cannot stay down), the emitter:

1. **Stays down when it can.** When a planar path starts at the current
   cutting depth, the planner checks the whole straight move against current
   stock. If the cutter sweep is already clear, it feeds straight to the next
   start without a lead-out, retract, or new ramp. For a deeper pass, it can
   similarly feed across the previous floor to a verified ramp start and ramp
   down from there. These travels use `G1` at the rapid XY feed to guarantee a
   straight line and carry the comment `stay at depth: cleared by the previous pass`.
2. Otherwise it retracts only as far as needed: to **Short retract clearance**
   (default 1 mm) above the highest current material under the cutter along
   the XY travel, never above safe Z. The height grid cannot see a skin of
   stock thinner than one of its cells (along a wall the previous tool left),
   so below the stock's top the recorded cutter sweeps must show the whole
   cutter clear along the way at that height; where they do not, it goes
   0.5, 1, 2 or 4 mm higher, the first they show clear, else to the clearance
   above the stock's top (since 0.3.48: before, straight to safe Z). It
   rapids across; then **rapids down** to
   the ramp start, **Lead-in start above material** (default 0.5 mm) above the
   local material. The first entry after start-up or a tool change comes from
   safe Z.

No feed move descends through air from safe Z or from a clearance plane. On
the example flange + counterbore setup, every depth pass after the first
of each operation (19 entries) now begins without any retract.
3. Follows the selected path down to cutting Z without exceeding the
   operation’s lead-in angle (10° by default). A closed loop is followed
   backwards from its seam so the ramp arrives moving in the cut direction;
   an open line is followed from its start.
4. Executes the normal path and eligible stay-down links.

The ramp is never skipped for lack of length. When the path is shorter than
the configured ramp needs, the entry keeps following the same path:

- **Closed contour — helix along the contour.** The ramp circles the loop
  as many times as needed, descending continuously. A 4 mm counterbore
  contour (≈12.5 mm around) needing ≈40 mm of ramp for a 7 mm drop circles it
  a little over three times.
- **Open path — zigzag.** The ramp goes to the end of the path and back,
  repeatedly, descending on every leg, and finishes at the path start.

Either way every XY point lies on the operation's own validated cut path:
the ramp never leaves the region the operation cuts and never invents a
tangent extension into a retained wall. It is a sequence of linear G1
segments, not a G2/G3 helix macro. Generation logs how many ramps needed a
helix or zigzag. The lead feed is independently calculated/unlocked. Ramp
segments are subdivided and each is classified against current material like
any other cut: a contacting lead-in is normally **Slot**, so it runs at
*lead base × Slot factor* (the operation's Slot override, or the machine's
Slot modifier). A ramp segment still in air runs at the plain lead base.
Every segment is checked against the current material.

Only a path with no length (a single point) cannot ramp; it reports a
**LEAD WARNING** and enters vertically. That warning still requires review:
the program cannot certify that the physical tool can plunge. Drill
operations plunge by design. A typed lead length longer than the slope needs
simply lengthens the ramp (more laps or legs); it never permits leaving the
selected path.

## Lead-out

Before a required retract at the end of a contour chain, lead-out carries on
forward for a short distance (around a closed contour, or straight on from an
open path where that is already clear), rising by an arc off the path (at the
lead-out angle where the way out is shorter than the arc) at the cutting feed,
then retracts. Where carrying on would cut, the tool retracts
straight up instead. On a short
section (for example a path split by a holding tab), the exit is shortened to
its available length rather than silently omitted. It is omitted
between paths that will stay down. The current height field checks the exit
against remaining material; an uncertain/contacting exit is skipped and a
retract is used instead, with a log explanation.

Lead-out is not a workholding strategy, a tab generator, or a guarantee of
zero exit marks. Leads have their own Preview features and rate metadata.
Disable leads explicitly when using an alternative qualified entry/exit plan.

## Progressive collision checks

With allocated stock, the emitted-motion pass checks against **current**
remaining height-field material:

- A rapid through material already removed by an earlier path/operation is
  no longer automatically flagged merely because it crossed the original blank.
- A rapid into remaining material is reported with the program line number.
- Unexpected/unclassified feed contact, spindle-off contact, below-bottom
  motion and excessive uncleared entry depth are reported. Entry depth is
  measured for vertical plunges and over-steep ramps only, counting material
  the move itself descends through; a helix or zigzag within the configured lead-in angle beside an uncut
  wall is side cutting, not an axial plunge.
- Intended G1 cuts, plunges and leads remove material only while the spindle
  is on. A rapid never removes material in the model.
- Upward vertical withdrawals are treated as retracts, as previously; the
  system does not certify the initial unknown physical tool position.

General original-stock containment, safe-height, controller-state, tool-change
and unsupported arc/cycle checks still apply. Arbitrary custom arcs/controller
macros are not converted into accurate removed volumes. Stock checking and
engagement analysis are not a substitute for a controller-aware simulator.

Warnings are logged, shown after generation and retained for export
confirmation. Mixed-hand and lead warnings are not discarded when stock checks
run. Tool-number reuse across different profiles is also a warning.

**Tool reach.** Since 0.3.11 nothing is refused for depth. The program is
made, and every move, cutting or not, is checked against the material as it
stands just before it, for the three parts of the tool above its flutes:

| Part | From (above the tip) | Width |
|---|---|---|
| Shank | the tool's **Flute length** | the tool's **Shank diameter** (0: the cutter's) |
| Chuck | the tool's **Stickout length** | the machine's **Chuck diameter**; without one 19 mm (an ER11 collet nut, the smallest common one) |
| Spindle body | stickout + the machine's **Chuck stickout** | at least the chuck's and 19 mm (its own width is not known) |

A move on which a part meets material (more than 0.05 mm of it, the grid's
rounding) is shown in **Preview as Collision** (magenta, whatever the
*Highlight conflicts* setting), and each part that met material gets one
warning: how many moves, the first line, where (X, Y, tip Z), how far into
the material, and what to change. Step to the line in Preview to see the
tool drawn there (with **Show the tool** and its Stickout length entered).

What this means for a pocket deeper than the flutes:

- **A shank no wider than the cutter** follows the cutter down the walls it
  cuts, so a deep pocket cut in steps no deeper than the flutes is clear. It
  meets material only where a step goes deeper than the flutes into material
  not yet cut.
- **A wider shank** (a 1 mm cutter on a 1/8 in shank, say: the catalogue's
  small cutters are entered that way) rubs every wall more than a flute length
  deep, and those moves are flagged.
- **The chuck** goes into the part only where the pocket is wider than it; in a
  pocket narrower than the chuck, or beside a wall, it is flagged as soon as
  its face is below the material.

The check uses the material grid (Settings → Material grid resolution), so it
is as fine as that grid, and checks the tool as a straight cylinder per part:
a tapered or necked shank is not modelled. 0 for a length means not set, and
that part is not checked; the tool library shows an unset (or
flute-shorter) stickout in orange, and before slicing the operation's End Z
is orange where its depths alone suggest a part may meet the stock. Validate
what tool is actually installed, not just the simulated requested tool.

[Stock allocation](stock-and-safety.md) · [Cutting data](cutting-data.md) ·
[Engagement controls](engagement-and-feeds.md)
