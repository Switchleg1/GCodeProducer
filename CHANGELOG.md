# Changelog

What changed in each build, newest first. One or two lines each; the guides
under `docs/` describe how things work now, and
[the working notes](docs/cam/development-notes.md) keep the measurements and
dead ends behind the CAM entries. Names are those in use at the time: *3D
Pocket*, *3D Contour*, *Waterfall*, *Slot* and *Engrave* are today's Pocket
(limited by the model surface), Contour and Profile (Middle).

Nothing here is qualified on a machine: figures are estimates and geometric
replays.

## 0.3.60 (2026-12-12)

- **Manual support blocks:** removed **+ Add** and aligned the controls in two
  equal columns. Both **Delete selected** and **Remove blocks** remain.

## 0.3.59 (2026-12-12)

- **Model dock: no more gaps round Support.** With Manual blocks the dock
  spread a large empty space above and below the Support pane: the hidden CAM
  material pane in the same place still counted towards its height.

## 0.3.58 (2026-12-12)

- **FDM → Model → Infill modifiers** (under Support): draw a rectangle or a
  circle on a drawing plane, then click its top; inside it the model is
  printed solid (100 %), empty (0 %) or at its own infill density. Every number
  can be typed. Modifiers are saved with the model and follow it. See
  [Infill modifiers](docs/fdm/infill.md#infill-modifiers).

## 0.3.57 (2026-12-12)

- **Libraries → Machines → Speed limits → Max travel speed Z** (FDM, default
  10 mm/s) caps every Z move that is not a retraction: layer changes, Z-hop,
  the lift between models and the end lift (`{travel_z_feed}` in templates).
  Z moves no longer take the feed of the move before them.

## 0.3.56 (2026-12-12)

- **FDM → Process → Layers → Print order**: print by layer (default) or
  finish one model at a time. Sequential prints keep list order unless a
  different order is needed for clearance. Messages shows the sequence.
- **Libraries → Machines → Carriage**: enter the four distances from the
  nozzle or a round radius, and the gantry clearance. Missing measurements
  or an unavoidable conflict stop sequential generation with a warning.
  The check includes support, skirts and brims. See [Print order](docs/fdm/layers.md#print-order).

## 0.3.55 (2026-12-01)

- **FDM speeds: one Print speed, every feature a percentage of it.** Speed &
  travel now has **Speeds** (Print speed, Travel speed, Acceleration) and
  **Speed by feature (% of Print speed)**: outer wall, inner walls, infill,
  solid infill, top solid infill, support, support interface, skirt / brim,
  gap fill and first layer, each a percentage with the speed it comes to
  beside the box. The default percentages give the speeds the features had
  (30, 45, 60, ... mm/s at 50 mm/s): a default process slices to the same
  program.
- **Processes saved before this build** hold feature speeds in mm/s, which
  are not read as percentages: Messages names them when the process is
  opened, and those features start at the default percentages. Set them
  again and save.

## 0.3.54 (2026-12-01)

- **Fixed: skirt and brim were laid through the support**, which was then
  printed on top of them (over-extrusion on the first layer). Both went
  round the model alone. Now the skirt goes round the model and the support
  of every layer it is printed on, and the brim goes round the part and the
  first layer's support as one shape; a gap between part and support too
  narrow for a brim line from each side gets none. On a plate on a pillar
  with support out to the plate's edge: 41 mm² of skirt and 183 mm² of brim
  lay under support; none now.
- A model lifted off the bed on support gets its brim round the support
  (before: "no brim (the model does not touch the bed)").
- Skirt / brim runs after Support whatever order a saved process lists them
  in. Prints without support are unchanged.

## 0.3.53 (2026-12-01)

- **Place blocks shows what a click would place**: under the mouse, the
  block it would place in pink, or a red square on the bed where it would
  place none (no model above the point). Both colours are in Settings →
  Prepare: support blocks. Finding the block now tests only the triangles
  over the point (a 2-million-triangle relief: 0.5 s a click before, under
  a millisecond now, after a second to sort them once).

## 0.3.52 (2026-12-01)

- **Fixed: the FDM Support pane's rows were spread apart.** It shares its
  place with the CAM material pane, which is much taller, and was
  stretched to that height: the gaps went between Block size, Position,
  Size and the note. The place is now as tall as the pane shown, and the
  dock's spare height goes below it.

## 0.3.51 (2026-12-01)

- **Model pane: Center on bed, Center in material, Top to Z0.** *Center*
  is now *Center on bed*; beside it **Center in material** centres the
  model in the CAM material (offered when the material has a size), then
  *Top to Z0* (*Drop to bed* for FDM). The row now sits under Rotate, Scale
  and Lock scale and over Lay flat, Place on face and Reset.

## 0.3.50 (2026-12-01)

- **Fixed: the README collage and the new guide pictures were missing**:
  `.gitignore` left out every `.jpg` under `docs/pictures` (its exception
  named `docs/` only), so 0.3.49's pictures were never committed. They are
  now, and a docs test fails if a picture there is ignored.

## 0.3.49 (2026-12-01)

- **Dropping a work session (`.gcpsession`) on the window opens it**, as
  File → Import work session does, and both first ask whether to save the
  current work: Yes saves it (cancelling the file name cancels the
  opening), No opens without saving, Cancel keeps the current work. The
  question is in Settings → Messages like the others; *Don't show this
  again* with No opens sessions without asking from then on. (A dropped
  session used to be read as a model and fail.)
- **Pictures:** the README opens with a collage of the four kinds of work
  (the cat paw relief's Contour, an FDM print, a part turned on A, a laser
  image); the Contour, 4-axis, laser and GUI guides have new captures.

## 0.3.48 (2026-12-01)

- **Travels no longer go to Safe Z where a little higher is enough.** A short
  retract the recorded cutter sweeps could not show clear (a skin thinner
  than the height grid's cells may stand along a wall) went all the way to
  Safe Z. It now goes 0.5, 1, 2 or 4 mm higher, the first the sweeps show
  clear, else 1 mm (the retract clearance) above the stock's top. On the
  cat's paw relief (1/8 in Pocket, 2 mm ball Contour) 919 of 2,198 travels
  went to Z8: rapid Z travel 52.3 m to 13.9 m, estimated time 9 h 08 min to
  8 h 43 min, the same warnings. The relief example: 13 s shorter.

## 0.3.47 (2026-12-01)

- **Messages ends every slice with an Info line**: how long it took, how
  many operations it made (layers, for a print), its lines and the machine
  time, e.g. "Slice: Sliced in 3.2 s: 4 operations, 12,345 lines, machine
  time 1h 02m 03s".
- The README describes the workflows (FDM, CAM 3D, CAM 3D 2Sided, CAM 4D,
  Laser 3D, Laser 4D) and what each makes.

## 0.3.46 (2026-12-01)

- **Fixed: a 4-axis Pocket cut through the holding tabs' rods.** Planned at
  its held angle as three-axis work, it was given no tabs, so a Pocket
  reaching the axis could cut a rod through and free the part. It now keeps
  out of the box round each rod below the rod's top, as a three-axis Pocket
  keeps a tab, and its links go over them.

## 0.3.45 (2026-12-01)

- **Laser 4D shows the turning material burnt away** in Preview, as CAM 4D
  does: *Calculated operation output* has the material as placed and after
  each operation, drawn round the axis. The material at the playback
  position is not shown (nor is it for CAM 4D).

## 0.3.44 (2026-12-01)

Steps 6 to 8 of the [code quality plan](docs/code-quality-plan.md): each
kind of work's parts under the same names, chains of conditions as tables,
long functions split, constants files split. One visible change:

- **A laser machine's Rotary axis settings read as a CAM machine's**:
  "Rotary top speed" (was "Rotary max rate"), and the Feed on turning moves
  choices name the controllers that read F each way. The laser's work
  area, rapids, Max feed and rotary settings are now the CAM machine's,
  with the laser's own defaults.

## 0.3.43 (2026-12-01)

Step 5 of the [code quality plan](docs/code-quality-plan.md).

- **The saved form of an operation changed**: laser and 4-axis settings are
  kept in groups of their own. **Operations saved by earlier versions are
  left out** when a setup is opened, named in a warning, and need to be made
  again; the rest of the setup is read (as decided for this step: no
  migration).
- No other change to what the program does: a CAM layer says what it is a
  pass of in one declared record, and a toolpath's per-move data (cutting
  conditions, 4-axis phases, laser power) is one declared record.

## 0.3.42 (2026-12-01)

- **An operation may plan up to 8 million points or moves** (was 2 million
  for a Contour, a Pocket's wall contours and a 4-axis Contour): a fine
  finishing spiral was refused with "too many surface samples". One limit
  per kind of operation in one table (`MAX_MOVES` in `cam_constants.py`),
  all 8 M; the other 2 M figures (working batch size, material grid cells)
  are named constants there too. Planning such a pass takes memory: about
  100 bytes a point.

## 0.3.41 (2026-12-01)

Step 1 of the [code quality plan](docs/code-quality-plan.md): one table of
what each kind of work offers.

- **Cutting strategies have one name and one order in every workflow**:
  Wall-parallel contours, Raster lines X, Raster lines Y, Spiral from the
  centre, Adaptive clearing; Raster around A, Raster along X. Laser work
  used "Lines along X", "Wall contours" and its own order.
- **Workflow "CAM 4 Axis" is now "CAM 4D".**
- **A laser Contour can be burnt in Wall-parallel contours.**
- Operation kinds are listed in one order (Pocket, Profile, Drill, Contour).
- A Pocket's wall contours are saved as `wall_parallel`, as a Contour's are
  (they were `contour`). **A setup saved before this with a wall-contour
  Pocket loses that operation**: it is reported as left out when the setup
  is read, not converted. Make it again.
- A strategy a kind of work does not have is refused with one sentence
  naming those it has. A 4-axis Contour holding a three-axis strategy was
  cut round the axis without saying so; it now takes the work's first
  strategy when it is selected in the Operation pane, and is refused if
  sliced unseen.
- A new 4-axis laser Contour starts with Raster around A (it was along).

## 0.3.40 (2026-12-01)

- **Fixed: a laser Contour's spiral failed with "too many surface samples"**
  at a fine line distance over a large area (0.1 mm over 190 mm). Its points
  are now at least 0.5 mm apart along it (its power is still worked out
  every line distance), and a pass may have up to 8 million moves.
- The spiral's stretches are no longer joined along the edge of the area,
  which burnt that edge again at every turn: the beam crosses with no power.

## 0.3.39 (2026-12-01)

- **Spiral from the centre** for a laser Contour: its turns a line distance
  apart, then a pass round the edge of the area, the power from the model
  under each move as for lines.

## 0.3.38 (2026-12-01)

- **Fixed: a laser Pocket's wall contours (and the pass round its edge) cut
  straight lines across the work.** Neighbouring moves of the same power
  were made one move even round a corner, so a ring at one power became a
  chord (up to 207 mm long through the cat's paw relief, at full power).
  Moves are now joined only where they also go the same way. Lines (and a
  Contour, which is all lines) were not affected.

## 0.3.37 (2026-12-01)

- **A laser Pocket stops at the model**, as a CAM Pocket limited by the model
  does: its whole selected area is crossed, and every move is burnt with the
  power the model's depth under it gives (full where the model is a depth of
  cut below the pass, off where the pass above reached it). A Pocket on the
  top of the material burnt only outside the model.

## 0.3.36 (2026-12-01)

- **A laser Contour covers the whole selected area.** Where no model is under
  the beam every pass now burns at full power (the beam was off there). New
  box **Only over the model** (unchecked) keeps it off there.

## 0.3.35 (2026-12-01)

- **Fixed: laser work on a machine without a Z axis drew an opaque plate at
  Z0**, over the model in Prepare and over the paths in Preview (they showed
  only from underneath). Its work volume had no height, which the views took
  for a printer's bed. Laser work now looks as CAM work does: translucent
  material with the model inside in Prepare, the material burnt away with
  the paths in it in Preview.

## 0.3.34 (2026-12-01)

- **Laser Preview shows the material burnt away**: every burning move takes
  it down to the bottom of what it burns, as wide as the beam (at least
  three quarters of a material-grid cell). At the playback position, before
  any pass, and after each operation. Laser 4D material is not shown.

## 0.3.33 (2026-12-01)

- **Arc boxes beside Lead-in and Lead-out.** Each lead is an arc (tangent to
  the path, the lead length as its radius, where it fits) or a straight ramp
  at its angle. Lead-in: a ramp unless checked. Lead-out: an arc unless
  unchecked. Three-axis and 4-axis work alike.
- **Color by: Laser power** in Preview for laser work, chosen when laser work
  starts: every burning move by its share of the operation's Max power.
- **Laser passes are drawn at their depths**, also for a machine without a Z
  axis: a move at the bottom of what it burns, which is the pass's depth at
  full power and the model's surface where the model is above it.

## 0.3.32 (2026-12-01)

- **Laser work: workflows Laser 3D and Laser 4D.** CAM's setup (material,
  picked geometry, reference shapes, the Turning axis) on a laser machine,
  with the beam as the one tool. Operations: Profile (engrave or cut along
  edges and reference shapes), Pocket (lines along X or Y, or wall contours;
  never adaptive) and Contour (a relief or an image: the power of every move
  from the model's depth under it, full where the model is below the pass,
  off where the material is already down to it). Settings: depth of cut per
  pass, passes, max power, feed rate, distance between lines, air assist.
  With a Z axis the head follows the depth of each pass; without one (work
  area Z 0) Z is never written and the beam is taken wider with depth by its
  focal angle. No collision checks: only the work area. Laser 4D has Contour
  (lines along or around the turning axis).
- **Laser machines** in the library (workflow Laser): work area, rapids and
  Max feed, rotary axis, air assist, beam diameter at focus, focal angle, S
  at full power, laser on and off, G-code. Two built-ins.

## 0.3.31 (2026-12-01)

- **Images as height maps.** A PNG, JPEG, BMP or GIF added like an STL is
  made into a solid whose top stands as high as the image is bright (width,
  relief height, base, lighter or darker higher, most points across), saved
  as `<name>.heightmap.stl` beside the image and opened. For every workflow.

## 0.3.30 (2026-12-01)

- **Leads have one shape in three-axis and 4-axis work** (`LeadShape`): in by
  a straight ramp at the Lead-in angle (the 4-axis arc in is gone), out by an
  arc off the path whose radius is the lead length (new in three-axis work,
  where the lead-out climbed at the Lead-out angle; that angle is now used
  where the way out is shorter than the arc). Programs with lead-outs change.
- 4-axis rapids state their rate (F), as three-axis rapids across do: the
  estimated time of a 4-axis program counted them at the cutting feed.
- Machine edges first weighs the ramp in and the arc out of every line.

## 0.3.29 (2026-12-01)

- **A Contour after other operations takes what they left**, a depth of cut
  at a time, instead of stepping down from the top of the material again
  through air. The first pass is on the model wherever no more than a depth
  of cut was left; the passes after it go only where more was (wall skins,
  places the larger cutter could not reach), lifting over stretches with
  nothing to cut longer than 10 cutter diameters. Cat's paw relief, 2 mm
  ball after a 1/8 in end mill: the Contour from about 11 h 30 min to 3 h 15
  min. The relief example was recorded again (machine time 1444 s to 1215 s).

## 0.3.28 (2026-12-01)

- **4-axis Pocket (3+1).** A Pocket in a 4-axis setup turns the stock to one
  angle and holds it while X, Y and Z cut, planned as a three-axis Pocket on
  the part as it lies there. The angle is the picked face's (**Turn to the
  picked face**, turned to face up) or the one entered (**Hold A at**). It
  starts from the turning stock as the operations before it left it, and
  leaves its cuts in it for those after.

## 0.3.27 (2026-12-01)

- **4-axis leads in and out.** A 4-axis Contour pass comes down onto its path
  along it: by an arc tangent to the pass where the drop fits in one of the
  cutter's diameter, else by a ramp at the Lead-in angle (a spiral on round
  the turn it starts with; a line along the axis along its own start from
  the other direction). It leaves along what it cut, rising by an arc (a ramp
  at the Lead-out angle where there is no room). The operation's Lead-in and
  Lead-out choices (every, layer, none) apply. Zombie Hunter head: about 10
  min more in all.
