[Documentation](../README.md) / [CAM](README.md)

# 4-axis machining (CAM 4D)

The stock is held in a rotary axis and turned under the cutter. Choose
**Workflow: CAM 4D** in the Setup pane. This is the first step of 4-axis
work: **Contour**, which follows the model's surface while the stock turns,
and **Pocket**, which turns the stock to one angle and holds it there while
X, Y and Z cut (3+1).

**Nothing here has been run on a machine.** The program is geometry worked out
and checked against the model; which way your rotary turns for a positive
angle, how your controller reads a feed on a turning move, and where the axis
is on your table are yours to check, in air, before cutting.

## The turning axis

**Turning axis** (Setup pane, shown for CAM 4D) says which axis the stock
turns about and what the program calls it:

| Choice | The stock lies along | Word in the program |
|---|---|---|
| A: the stock turns about X | X | `A` |
| B: the stock turns about Y | Y | `B` |

The axis runs **through the middle of the stock**, wherever the stock is put:
half-way across it and half-way up it. In both views it is drawn in light
blue: a circle with a cross on each end of the stock, and the line between
them. Move or resize the stock and the axis moves with it.

**Positive angles** are a right-handed turn of the cutter about the positive
axis, as seen from the part (the usual convention): turned to +90, the cutter
is over what faced -Y (for A) or +X (for B) when the stock was put in. If
your rotary turns the other way, reverse its direction in the controller.
`A0` is the stock as it is shown in Prepare.

## Stock

**Material / stock → Shape** (shown for CAM 4D):

- **Block**: the rectangular stock, turning about the middle of its
  cross-section. Its corners swing furthest: Safe Z is measured from them.
- **Round bar**: a cylinder along the turning axis. It has one **Diameter**
  (in place of its two thicknesses); changing it keeps the axis where it is.

**Auto** centres the stock on the model's box and adds the margin all round;
a round bar is made thick enough for the model's furthest point from the
axis. The stock need not be centred on the model: the axis is the middle of
the *stock*, and the model is cut wherever it lies in it. Three-axis work
reads a round bar as its box.

**Safe Z** is the machine's Safe Z above the highest the turning stock
reaches (the axis plus the swing radius), not above the stock's top as it
lies.

## Contour

Add a tool change and a **Contour**. It needs **no picked geometry**: it works
the whole model along the axis, from one end of the model to the other (the
ends of the model, not of the stock, so stock left beyond the model for
holding is not cut).

**Cutting strategy** (in 4-axis work the list has two entries, named after
the turning axis):

- **Raster around A** (or B): a spiral round the axis, described next.
- **Raster along X** (or Y): lines along the axis, further down.

Each kind of work has its own strategies, in one table
(`STRATEGIES_OF`, since 0.3.41): these two are refused in three-axis work,
and a three-axis strategy is refused here. An operation made in one kind of
work and shown in another takes that work's first strategy when it is
selected in the Operation pane.

A spiral pass is a single unbroken line:

