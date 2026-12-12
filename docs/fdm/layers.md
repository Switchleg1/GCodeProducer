[Documentation](../README.md) / [FDM](README.md)

# Layers

**Where:** Process → Layers. **Stage:** `fdm_slice` (core).
**Input:** placed STL mesh. **Output:** ordered layers, original outline loops
and working contours for later stages.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| Layer height | 0.2 mm | Height of every layer after the first |
| First layer height | `auto` | Explicit first height, or the normal height when auto |
| Print order | Print by layer | Under **Models**: print the plate layer by layer or finish one model at a time |
| Merge overlapping shells | Off | Under **Mesh repair**: combine overlapping closed solid shells during slicing |

Both explicit heights accept 0.01–2.0 mm in the stage schema. That range is a
software input range, not a nozzle recommendation. Nozzle min/max layer
heights are not automatically enforced here. Start with values suitable for
your nozzle, material, printer and desired resolution.

CLI `--layer-height` is a per-job override and wins over the process's normal
height. The first-layer setting still resolves separately: `auto` follows the
resolved normal height; an explicit first height stays explicit.

## Print order

Choose **Process → Layers → Models → Print order**. **Print by layer** is the
usual shared stack: all models at one height before the nozzle moves up.
**Print by model** finishes each instance, including copies, before starting
the next. Both produce one file. With a single model the output is the same.

### Measure the printer first

In **Libraries → Machines**, select the FDM printer and open **Carriage**.
Measure the complete moving head, including the fan, shroud and probe. Allow
extra room for measurement error and anything that moves or flexes.

| Field | What to enter in mm |
|---|---|
| Rectangle | Four distances from the nozzle to the left (−X), right (+X), front (−Y) and back (+Y) edges. These need not be equal. |
| Round | Radius from the nozzle to the furthest point, not the diameter. |
| Gantry clearance (Z) | Vertical distance from the nozzle tip to the lowest part of the gantry. This is **not** the printer's maximum build height. |

Zero means **not measured**. To print several models sequentially, enter
positive measurements for the selected shape and Z. The printer stores the
measurements; the process stores the choice of print order.

### What happens when you slice

The slicer checks the placed bounds, then checks again with each model's own
support, skirt and brim included. It uses an XY bounding rectangle for each
object, not an exact outline. The carriage moving over a later object must
clear all finished objects. A model reaching the gantry clearance must print
last. Two such models cannot share a sequential print.

The slicer keeps **model list order** if possible. For example, if only the
first of three models is too tall to clear the gantry, it prints **2 → 3 → 1**.
The list, placements and support settings don't change. **Messages** and the
**Log** show the order by list number. If no order clears, the warning names
the conflict and no new program is generated. Move the objects farther apart,
check the measurements, or switch to **Print by layer**. Disabling the pop-up
in Settings → Messages does not disable the check.

Between objects the nozzle rises to 1 mm above the tallest finished model,
travels to the next start point and only then returns to first-layer Z.
Preview numbers layers continuously in print order, so Z drops when a new
object starts. Check the transitions, bed fit and your printer's start/end
code in Preview. These conservative checks can reject layouts that would fit;
they do not model fixtures, cables, firmware macros or custom park moves.

## Geometry and placement

The model is placed before slicing. FDM places its bottom at the Z field,
normally zero. Z > 0 retains **empty layers under the model** rather than
shifting the first model contour back to the plate. This lets support begin at
the bed and grow up to a lifted part.

For example, a model lifted 3 mm with 0.2 mm layers has many layers without
part outlines before the part begins. Support or skirt may still occupy those
layers. Turning support off will not lower the part or remove the need to
support it physically.

The process never controls centring, rotation or scale. Older references to a
Layers “centre on bed” option are obsolete; use Model → Center on bed.

## Overlapping shells

Two closed solids in an STL can overlap even when there are no open edges.
The normal even–odd slice rule can read the overlap as a hole. If slicing
finds overlapping closed solids, it reports the affected layer count and Z
range in **Messages**. The pop-up can be managed under **Settings → Messages**.

To repair the slice, turn on **Layers → Mesh repair → Merge overlapping shells**
and slice again. The slicer combines the solids on affected layers instead
of cancelling their overlap; inward-wound cavities still subtract material.
Review the affected layers in Preview and regenerate any automatic support
blocks you created before enabling the option.

![Repaired pen holder sliced to about two-thirds height](../pictures/ui-fdm-pen-holder-cutaway.png)

This changes the toolpath, not the STL or the Prepare model. Leave the option
off if the resulting shape is not what you want. This is not a general mesh
repair: it does not close open edges or repair self-intersections within a
single shell. For those cases, edit a copy in a mesh editor, repair the mesh
there and import the corrected STL.

## Effects and inspection

Slice contours are simplified right after slicing with the global **FDM
paths** settings (minimum line segment length, maximum path deviation; see
[Settings](../settings.md)). A finely tessellated STL otherwise yields
thousands of 0.01–0.05 mm segments per layer, which slow every later stage and
bloat the G-code. The log reports the point count before and after.

Smaller layers generally create more contours, more G-code and longer
computation. They also change shell thickness in millimetres and the physical
size of support gaps defined in layer counts. Check:

- the first material-bearing layer and its height;
- empty layers below lifted models;
- features near the STL's top and thin horizontal surfaces;
- requested support gap distances after changing layer height;
- actual extruded line widths and flow caps in output.

A four-layer top shell at 0.2 mm is nominally 0.8 mm; changing to 0.1 mm halves
that thickness unless you increase the count. A one-layer support gap changes
similarly. Unequal first-layer height means the first physical interval may
not match a simple count × normal-height calculation.

## Computation time

The slicer filters triangles by their Z range in batches of planes before
computing intersections. Solid-fill clipping batches raster lookups without
changing sample spacing. Travel routing remembers waypoint visibility within
a layer to avoid repeating polygon tests. These are computation changes,
not print-speed settings.

With open-space avoidance enabled, routing can still dominate slicing time
on detailed outlines. Check the **Speed & travel** stage time in the log;
setting the detour budget to zero is a useful comparison, but changes the
paths. Slicing, walls, top/bottom shells, infill and gap fill, and the
output stage's per-layer planning (print order, simplification, seams and the
travel routes inside a layer) run on all layers at once in worker processes;
only writing the lines is sequential. The plan of a layer starts from an
estimate of where the previous layer ends and is re-planned once from the
previous plan's end when that estimate was off, so only a layer's first
travel can differ from a fully sequential plan.

## Troubleshooting

“No mesh loaded” means import failed or a job was built without geometry.
Unexpected empty lower layers usually mean the model is lifted. Missing
contours may indicate an open/degenerate mesh or features smaller than the
geometry kernel can preserve. Do not compensate for missing geometry solely
by reducing height; verify the STL and inspect [walls](walls.md) too.

[Exact parameter reference](../reference/stage-settings.md#fdm_slice)