- The turning stock cut by a pass that turns back on itself is cut with the
  cutter's whole footprint where it turns.

## 0.3.26 (2026-12-01)

- **Machine edges first**: a checkbox on a 4-axis Contour (on by default) for
  cutting the outer passes of a block in lines at its corners (0.3.25);
  unchecked, every pass is the spiral.

## 0.3.25 (2026-12-01)

- **The outer passes of a 4-axis Contour on a block are cut in lines along
  the axis** at the block's corners, where turning the stock round would be
  mostly air at the rotary's top speed, while that is clearly quicker; the
  passes further in are the spiral. Zombie Hunter head roughing: 1 h 56 min
  to 1 h 48 min (the first two passes 3.0 and 4.6 min instead of 7.8 and
  7.4).

## 0.3.24 (2026-12-01)

- **Fixed: a 4-axis finishing Contour cut deep into the part.** Where one of
  its passes started past the full turn beside an end face (the deeper
  passes, over what the earlier cutter could not reach), its opening turn
  ended a whole turn short of where its spiral began, and the cutter went
  that turn in one move while coming down: a helix through the part, up to
  15 mm deep on the Zombie Hunter head, on most of the deeper passes.
- **4-axis passes no longer cut the corner off an edge.** Falling off an edge
  between two points of the spiral (the 2 mm ball fell 5 mm between points
  0.09 degrees apart) the cutter went straight to the lower point, through
  the edge; it now goes across and then down, or up and then across.