1. a full turn at one end of the model,
2. a spiral: the stock turns while the cutter advances along the axis by the
   **Stepover** (% of the cutter's diameter) every turn, its tip following
   the model in Z,
3. a full turn at the other end.

The cutter stays over the turning axis, pointing at it. It comes down rapidly
to clear of whatever earlier passes may have left near the start (their tips
there, plus a ball's radius; the stock where none has been), then leads in,
and at the end leads out and lifts to Safe Z.

**Leads** (since 0.3.27; the operation's Lead-in and Lead-out choices: every
pass, the first and last of each depth, or none, which comes straight down
at the plunge feed and goes straight up):

- **In:** along the path the pass is about to cut, by a straight ramp at the
  **Lead-in angle** (since 0.3.30, as in three-axis work; 0.3.27 to 0.3.29
  used an arc where the drop was small). A spiral leads in on round the full turn it starts with (the same
  place on the part, which that turn then cuts at depth). A line along the
  axis (Raster along, Machine edges first) has nothing of its pass before it:
  it leads in along its own start from the other direction, then cuts forward
  from its start.
- **Out:** along what it has just cut, rising by an arc off it whose radius
  is the lead length (the cutter's diameter unless one is entered), then
  straight up: on round the closing turn of a spiral, back along a line.
  Where there is no room for the arc, by a ramp at the **Lead-out angle**.
  Three-axis lead-outs have the same shape.

The **Arc** boxes beside Lead-in and Lead-out choose an arc or a ramp for
each, as in three-axis work (lead-in: a ramp unless checked; lead-out: an arc
unless unchecked).

Leads never go lower than the model allows, and are fed at the lead-in feed
(in) and the cutting feed (out). Shown as Lead-in and Lead-out in Preview.

**Over an edge.** Where the cutter falls off an edge between two points of
the spiral (or comes up onto one), by more than a tenth of its radius, it
goes across and then down (up and then across), not straight from one to
the other: a straight move cuts the corner off the edge, by up to the drop
(since 0.3.24).

Every pass follows **the same spiral**: at a given place along the axis the
stock is always at the same angle, so the heights of the model and of the
stock are worked out once, at the points the cutter goes through, and read by
every pass. A pass goes one turn further at each end than where it last finds
material along the spiral, since there may be some at other angles there.

**Air.** Where a pass goes through a point without coming lower than what the
cutter would rest on there (the stock, or what the passes before it left),
by more than the ridge a ball leaves between turns and the tolerance, the
move is in air: shown as **Air** in Preview and fed as fast as the machine's
rapid feed, within the rotary top speed and the Max feed. The pass is not
shortened or reordered: it still turns the stock round. On a square block this
is most of the outer turns.

**Machine edges first** (a checkbox, on unless unchecked: the outer passes
in lines). On a block the first passes find material
only at its corners, and the spiral would turn the stock round at the
rotary's top speed through air for every stepover along the axis. Where it
is estimated to be clearly quicker (under 70 % of the spiral's time: lifting
between lines and coming down at the plunge feed counted), such a pass is cut
in lines along the axis at only the angles where it finds material (and a
line either side), one way as the cutting direction asks, lifting above all
of the pass's material between them, in the order the stock turns (since
0.3.25). From the first pass the spiral does quicker, every pass is the
spiral. On the Zombie Hunter head's 90 x 68 mm block the first two passes
are lines (3.0 and 4.6 min instead of 7.8 and 7.4): the roughing goes from
1 h 56 min to 1 h 48 min. The passes after them still turn partly through
air: there the turn at the rotary's top speed is quicker than lines.

**Depth of cut.** Where there is more material over the model than one depth
of cut, the pass is repeated from the outside in: each a depth of cut nearer
the axis, never lower than the model, and only over the stretch of the axis
where it still finds material. The last passes therefore work only the
deepest parts of the model. Start Z and End Z are not used: the work goes
from the outside of the stock down to the model. **Stock to leave** is left
on the model all over.

**After another Contour** (finishing with a smaller cutter after roughing
with Stock to leave, say) the passes start from what the operations before
it left, not from the stock again (since 0.3.23). Each pass takes a depth of
cut off what is left wherever it is, never lower than the model, so where
1 mm was left a finishing cutter with a 0.3 mm depth of cut makes four
passes over the whole part, and the last is on the model. Where the larger
cutter could not get in (a crevice it was held out of), more is left and
more passes follow, over those places only: a pass lifts over stretches of
the spiral with nothing to cut longer than 3 turns and comes down again
further along, in the spiral's order. What is left is read from the
turning stock (below) with the cutter 1.5 cells narrower, so a wall beside
the cutter does not count as material under it.

**Cutting direction** decides which way the stock turns: advancing along the
axis with the uncut material ahead, **Climb** turns the angle negative,
**Conventional** positive (M3 spindle). Meander is refused for the spiral: it
turns one way.

### Raster along the axis

The stock is turned to an angle and held while the cutter runs along the axis
from one end of the pass to the other, following the model in Z; then the
stock is turned on by the **Stepover**, measured round the outside of the
stock (nearer the axis the lines are closer), for the next line. Every depth
pass cuts every line, over the stretch of the axis where it still finds
material, and the same lines at every depth.

- **Meander**: the lines are cut both ways, joined at their ends by turning
  the stock while the cutter follows the model there. One unbroken pass.
- **Climb / Conventional**: every line is cut the same way. At its end the
  cutter lifts to clear of all the material of the pass (and a cutter's reach
  beyond it), goes back at that height while the stock turns to the next
  line, and comes down to clear of what is near the start, then at the plunge
  feed. Far slower than Meander: on the head below, 8 h 24 min against 3 h
  50 min (the spiral: 2 h 05 min).

Lines along the axis suit long features that run along it (a nose, a
ridge); the spiral suits features that run round it. The turn beside a flat
end face (below) is made by the spiral only.

**What it uses and does not use**

| Used | Not used in 4-axis work |
|---|---|
| Stepover, Stock to leave, depth of cut, Cutting strategy (its two 4-axis entries), Cutting direction, spindle speed and feeds, holding tabs (as rods on the axis) | picked geometry, Start Z / End Z, lead-in / lead-out, Stay down |

**Cutters.** A ball-nose cutter is planned as a ball. Every other cutter is
planned as a flat cutter of its diameter, which is never lower than any
cutter of that diameter, so it does not cut into the model (a V-bit leaves
material a flat cutter would).

**What the cutter can reach.** The cutter's height is worked out from the
model's triangles themselves (since 0.3.22): the classic drop-cutter test
against each corner, edge and face under it, flat end or ball. It goes down
into a groove between two fins, or under an ear's rim as far as it can come
from above: what lies under an overhang, seen from the cutter, is left, as on
three axes. A flat cutter bridges hollows narrower than itself and rounds
nothing: on a round part it touches along its own centre line.

(Before 0.3.22 the model was held as how far it reaches from the axis in
each direction, which counted everything inside the furthest point as solid:
a direction passing over a groove and meeting a fin beyond held the cutter
up over the groove. Planning now takes about twice as long.)

### Reach into crevices with Y

Check **Reach into crevices with Y** (X for a B axis), and give how far to the
side it may go. Raster around only.

The cutter stays on its normal path, over the axis. Where there it stays
more than a little (0.1 mm, or the ridges and tolerance of the pass) off the
model straight under it, beside a steep face or in a crevice, the cutter
slides in from beside: the stock turned as at the nearby place where the
cutter gets lowest (where it fits), the cutter moved to the side in Y,
upright, so that the place to reach comes under it. Where that leaves
noticeably less on the part it goes there, and back: the side is held for at
least 2 % of a turn (shorter ones are dropped, short gaps bridged) and eased
in and out, and every point's height is worked out for where the cutter then
is, so it never comes lower than the model allows. It never goes further to
the side than the limit, nor than the stock reaches sideways.

Going to the side turns the stock back a little to suit, so the rotary may
reverse briefly. The turning-stock check (below) follows the cutter to the
side.

**The model's ends and the axis.** Where the model comes down to the axis (a
point at its end, or a gap between two bodies), following it cuts the stock
through, or nearly: a warning says so. Place a **holding tab** there (below).

## Pocket: the stock held at one angle

A **Pocket** in a 4-axis setup turns the stock to one angle and holds it
there for the whole operation, while X, Y and Z move as in three-axis work
(since 0.3.28). Pick the area as for a three-axis Pocket (a floor face, and
whatever else a Pocket takes: Selected area and Overcut, Limit by model).

**The angle** (Operation pane):

- **Turn to the picked face** (checked by default): the stock turns so that
  the picked face faces straight up (several faces: their area-weighted
  direction). A face along the axis can be turned to face up exactly; one
  that looks partly along the axis is turned as near up as it can be, and one
  that looks straight along it is refused.
- Unchecked: **Hold A at** (B for a B axis) the angle entered, in degrees.

The Pocket is then planned exactly as a three-axis Pocket on the part as it
lies at that angle, on a block reaching as far as the stock swings, its top
the highest material left there. Its height field (what decides air, links
and entries) is the turning stock as the operations before it left it, seen
from above, so it starts where the material is, not at the top of the stock
as placed. Its passes are cut into the turning stock for the operations after
it (a Contour after it takes a depth of cut off what is left). Before it the
cutter goes to Safe Z and the stock turns the nearest way round to the angle;
the program writes the angle once.

**Holding tabs** (the rods on the axis) are kept as a three-axis Pocket keeps
a tab (since 0.3.46): the cutter does not come into the box round a rod below
the rod's top, and links go over it. The box is square round the round rod,
so a Pocket next to a rod leaves a little more than the rod there.

Not yet: reference geometry is not used, and A does not move during a Pocket.

## Holding tabs: rods on the axis

In 4-axis work a holding tab keeps the part joined to the stock as a **rod on
the turning axis**, instead of a rail down to the stock's bottom. In
**Holding tabs** (with the stock), click **Place tabs**, then click the part
where it should stay joined (usually each end of it). The rod:

- is round and centred on the turning axis, **Diameter** across (the tab's
  width; its height is not used);
- runs from half its diameter inside the part at the clicked point to the
  **end of the stock**: the nearer end, or the one chosen in **Run to**
  (+X / −X end for A, +Y / −Y for B);
- is kept as if it were part of the model: no pass comes closer to the axis
  than its radius along it.

**Beyond the model.** At an end where a rod runs to the end of the stock, the
passes go on past the model to the stock's end (the cutter's edge to the end,
plus the operation's **Material boundary**), cutting the stock there down to
the rod. At an end without a rod the stock beyond the model is left whole: it
is what holds the part. Where the passes go on past a flat end of the model
(the bottom of a bust's neck), every pass also turns once round as close to
that face as the cutter gets without riding up onto it (its edge a cell and
a half of the surface grid away): stepping a stepover a turn, the spiral
would otherwise leave up to a stepover of stock standing against the face.
A fin that thin is left against the face.

The purple box in the views is the box round the rod. The replayed stock
keeps the rod, so Preview's operation output shows the part on its rods. Cut
them through after machining. A rod clicked in the middle of a part runs
through the part to the end, keeping everything along it at least its
diameter thick.

Without stock beyond the model at an end (Auto adds the margin; make it
longer by hand for room to hold the stock), a rod has nothing to join to
there. Keep the part of the stock the rotary's chuck holds out of the stock's
length: the stock is all cut down to the rods.

## Feeds on turning moves

The feed asked for (the tool's, with the engagement percentages: the first
turn of each pass is a full-width cut, the rest takes a stepover a turn) is
the speed of the cutter **over the surface of the part**. The F written is
worked out from it, per move, for how your controller reads F on a move that
turns. Set this on the **machine → Rotary axis**:

| Feed on turning moves | The controller times a move over | Controllers |
|---|---|---|
| All axes together (default) | the distance of all its axes together, a degree counting as a millimetre | GRBL, grblHAL, FluidNC |
| XYZ only | its XYZ distance, the turn keeping pace; a move that only turns is in degrees a minute | LinuxCNC, Mach |

**The wrong choice turns the stock much too fast or too slowly.** Check it on
a move you can time: one full turn at radius *r* at feed *f* takes
2π*r* / *f* minutes.

**Rotary top speed** (degrees a minute; 7200 is 20 turns a minute) limits how
fast the axis is asked to turn while cutting. Near the axis the stock must
turn fast to keep the surface feed (at 6 mm radius, 600 mm/min is 5,730
degrees a minute); moves that would turn faster are slowed, and the log says
how many. The machine's Max feed limits the movement along XYZ as before.

Rapid moves to the start of a pass turn the stock at the controller's own
rapid rate.

The angle is not wound back: after 50 turns the program is at `A18000` (or
`A-18000`), and the next pass starts at the same place on the part nearest to
where the stock is. A controller with limits on its rotary axis needs them
off.

## The program and where the axis is

The header says where the axis is in the program's coordinates:

```
;4-axis: A axis along X at Y0.000 Z-16.000, stock from X-2.000 to X62.000, swing radius 16.000
;Set the work zero so that the A axis is there. A0 is the stock as placed.
```

Every rapid move states all the axes (X, Y, Z and the turning axis), as a
three-axis rapid states X and Y: after a tool change, or at the start of the
file for the next tool, the machine may not be where the last move left it.
(Before 0.3.23 a 4-axis program wrote only the axes that moved, so after a
tool change the cutter went on at whatever Y the machine was at.)

Set your work offsets so that the rotary's centre line is at that Y (or X)
and Z. With the model placed so the axis is at Y0 Z0 in Prepare, that is
simply zero on the centre line.

## Preview

![CAM 4D Preview: a baluster turned about A, the stock after the Contour](../pictures/cam4-turned-material.jpg)

The turned stock after a 4-axis Contour (*Calculated operation output*: the
operation), with the turning axis marked on the stock's ends. The whole
window, with the last passes of the spiral shown:
[CAM 4D Preview](../pictures/ui-cam4-preview.jpg).

The toolpath is drawn **on the part**: each move where the cutter is on the
turned stock, so a pass is seen as the spiral it cuts, and the tool is drawn
leaning by the angle the stock is turned to. Speeds (colour by feed, the time
estimate) are the speed over the part's surface, whichever way F is written.

A program opened from a file is drawn as written (X, Y, Z only): the turning
axis is known only for a program just generated.

## The turning stock: checks and the material shown

After the program is written it is replayed against a model of the turning
stock (Settings → Material grid resolution, at most 3 million cells: the log
gives the cell size). Every move is checked against the stock as it stands
just before it:

- a **rapid move** that would go into the stock is reported with its line;
- on a feed move, the **shank** above the flutes, the **chuck** (from the
  tool's stickout up) and the **spindle body** are checked as the cutter is,
  pointing at the axis ([tool reach](material-state-and-leads.md)); moves
  where one meets the stock are reported once per part and shown as
  **Collision**.

The model of the turning stock holds, like the old model, how far the stock
reaches from the axis in each direction. Where a pass has cleared a groove
with material standing beyond it (a fin), it still counts the groove as full:
in grooves the checks may report the tool meeting stock that is not there,
and the picture shows the groove filled.

**Not less stock than there is, to half a cell.** The model of the stock is
lowered only where the cutter takes a spoke of it from some height outwards,
measured at the middle of each cell: where it takes only a middle piece of a
spoke (beside its edge) the spoke is kept whole. Checks therefore err towards
finding stock; to keep a cutter that only touches a wall it has cut from
reading as in it, the checks take every cutter and part a cell and a half
narrower. A contact of less than that beside a
part, or on a steep face up to that times its steepness, can go unreported: Preview
and a simulator of your own are the check for those.

**Calculated operation output** in Preview shows the stock as placed and
after each operation, drawn round the axis from at most 250,000 points (each
the furthest the stock reaches over the cells it stands for).

## How long it takes

On a 90,000-triangle head (76 × 68 × 50 mm block, a 1/8 in ball, 22 passes,
125,000 moves): about 25 s to plan and 22 s to replay and check, where 0.3.14
took over ten minutes to plan. The model's heights are found only at the
points the spiral goes through, the spokes of the model taken in blocks that
are passed over when they cannot lift the cutter.

## What is not done yet

- **The stock at the playback position** is not shown for 4-axis work, only
  the stock as placed and after each operation.
- The check takes no account of the rotary chuck or tailstock, nor of the
  stock beyond them.
- **Grooves under material** (stored for later): the model of the turning
  stock holds one reach from the axis per direction, so a groove with
  material beyond it on the same line out from the axis (between fins, under
  an ear's rim) counts as full. The checks may report stock there that is not
  there, Preview shows the groove filled, and an operation after it may cut
  it again in air; it never misses material. A model holding several layers
  of material per direction would fix it.
- Profile and Drill are refused in a 4-axis setup. Reference geometry is
  ignored. A Pocket holds one angle all through.
- Two-sided work and 4-axis work exclude each other.
- The command line has no 4-axis options; a saved work session carries the
  setup.
