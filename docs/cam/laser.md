[Documentation](../README.md) / [CAM](README.md)

# Laser work (Laser 3D, Laser 4D)

Engraving and cutting with a beam instead of a cutter. Choose **Workflow:
Laser 3D** or **Laser 4D** in the Setup pane (since 0.3.32).

Laser work is CAM work on a laser machine: the same material (stock), the
same picking of edges, faces, material and
[reference geometry](reference-geometry.md), the same models (STL, or an
[image as a height map](../gui.md#images-as-height-maps)), and in Laser 4D
the same **Turning axis** (A about X, B about Y). What differs: the machines
offered are laser machines, the one tool is the beam, and an operation has
the laser's settings instead of a cutter's.

**Nothing here has been run on a machine.** The program is geometry and
power words worked out from the setup. What S means on your controller, how
it switches the beam (M3, M4), and where the work zero is are yours to check,
at low power, before burning anything.

## Laser machines

**Libraries → Machines → New**, workflow *Laser*, or one of the built-ins
(*Generic 400 Laser*: no Z axis; *Generic 400 Laser with Z and rotary*). Add
the built-ins to an existing library with **Add missing built-ins**.

| Group | Setting | Meaning |
|---|---|---|
| Work area | Work X, Y | The program is checked against X0 to X and Y0 to Y: a move beyond is a warning. Nothing else is checked: a beam cannot collide. |
| Work area | Work Z | Travel of the Z axis. **0 = no Z axis**: Z is never written. |
| Speeds & feeds | Rapid XY, Rapid Z, Max feed | Rapids between paths; no operation is fed faster than Max feed. |
| Rotary axis | Rotary top speed, Feed on turning moves | Laser 4D, as for [CAM 4-axis](four-axis.md#feeds-on-turning-moves). |
| Air assist | Fitted, Air on, Air off | Whether an operation can switch air on, and what is written (M8, M9). |
| Laser | Beam diameter at focus | The width of the line the beam burns where it is focused. Paths are offset by half of it. |
| Laser | Focal angle | The full angle of the beam's cone. Without a Z axis the beam is taken to be wider at the depth of each pass by 2 x depth x tan(angle / 2). |
| Laser | S at full power | The S word of 100 % (GRBL: $30). |
| Laser | Laser on, Laser off | Written before (with S0) and after each operation. M4: power follows the speed (GRBL laser mode); M3: constant power. |
| G-code | Start, End | Templates, as for other machines. |

## The setup

The setup has one tool group: **Laser beam**. Add operations to it:

- **Profile**: along the picked edges or reference shapes. *Profile side*
  Middle (the default here) burns on the line itself: an engraving, or a cut
  along a drawn line. Outside and Inside put the beam's edge on a closed
  outline, half the beam's width off it.
- **Pocket**: the picked area cleared down to the model, as a CAM Pocket
  limited by the model surface is, in **Wall-parallel contours** (rings in
  the shape of the area, at most the beam's width apart), **Raster lines
  X** or **Raster lines Y** (back and forth, then once round the area's
  edge): CAM's strategies under CAM's names (since 0.3.41), less adaptive
  clearing. Every
  move is burnt with the power the model's depth under it gives, as for a
  Contour (below): full where the model is a whole depth of cut below the
  pass, off where the pass above already reached the model (since 0.3.37;
  before, a Pocket on the material's top kept out of the whole model). It
  makes the number of passes set, leaving out a pass with nothing to burn.
  Overcut and Material boundary as for a CAM Pocket. Adaptive clearing is not
  offered.
- **Contour**: a relief or an image, the power of every move from the model
  (below).

The Operation pane shows, instead of a cutter's depths, feeds and leads:

| Setting | Meaning |
|---|---|
| Depth of cut per pass | How deep one pass burns (what the power and feed you set take off: yours to find for the material). |
| Passes | How many times the paths are burnt, each a depth of cut deeper. Contour: the most passes; 0 = as many as the model's depth needs. |
| Max power | Percent of the machine's full power. |
| Feed rate | mm/min while burning. |
| Distance between lines | Pocket and Contour: between neighbouring lines. |
| Air assist | On for this operation (when the machine has it). |

**Z and the beam's width.** With a Z axis the head goes down to where each
pass starts (the top of the material for the first, a depth of cut lower for
each one after), so the beam stays in focus and as wide as its diameter at
focus. Without a Z axis no Z word is written; the focus stays on the top of
the material, and the paths of each pass are offset by half the width the
beam has at the depth where that pass starts.

## Contour: a relief, or an image, by intensity

The selected area is crossed, as a CAM Contour's is, in **Wall-parallel
contours** (rings in the shape of the area, from its centre outwards, a line
distance apart; since 0.3.41), **Raster lines X** or **Y** (a line distance
apart, back and forth), or a **Spiral from the centre** outwards whose turns
are a line distance apart, ending with a pass round the edge of the area
(since 0.3.39). Where a turn runs out of the
area the beam is switched off and crosses to where the spiral comes back in. Each pass takes a depth of cut: from the level the pass
before left down to its own. Under each move the model says how much of
that is to go, as a cutter going down a Contour's depth bands would find:

- the model is at or below the pass's level: all of it: **full power** (the
  Max power set);
- the model is at or above the level the pass before left (the material is
  already down to the model there): nothing: **the beam is off**;
- between: the share of the depth of cut still above the model.

So with a depth of cut as deep as the model's whole relief, **one pass burns
an image** whose darkness follows the model's depth (an image loaded as a
height map with *Lighter is higher* burns its dark parts darkest). With a
smaller depth of cut the relief is burnt in as many passes as it is deep.

Where the selected area reaches beyond the model, every pass burns at full
power there: the lines cross the whole selected area, and nothing is under
the beam to stop at (since 0.3.36; before, the beam was off there). Check
**Only over the model** (Pocket and Contour) to keep the beam off where no
model is under it.
Stretches
with the beam off at the ends of a line are left out, and one longer than
2 mm inside a line is crossed as a rapid. Power is written in 255 steps.

## Laser 4D

The material turns about its middle under a beam pointing at the axis, as in
[CAM 4-axis](four-axis.md) (the same stock shapes, block or round bar, and
the same place for the work zero). One operation so far: **Contour**, which
needs no picked geometry and burns the whole model round the axis, its power
from how far the model is below the stock's surface, a depth of cut at a
time:

- **Raster around A** (B): full turns a line distance apart along the axis,
  always turning the same way.
- **Raster along X** (Y for B): back and forth along the axis, the material
  turned by a line distance (measured round the outside of the stock)
  between lines.

The feed is the beam's speed over the surface, within the rotary's top
speed; the F written for a move that turns, the machine's **Feed on turning
moves** and **Rotary top speed**, and the angle never wound back are as for
cutting: see [Feeds on turning moves](four-axis.md#feeds-on-turning-moves).
A laser machine has the same Work area, rapids, Max feed and Rotary axis
settings as a CAM machine (its own defaults). With a Z axis the head follows
the stock's surface (a block's corners pass higher than its flats) down by
the depth of each pass.

## The program

```
;GCodeProducer Laser - Generic 400 Laser
;Beam 0.2 mm at focus, focal angle 10 degrees; no Z axis: Z is never written
G21 ; millimetres
G90 ; absolute positioning
M5 ; laser off
;Operation: Pocket
M8 ;air assist on
M4 S0 ;laser on, no power
;Pass 1: 0.5 mm deep, 80 % power, F1500
G0 X5.804 Y-19 S0 F6000
G1 X-5.804 Y-19 S800 F1500
G0 X-8.396 Y-18 S0 F6000
```

Every path is reached by a rapid with S0, so the beam is off on the way on
any controller, then burnt by G1 moves that state S and F when they change.
The estimated time counts no acceleration.

## Preview

![Laser 3D Preview: an image's relief burnt by depth, coloured by laser power](../pictures/ui-laser-preview.jpg)

**Color by: Laser power** (chosen when laser work starts; since 0.3.33)
colours every burning move by its share of the operation's Max power, blue
for off to red for all of it. Tool engagement, a cutter's, is not offered.

Every burning move is drawn **at the bottom of what it burns**, also on a
machine without a Z axis, whose program has no Z word at all:

- a Profile or Pocket pass at the depth it ends at (two passes of 1 mm: at
  Z-1 and Z-2);
- a Contour move at full power at its pass's depth, a weaker one on the
  model's surface where that is above the pass's depth. A move over a place
  where the model is 0.5 mm below the level a 1 mm pass starts from is drawn
  there, at 50 %.

Rapids are drawn where the program puts them (at the top without a Z axis).
Use the layer slider to look at one pass at a time.

**The material is shown burnt away** (Show: Material; since 0.3.34), so the
paths lie in what they have burnt, not under an uncut block. Every burning
move takes the material down to the height it is drawn at, as wide as the
beam. **Calculated operation output** offers the material at the playback
position (it follows the cursor: pass by pass, move by move), the material
before any pass, and after each operation.

- It is a picture of what the program asks for, taking each pass to remove
  its depth of cut. What a given power and feed really remove is not known
  to the program.
- The material is a grid of flat columns (Settings: material grid
  resolution). A beam is narrower than a cell, so a move is drawn at least
  three quarters of a cell wide: lines further apart than the cells show as
  grooves, closer ones as a floor.
- Above 600,000 burning moves the material after each operation is not
  worked out (it would take too long); the material at the playback position
  still is.
- **Laser 4D** shows the turning material as CAM 4D does
  ([the turning stock](four-axis.md#the-turning-stock-checks-and-the-material-shown)):
  the material as placed and after each operation, drawn round the axis,
  each burning move taking it down to the bottom of what it burns. It is
  drawn from at most 250,000 points, each the furthest the material reaches
  over the cells it stands for, so lines further apart than those cells
  (a line distance of 1 mm on a 40 mm bar, say) do not show; a floor of
  lines closer than that does. As for CAM 4D, the material at the playback
  position is not shown.

**A Contour that shows one solid colour** is at full power everywhere: the
model is at least a depth of cut below every pass. That is so when the
model's top is below the top of the material (a model placed with its top at
Z-5 in material whose top is Z0 is 5 mm down everywhere: every pass of 1 mm
burns all of it). Put the model's top at the top of the material (Top to Z0,
and Auto material or its top at Z0), or give it more passes.

## What is not done

- The material shown is not checked against anything: nothing warns of
  burning the same place twice, or through the material.
- Laser 4D has Contour only; Profile and Pocket on turning material are
  refused.
- A Pocket's wall-parallel contours cannot be further apart than the beam's
  width.
- The command line has no laser options; a saved work session carries the
  setup.
- Kerf is taken as the beam's width; what a given power and feed really
  remove is not known to the program.