- The turning stock left by a one-way Raster along pass was taken to stand
  where its cutter, riding up onto an end face, had already cut; a Contour
  after it went over that place again and again in air.

## 0.3.23 (2026-12-01)

- **A 4-axis Contour after another one takes what that one left**, a depth
  of cut at a time, rather than stepping down from the stock again. A
  finishing Contour after roughing failed with "too many points"; on the
  Zombie Hunter head it now makes 50 passes, the first four over the whole
  part and the rest only where the 1/8 in ball could not get in, lifting over
  stretches with nothing left.
- **4-axis rapids state every axis.** After a tool change (or at the start
  of the next tool's file) the program wrote only X and the angle, leaving Y
  where the machine happened to be; the stock replay took the cutter to be
  150 mm to the side, so the checks and the material shown after the second
  tool were wrong.
- The stock replay's holder check is quicker (the reach of the stock along
  the axis is worked out once per refresh, not per move).

## 0.3.22 (2026-12-01)

- **4-axis heights from the model's triangles.** The cutter's height (flat end
  or ball, over the axis or to its side) is worked out by the drop-cutter
  test against the triangles under it. It now goes down into a groove
  between fins and the like, which the distance-from-the-axis model held
  shut. Checked against a fine sampling of the triangles. Planning takes
  about twice as long.
