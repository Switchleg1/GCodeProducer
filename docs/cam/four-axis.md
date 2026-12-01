[Documentation](../README.md) / [CAM](README.md)

# 4-axis machining (CAM 4 Axis)

The stock is held in a rotary axis and turned under the cutter. Choose
**Workflow: CAM 4 Axis** in the Setup pane. This is the first step of 4-axis
work: one operation, **Contour**, which follows the model's surface while the
stock turns. Pocket (in rings, and moving the cutter off the axis) comes
later.

**Nothing here has been run on a machine.** The program is geometry worked out
and checked against the model; which way your rotary turns for a positive
angle, how your controller reads a feed on a turning move, and where the axis
is on your table are yours to check, in air, before cutting.

## The turning axis

**Turning axis** (Setup pane, shown for CAM 4 Axis) says which axis the stock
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

**Material / stock → Shape** (shown for CAM 4 Axis):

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

One pass is a single unbroken line:

1. a full turn at one end of the model,
2. a spiral: the stock turns while the cutter advances along the axis by the
   **Stepover** (% of the cutter's diameter) every turn, its tip following
   the model in Z,
3. a full turn at the other end.

The cutter stays over the turning axis, pointing at it. It comes down to the
start clear of the material, goes onto the surface at the plunge feed, and
lifts to Safe Z at the end.

**Depth of cut.** Where there is more material over the model than one depth
of cut, the pass is repeated from the outside in: each a depth of cut nearer
the axis, never lower than the model, and only over the stretch of the axis
where it still finds material. The last passes therefore work only the
deepest parts of the model. Start Z and End Z are not used: the work goes
from the outside of the stock down to the model. **Stock to leave** is left
on the model all over.

**Cutting direction** decides which way the stock turns: advancing along the
axis with the uncut material ahead, **Climb** turns the angle negative,
**Conventional** positive (M3 spindle). Meander is refused: a spiral turns
one way.

**What it uses and does not use**

| Used | Not used in 4-axis work |
|---|---|
| Stepover, Stock to leave, depth of cut, Cutting direction, spindle speed and feeds | picked geometry, Start Z / End Z, the Cutting strategy list, lead-in / lead-out, holding tabs, Stay down |

**Cutters.** A ball-nose cutter is planned as a ball. Every other cutter is
planned as a flat cutter of its diameter, which is never lower than any
cutter of that diameter, so it does not cut into the model (a V-bit leaves
material a flat cutter would).

**What the cutter can reach.** Only what is seen from outside looking at the
axis. Material behind an overhang is left, as on three axes. A flat cutter
bridges hollows narrower than itself and rounds nothing: on a round part it
touches along its own centre line.

**The model's ends and the axis.** Where the model comes down to the axis (a
point at its end, or a gap between two bodies), following it cuts the stock
through, or nearly: a warning says so. Leave a neck in the model, or stop the
model short of the stock you hold it by.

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

Set your work offsets so that the rotary's centre line is at that Y (or X)
and Z. With the model placed so the axis is at Y0 Z0 in Prepare, that is
simply zero on the centre line.

## Preview

The toolpath is drawn **on the part**: each move where the cutter is on the
turned stock, so a pass is seen as the spiral it cuts, and the tool is drawn
leaning by the angle the stock is turned to. Speeds (colour by feed, the time
estimate) are the speed over the part's surface, whichever way F is written.

A program opened from a file is drawn as written (X, Y, Z only): the turning
axis is known only for a program just generated.

## What is not done yet

- **No material model of turning stock.** The program is not checked against
  the material: no collision highlighting, no shank / chuck check, no rapid
  check, and the material is not shown in Preview. The log says so on every
  4-axis slice. Check the tool's reach (the flutes against the depth between
  the stock and the model) and the chuck against the stock yourself.
- **Air is cut at the feed.** A square block is cut round from its corners
  in: until a pass is inside the flats, most of each turn is in air.
- Pocket, Profile and Drill are refused in a 4-axis setup. Holding tabs and
  reference geometry are ignored.
- Two-sided work and 4-axis work exclude each other.
- The command line has no 4-axis options; a saved work session carries the
  setup.
