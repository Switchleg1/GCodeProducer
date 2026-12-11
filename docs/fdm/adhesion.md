[Documentation](../README.md) / [FDM](README.md)

# Skirt and brim

**Where:** Process → Skirt / brim. **Stage:** `fdm_skirt_brim` (always runs).
**Type**, at the top of the section, chooses the mode; **None** turns adhesion
off, so the section has no separate Enabled switch. A process saved with the
stage disabled loads with Type = None.
Adhesion paths are inserted before other paths on their layer and tagged
`skirt` in Preview and output, including brim paths.

## Modes

- **None:** no adhesion paths.
- **Skirt:** detached loops around the convex hull of the outer contours. This
  primes extrusion and helps inspect first-layer behaviour; it does not trace
  every concavity or attach the model to the bed.
- **Brim:** loops adjacent to first-layer outer contours. Intended to increase
  bed attachment; hole interiors are not brimmed. Each loop is the true offset
  of the whole first-layer outline, one line width further out than the last,
  the innermost touching the outer wall (after Brim gap). Where parts, or the
  teeth of a gear, are closer together than the brim is wide, the loops merge
  across the gap instead of crossing each other (before 0.2.75 each corner was
  moved along its bisector, which tangled the loops round gears and other
  finely toothed outlines). Gaps enclosed between separate parts are brimmed
  too.
- **Skirt + brim:** both; skirt distance is measured beyond the brim's extent.

## Support

Skirt and brim go round **what is printed on the bed, support included**
(since 0.3.54; before, both were laid round the model alone, through any
support standing beyond it, which was then printed on top of them).

- The **skirt** goes round the convex hull of the model's first layer *and*
  the support of every layer the skirt is printed on.
- The **brim** goes round the part and the first layer's support as one
  shape: its innermost loop touches the part where the part is free and the
  support where support stands beside it, and no loop is laid where support
  is printed. Holes in the support are not brimmed, as a model's are not.
- A gap between the part and its support too narrow for a brim line from
  each side (twice a line width and the brim gap; the support's XY distance
  is usually less) gets no brim line: two would overlap there.

The stage is listed before Support in a process and still runs after it: the
log shows the order the stages ran in.

## Settings and defaults

| Setting | Default | Effect |
|---|---|---|
| Type | Skirt | Which mode generates paths |
| Skirt loops | 1 | Concentric priming loops |
| Skirt distance | 3 mm | Gap from part, or from brim when both are active |
| Skirt layers | 1 | Repeat skirt on this many layer indices; tall skirts can act as a draft shield |
| Brim width | 5 mm | Desired radial attachment width; rounded up to a whole number of lines |
| Brim gap | 0 mm | Separation between brim and part; larger gaps may ease removal but reduce attachment |
| Line width | `auto` | Nozzle/job line width unless explicitly overridden |

The generator uses `ceil(brim_width / line_width)` loops. For 5 mm width and
0.45 mm lines, 12 lines give a nominal 5.4 mm extent before any brim gap.
Outermost loops are ordered first, ending near the model. Rounded widths and
a detached skirt can extend well beyond the model's bounding box.

## Lifted models

A model lifted off the bed on support has its support on the first layer:
the brim goes round the support and holds that down, and the skirt goes
round it. With nothing at all on the first layer (lifted, no support) a brim
is skipped and logged, and a skirt is placed round the model's lowest
outline.

A skirt of several layers is laid round the *first* layer's outline (and the
support of each of its layers): a model that widens within the skirt's
height can still reach it.

## Workflow and checks

1. Place the model and choose normal/first-layer heights.
2. Select mode, gaps and width; re-slice after each change.
3. Inspect both the complete first layer and isolated feature `skirt`.
4. Check extra paths against the machine plate; model fit alone does not prove
   a wide brim or skirt fits.
5. Review first-layer temperatures, first-layer speed and bed preparation.

A brim cannot fix an unlevel bed, contaminated surface, wrong Z offset, poor
first-layer extrusion or a material/profile mismatch. Large gaps can make it
look like a second skirt. Missing brim in holes is intentional.

[Exact parameter reference](../reference/stage-settings.md#fdm_skirt_brim)