- **Reach into crevices with Y** (X for B) on a 4-axis Contour (Raster
  around): where over the axis the cutter stays off the model, it slides to
  the side, upright, from where it fits, and comes back; at most the limit
  given, eased in and out, every point's height worked out where the cutter
  is. The turning-stock replay and its checks follow the cutter to the side.
- The turning stock is cut, and checked, for moves to the side of the axis
  (they were left out).

## 0.3.21 (2026-12-01)

- **Fixed: a flat cutter in 4-axis work could go slightly into steep or upright
  faces.** Over a spoke of model leaning away from it, its height was worked
  out as a ball's (where the ball's side would touch), not where the spoke
  leaves the flat end's side, which is higher. Seen on a part with upright
  walls: up to 0.01 mm into them. Ball-nose cutters were right. The turning
  stock was cut the same way and is corrected with it.

## 0.3.20 (2026-12-01)

- **4-axis Contour strategies**: the Cutting strategy list in a 4-axis setup
  offers **Raster around A/B** (the spiral, as before) and **Raster along
  X/Y**: lines along the axis, the stock turned a stepover between them,
  joined at their ends (Meander) or cut one way with a lift and return above
  the pass's material. The three-axis entries are not offered there (a
  Contour that has one is cut round the axis); the 4-axis ones are refused in
  three-axis work.
- The turning-stock model is cut at the middle of each cell (it was the far
  side): a cut beside a cutter's edge no longer leaves whole spokes that
  every later check found. Moves along the axis are cut row by row, and the
  checks only look closely where the stock stands high enough to matter.
- The 4-axis log gives the share of the cutting length through air.

## 0.3.19 (2026-12-01)

- CAM Prepare: **Alt+drag** moves the material in X and Y, **Ctrl+Alt+drag**
  moves the model and the material together (Ctrl+drag still moves the model
  alone). The view's hint says so when material is allocated.

## 0.3.18 (2026-12-01)

- Holding tabs: Width / Diameter and Height show "mm" in the box, not in the
  label. A test now refuses a unit in brackets on a form label.

## 0.3.17 (2026-12-01)

- **4-axis: the stock beyond the model is cut down to the holding rods.** At
  an end where a holding tab's rod runs to the end of the stock, the passes go
  on to the stock's end (the cutter's edge to it, plus Material boundary);
  an end without a rod is left whole, as before.
- Beside a flat end of the model the passes now make one full turn as close
  to the face as the cutter gets, so the stock against it is cleared (it was
  left up to a stepover wide and as high as the face).

## 0.3.16 (2026-12-01)

- **Holding tabs in 4-axis work** are rods on the turning axis: click the part
  where it should stay joined (Place tabs), and a round rod of the tab's
  width (now **Diameter**) runs on the axis from there to the nearer end of
  the stock (or the end chosen). The Contour keeps it as part of the model,
  so the part is not cut through where it comes down to the axis; the
  replayed stock keeps it too. The tab pane shows a diameter and no height in
  4-axis work.

## 0.3.15 (2026-12-01)

- **4-axis Contour plans in seconds, not minutes**: the model's heights are
  found only at the points the spiral goes through (every pass follows the
  same spiral), with the model's spokes taken in blocks that are passed over
  when they cannot lift the cutter. A 90,000-triangle head: over ten minutes
  to about 25 s.
- **A model of the turning stock.** The 4-axis program is replayed against
  it: rapid moves into the stock, and the shank, chuck and spindle body
  meeting it, are reported and shown as Collision; Preview's Calculated
  operation output shows the stock as placed and after each operation.
- **Air** on a 4-axis pass (the corners of a block cut round) is shown as Air
  and fed at the rapid feed, within the rotary top speed and Max feed.
- Fixed: a 4-axis pass now goes a turn further at each end than where the
  spiral last finds material (there could be some at other angles, which a
  later, deeper pass then cut in one go), and comes down to clear of what
  earlier passes may have left near its start rather than a depth of cut
  above its first point.

## 0.3.14 (2026-11-29)

- **4-axis machining, first step** ([guide](docs/cam/four-axis.md)). Workflow
  **CAM 4 Axis**: the stock turns about the middle of its cross-section, along
  X (written `A`) or along Y (`B`), chosen in the Setup pane. The axis is
  marked in both views by a circle on each end of the stock.
- Stock **Shape**: Block or **Round bar** (one Diameter); Auto centres the
  stock on the model. Safe Z is above everything the turning stock sweeps.
- **Contour** in a 4-axis setup spirals round the model: a full turn at each
  end and a stepover along the axis per turn, the cutter over the axis
  following the surface in Z, repeated from the outside in by the depth of
  cut. No picked geometry. Flat and ball-nose cutters.
- Feeds on turning moves are written for the surface speed asked for, for a
  controller that times all axes together (GRBL family, default) or XYZ only
  (LinuxCNC, Mach): machine → Rotary axis, with a top speed for the axis.
- Preview draws a 4-axis program on the part, the tool leaning with the
  stock's angle.
- Not yet: any check of a 4-axis program against the material (collisions,
  shank and chuck, material display), Pocket / Profile / Drill on turning
  stock, air skipping. Not run on a machine.

## 0.3.13 (2026-11-29)

- A fixed-rate tool run at an unlocked spindle speed has its feeds scaled to
  that speed too (they were used as entered, so the chip changed with the
  speed). Capped or calculated speeds already took the feeds with them; the
  spindle speed's orange note now says so.

## 0.3.12 (2026-11-29)

- **A feed over the machine's Max feed slows the spindle with it.** The cut
  feed is limited to the Max feed and the spindle speed lowered in the same
  proportion, so the chip load is kept; lead-in, plunge and engagement feeds
  follow from the limited feed. Not below the spindle's minimum (the chip is
  then thinner, and said so); an unlocked spindle speed is kept. The
  Operation pane shows both in orange with the reason.
- A fixed-rate tool whose speed the machine caps has its feeds lowered in
  the same proportion.
- Slot and High engagement moves, being percentages of the limited feed, now
  run slower on a machine whose Max feed limits the cut feed (the relief
  example: 1,242 s to 1,444 s estimated).

## 0.3.11 (2026-11-29)

- **Deeper than the flutes is no longer refused.** The program is made and
  every move is checked against the material as it stands for the shank
  (above the flute length), the chuck (above the stickout) and the spindle
  body. Moves where one meets material are shown as Collision in Preview and
  reported once per part with the first line, where, and how deep.
- Tools have a **Shank diameter** (0 = as the cutter); the catalogue's
  cutters under 1/8 in have a 1/8 in shank. Without a Chuck diameter the
  chuck is checked as an ER11 nut (19 mm).

## 0.3.10 (2026-11-29)

- Catalogue tools run aluminium at 1,000 SFM (was 800; 900 to 1,200 is common
  for carbide). Catalogue tools already in a library keep their value until
  deleted and added again.

## 0.3.9 (2026-11-29)

- **Tool catalogue cutting data are for solid carbide:** chip loads from
  published carbide router-bit figures at 1/8, 1/4, 3/8 and 1/2 in
  (interpolated between, proportional below), carbide surface speeds (800
  SFM aluminium, 350 mild steel). Considerably higher feeds than before; the
  machine's maximum feed caps them.
- **O-flute (single-flute) end mills** added to the catalogue: 2 to 8 mm and
  1/8 to 1/2 in.
- An existing library gets the new tools with **Add built-ins**; catalogue
  tools already in it keep their old data until deleted and added again.

## 0.3.8 (2026-11-29)

- The built-in *3 mm flat endmill* and *6 mm flat endmill* are removed: the
  catalogue's *End mill 3 mm* and *End mill 6 mm* replace them, and the
  catalogue is now numbered from T1. Libraries that already have the two
  keep them until they are deleted (Libraries → Tools → Delete).
- `examples/relief-part` now uses *End mill 3 mm*; its recorded figures
  changed with the tool's calculated rates.

## 0.3.7 (2026-11-29)

- **Retraction belongs to the machine.** FDM machines have Retraction length
  and speed; materials and nozzles have percentage modifiers of them. Two
  built-in machines give the starting points: *Generic 220 FDM direct drive*
  (0.3 mm at 20 mm/s) and *Generic 220 FDM Bowden* (1.5 mm at 45 mm/s). A
  material's own retraction length and speed from before are no longer read;
  a machine without the new settings retracts 1 mm at 35 mm/s.
- **More built-in materials:** ASA, Nylon (PA), PC, HIPS, PVA, TPU 95A and
  TPE 85A beside PLA, PETG and ABS (soft filament retracts further and slower).
- **Built-in nozzles from 0.2 to 1.0 mm** with maximum flow rates.
- An existing library gets the new profiles with **Add built-ins** on each
  tab of Libraries.

## 0.3.6 (2026-11-29)

- **Built-in tool catalogue:** 51 cutters with calculated cutting data: end
  mills and ball-nose cutters from 1 to 10 mm and 1/16 to 1/2 in, V-bits
  (30°, 60°, 90°) and engraving bits (10° to 60°). A new library starts with
  them; an existing one gets them with **Libraries → Tools → Add built-ins**.
  The cutting data are conservative starting values from published reference
  figures, **not from FSWizard** (its data are a paid product's and are not
  published); see [cutting data](docs/cam/cutting-data.md#the-built-in-tool-catalogue).
- **Import and export of machines, materials, nozzles and tools as JSON**, in
  the Libraries dialog (Import…, Export…, Export all…) and on the command
  line (`libraries --export FILE`, `libraries --import FILE`).

## 0.3.5 (2026-11-29)

- **Pocket limited by the model, following the surface:** a flat ring cut
  beside one that had ridden a few hundredths of a millimetre above the floor
  (over surface texture) was labelled Slot on that side and fed at the
  slotting rate, though it cut its stepover. A stretch riding no more than a
  tenth of the depth of cut above the floor now counts as having cleared it.
  Also: the closing side of a closed pass that follows the surface was never
  counted as cleared.

## 0.3.4 (2026-11-29)

- **Reducing models on load is removed** (the two settings, and the
  tolerance-based reduction behind them): it did not shorten planning.
  Models are always sliced and machined as loaded.
- The limit on triangles drawn in the Prepare view (250,000 by default) is
  now for **everything on the plate together**; each model is drawn with its
  share by size.

## 0.3.3 (2026-11-29)

- **Large models are drawn from a reduced copy** in the Prepare view
  (Settings → Large models, on by default, 250,000 triangles per model). On
  the 2-million-triangle cat-paw relief, what is rebuilt at every step of a
  drag falls from about 1.2 s and 244 MB to 0.15 s and 26 MB. Placement,
  picking, slicing and CAM still use the model as loaded.
- **Optional: reduce models when they are loaded**, to a tolerance, for
  slicing and CAM too. Off by default. Measured on the same part it does not
  shorten CAM planning (planning time follows the program and the grids, not
  the triangle count), and the surface then deviates by up to the tolerance.
- Fixed in passing: the footprint merge added in 0.3.2 raised an error on a
  mesh whose triangles cross one another; it now falls back to the plain union.

## 0.3.2 (2026-11-29)

- **CAM slicing of large models is faster.** The cat-paw relief (2 million
  triangles, 190 mm square, Pocket by wall-parallel contours limited by the
  model and following the surface, 0.05 mm material grid) did not finish in
  15 minutes; it now plans in about 3.5 minutes (308,000 lines). Three causes:
  - the model's footprint above each depth was rebuilt from the top every
    time a depth asked for the depth above it (following the surface does,
    twice per depth). Each level is now kept and a new one adds only its band;
  - the height grid of the model was filled one triangle at a time in Python
    (100 s here); it is filled in batches (under 2 s, the same grid);
  - the picture of the material after each operation sectioned every cutter
    sweep (97 s here). Past 120,000 cutting moves it is drawn from the
    material grid instead, at the detail of the playback material; a line in
    the log says so. The checks and the playback material are unchanged.
- The Mini Yoda check plans the same program as 0.2.99 again: 0.2.100 had
  rearranged how a placed model's vertices are computed, which moved them by
  a rounding error and the Adaptive plan with them (2,356 s to 2,397 s of
  machine time). The old order of operations is back.
- `examples/relief-part`: the model was inside-out, so its check passed while
  cutting through the relief. Corrected; the check now also records that the
  model is left standing, and shows two open defects it could not see before
  (see its README).

## 0.3.1 (2026-11-29)

- New minor version, at the operator's request. Nothing changed in the
  program since 0.2.104; 0.3.1 is the build that carries everything from the
  0.2 series up to it, including the 0.2.97 code-quality work and the
  0.2.98-0.2.104 changes listed below.

## 0.2.104 (2026-11-29)

- **Automatic depth per pass:** Profile takes the tool's Profile axial depth on
  every side (Middle took the Slot depth); Contour takes a new **Contour axial
  depth** (15% D), which replaces Slot axial depth; Drill takes the Pocket
  axial depth for now. Values saved in a tool's Slot axial depth are not
  carried over.

## 0.2.103 (2026-11-29)

- **Library → Tools:** V angle is shown only for V-bits and engravers, the
  tool types whose shape it sets in Preview and the material simulation.

## 0.2.102 (2026-11-29)

- **Units in every number box.** Number boxes take a unit (`unit=`), shown
  after the number. The operation pane shows mm on Start Z and End Z, rpm
  and mm/min on the unlocked rates (whole rpm, feeds to 0.1), mm, ° or % on
  every other number; its labels no longer carry the unit. Process and
  library settings show their unit in the box instead of `[unit]` after the
  label.
- **Labels beside, not inside:** reference geometry Center (X Y Z) and Size
  (W H, D for a circle, L and A for a line), support block fields and the
  playback Line / From / to boxes now have their name beside the box.

## 0.2.101 (2026-11-28)

- **Typing into number boxes:** clicking in, tabbing in or double-clicking
  selects the whole number, so typing replaces it (a double click used to
  select only the digits on one side of the point). Applies to every number
  box. The X / Y / Z of Position and Scale are labels beside the boxes.

## 0.2.100 (2026-11-28)

- **Support blocks stay with the model** when it is rotated or scaled
  (they were removed). Each is taken from where it was last set, so going
  back gives the same block again; after a turn that is not a right angle
  the box is larger than the volume it marked
  ([support](docs/fdm/support.md#blocks-stay-with-the-model)). A block on the
  bed now stays on the bed when the model is lifted.
- **Command line:** `--scale X110 Y90` scales by axis; one plain number
  still scales the whole model.

## 0.2.99 (2026-11-28)

- **Model scale per axis:** Scale has X, Y and Z boxes and a **Lock scale**
  checkbox, checked by default. Unchecked, each axis is scaled separately,
  along the model's own axes (before rotation). Saved with the model's
  placement; placements saved before this open locked, as they were.

## 0.2.98 (2026-11-28)

- **Pocket, wall-parallel contours, with an island:** where the contours from
  the wall meet those from the island, one ring no longer takes up to two
  stepovers (it looked as if a line had been skipped and a slot begun). The
  island's rings wait their turn, a pass is cut along the middle of the band
  between the two families, and specks of loops are left out
  ([toolpaths](docs/cam/toolpaths.md#where-the-walls-contours-meet-an-islands)).
  Open: a crescent-shaped band and channels between two islands.
- AGENTS.md: rules for adding code, with size limits that
  `tests/test_structure.py` enforces.

## 0.2.97 (2026-11-28)

The code-quality work of `docs/code-quality-assessment.md`. What a user can notice:

- **One measurement of how a move cuts** (`cut_contact.py`) for the Adaptive
  limit, the feed bands, Contour and the replay tool. Feed bands now agree
  with the Adaptive limit: on the Mini Yoda check 274 mm of feed labelled HSM
  cut wider than 0.9 mm before, 0.2 mm now; about 2,000 of 38,000 moves read
  Cut instead of HSM. The log states what the wall passes came to (they are
  measured, not yet limited).
- **Every cutter is planned at one size.** Adaptive's tuned lengths act as
  shares of the cutter. A 4 mm cutter is planned as before; others change
  (square with a boss, 8 mm, 20 %: 252 fronts and 17 lifts before, 184 and 5 now).
- **A saved setup or session that cannot be read in full says so**, and the
  stored copy is kept until something is changed. Saved CAM setups carry a
  format number. Unreadable library files are named in Messages.
- **The material at the playback position** is replayed in the window, a
  moment at a time: 3.5 MB instead of about 36 MB crosses from the compute
  process on the Mini Yoda, and the material is seen being cut up to the
  cursor after slicing.
- A descent the planner rated as touching stock is shown as a plunge, not air.
- A new operation is named after its kind (a Pocket made in code was called "Profile").
- `requirements.txt` is gone; dependencies are in `pyproject.toml`.

Inside: `MainWindow` is nine classes; `clear_pocket` is `PocketClearing` and
`IslandWave`; no function is over 200 lines; 52 re-export modules and the
superseded Adaptive generators are gone; imports are at module level; constants
modules hold only constants (shaders are `.glsl` files); results that cross a
boundary are dataclasses; ruff, mypy, coverage and a CI workflow are
configured; a test that opens a modal dialog fails instead of hanging.

## 0.2.96 (2026-11-28)

- Code quality assessment (docs only).
- Version, index link and corrections for the code quality assessment.

## 0.2.95 (2026-11-28)

- Documentation swept for the Pocket/Profile/Contour consolidation; surface-operations guide and pictures renamed.

## 0.2.94 (2026-11-28)

- Slot and Engrave folded into Profile (side Middle); reference Line; Snap to grid.

## 0.2.93 (2026-11-28)

- One Pocket with 'Limit by the model surface'; 3D Contour is Contour; old kinds and aliases removed.

## 0.2.92 (2026-11-28)

- Version only (Pocket vs 3D Pocket discussion).

## 0.2.91 (2026-11-28)

- Adaptive leaves wall scraps to the wall pass and drops step-in passes that take no stock.

## 0.2.90 (2026-11-28)

- Preview draws the tool and spindle chuck; material follows the playback position; Preview settings.

## 0.2.89 (2026-11-28)

- 3D Contour wall-parallel contours take the shape of the area's walls, from its centre out.

## 0.2.88 (2026-11-28)

- 3D Contour strategy Wall-parallel contours (first in the list, default for new operations).

## 0.2.87 (2026-11-28)

- Adaptive fronts ease back the stretch that is over the limit instead of cutting the whole front lighter.

## 0.2.86 (2026-11-28)

- Adaptive stepovers and spiral spacing follow the cutter and the engagement limit.

## 0.2.80 to 0.2.85 (2026-11-28)

- Registration pins for two-sided work are reference circles, centred on the stock.
- "Waterfall" removed as a name everywhere (0.2.81 to 0.2.83).
- Machine option **Z0 at the bed**; Safe Z and Clearance Z are heights above the stock top (0.2.84, 0.2.85).

## 0.2.79 (2026-11-28)

- Draw stock-centred registration pin sets for two-sided CAM.

## 0.2.78 (2026-11-28)

- CAM 3D 2Sided: one setup with Side A and Side B, stock turned over about X or Y; workflow choices FDM / CAM 3D / CAM 3D 2Sided.

## 0.2.77 (2026-11-28)

- Machine chuck diameter/stickout with per-move chuck collision check; reference drawing preview and readout.

## 0.2.76 (2026-11-27)

- Tools: flute length and stickout length; operations refused beyond either; End Z and tool stickout warnings.

## 0.2.75 (2026-11-27)

- FDM brim: true offsets of the whole first-layer outline (no crossing loops on toothed outlines); geometry.offset via GEOS.

## 0.2.74 (2026-11-26)

- Orange warnings on every value not used as entered: CAM rates/stepover, FDM speeds, material temperatures, tool rates.

## 0.2.73 (2026-11-26)

- Shared NumberBox/IntegerBox controls with limits and a warning state; every spin box uses them.

## 0.2.72 (2026-11-26)

- Depth of cut shown orange with the reason when the tool's Max depth/pass caps it.

## 0.2.71 (2026-11-26)

- Adaptive engagement is the stepover; hybrid stock sections per tile, polyline sweeps, incremental.

## 0.2.70 (2026-11-26)

- 3D Contour: Spiral from the centre strategy, walking the edge when staying down, closing edge pass.

## 0.2.69 (2026-11-26)

- 3D Contour: cutter edge (not centre) bounded by the selection; Material boundary applies.

## 0.2.68 (2026-11-26)

- Slots take the hand of the advance; surface-following paths clear the plane where they reach the pass depth; rings riding at the depth above dropped.

## 0.2.67 (2026-11-26)

- 3D Contour stay-down return option; surface-following 3D Pocket contours keep the requested hand; air moves vetted by recorded sweeps outside Adaptive.

## 0.2.66 (2026-11-26)

- 3D Contour Climb/Conventional: one line per path in order, lifting back to the next line's start.

## 0.2.65 (2026-11-25)

- 3D Waterfall shown as 3D Pocket; raster lines follow the cutting direction (Meander joins them); 3D Contour lines are one unbroken path per depth; area order hidden.

## 0.2.64 (2026-11-25)

- Adaptive: no depth cuts stock taller than its step; rapid descents and short retracts checked against recorded sweeps.

## 0.2.63 (2026-11-25)

- Adaptive: planar step-up levels on slopes when following the surface; axial-depth audit.

## 0.2.41 to 0.2.62 (2026-11-24 to 2026-11-25)

- `tools/audit_linear_air.py`: replay of a program against the blank (0.2.41 to 0.2.43).
- Moves over thin skins are no longer called air (0.2.44); lifted slope passes removed from Adaptive (0.2.45).
- Stock model of recorded cutter sweeps, used for Preview and as a second check on air moves (0.2.49 to 0.2.55).
- Experiments with a continuous 3D Adaptive, none taken into the application (0.2.46 to 0.2.62; removed in 0.2.97).

## 0.2.40 (2026-11-24)

- Adaptive: the selected area plus overcut is a wall; stock to leave kept from the part only.

## 0.2.39 (2026-11-24)

- Adaptive follows the cutting direction: climb, conventional, or Meander cutting each front from the nearer end.

## 0.2.38 (2026-11-24)

- Adaptive with Follow the surface: lift only the slope passes, not the flat area's paths.

## 0.2.37 (2026-11-23)

- Slope passes: only on the slope, one patch at a time, joined into one path per patch.

## 0.2.36 (2026-11-23)

- Adaptive: fronts roll off short of the wall instead of hooking along it; wall crescents left and reported.

## 0.2.35 (2026-11-23)

- Adaptive links: leave along the hook, arc-straight-arc turn-rounds, come in along the wall; no reversals on the test shapes.

## 0.2.34 (2026-11-23)

- Session check: --material-limit override; notes on wall hooks at the blank edge.

## 0.2.33 (2026-11-23)

- Adaptive: climb for M3 (plan the mirror image), slope band passes instead of lifting fronts, restart room fix.

## 0.2.32 (2026-11-23)

- Adaptive speed: thin the cleared outline, sweep long paths in stretches, skip cleared moves in the height model.

## 0.2.31 (2026-11-23)

- Adaptive: rest passes finish what the fronts leave (Mini Yoda 10 % complete); replay removes a hair wider; local wall/front measures.

## 0.2.30 (2026-11-23)

- CAM: lead-outs carry on forward at the cutting feed over cleared space, else retract straight out.

## 0.2.28 (2026-11-23)

- CAM: lead-out angle - exits climb along the cleared path.

## 0.2.27 (2026-11-22)

- CAM: one shared lead-in/lead-out rule for flat and surface paths; Lead-in/Lead-out modes Every entry / Layer entry / None.

## 0.2.26 (2026-11-22)

- CAM: machine plunge feed modifier; operation Lead-in/Plunge engagement feeds, calculated before the unlocked feeds.

## 0.2.25 (2026-11-22)

- CAM: feed smoothing along continuous cuts; one shared surface-following height rule for 3D Contour and Waterfall.

## 0.2.24 (2026-11-22)

- CAM: descent feeds blend by angle (level -> lead-in -> plunge); smooth surface-following heights.

## 0.2.23 (2026-11-22)

- CAM: moves down into material are plunges with their own feed, separate from lead-in.

## 0.2.22 (2026-11-22)

- 3D Waterfall: vary each depth to follow the surface up to the depth above.

## 0.2.21 (2026-11-22)

- 3D Waterfall: optional surface-following passes between depths.

## 0.2.20 (2026-11-22)

- Adaptive: width limit, go round stuck spots, restart beyond, radius-spaced spiral.

## 0.2.19 (2026-11-22)

- Cut Adaptive (wavefront) compute time: parallel depths and faster geometry.

## 0.2.18 (2026-11-22)

- Skirt / brim: Type at the top, None turns it off.

## 0.2.17 (2026-11-22)

- Run Adaptive clearing on the wavefront planner.

## 0.2.16 (2026-11-22)

- Clear wavefront pockets in levels and write XYZ programs.

## 0.2.15 (2026-11-22)

- Estimate wavefront machine time with acceleration.

## 0.2.14 (2026-11-22)

- Make wavefront links tangent curves.

## 0.2.13 (2026-11-22)

- Slice layers in worker processes; better wall order and scraps.
- Retry a refused wavefront front before the others.

## 0.2.12 (2026-11-22)

- Send several wavefront starts one way round a boss.

## 0.2.11 (2026-11-22)

- Creep the wavefront into pocket corners.

## 0.2.9 (2026-11-22)

- Speed up the wavefront tenfold and finish wall leftovers.

## 0.2.8 (2026-11-22)

- Take one wavefront all the way round a boss.

## 0.2.7 (2026-11-22)

- Print solid fill in runs, short fork branch first; relocate stragglers.

## 0.2.6 (2026-11-22)

- Shorten FDM travel, estimate time with acceleration, speed up slicing.

## 0.2.1 (2026-11-21)

- Add variable-width walls, gap fill and FDM path simplification.
