[Documentation index](../README.md)

# CAM workflow

CAM is organized by **ordered tool changes**, not by one global FDM-style
process preset. A setup belongs to a model and contains tool groups, operations,
geometry/depth references, drawn reference outlines and allocated stock.

```text
T1 — large endmill
  Pocket: rough recess
  Profile: outside boundary
T2 — small endmill
  Profile: finish boundary
  Profile (Middle): marking
T3 — drill
  Drill: selected hole rims
```

Pocket default to **wall-parallel contours**. They also offer
X/Y raster and
[Adaptive clearing](toolpaths.md#adaptive-clearing). The CAM machine
stores a default cutting direction—**Climb**, Conventional or Meander—with
Climb as the default. Pocket/Profile operations may override it.

The tree is the execution order. A repeated tool in a later group remains a
separate tool-change group; groups are not automatically sorted by T number.

## Coordinates and stock

CAM auto-placement puts the model **top at Z0**, extending the body downward.
For a 20 mm-tall part, default model bounds in Z are -20 to 0. The Z position
field edits the top, not the bottom; **Top to Z0** restores the surface anchor.
Changing scale/rotation preserves that anchor during placement. FDM remembers
its own independent bottom-referenced placement.

X/Y position is the transformed model's bounding-box centre. Machine origin
settings affect XY positioning/work-area framing, not actual controller work
offsets. The model surface convention is not a command to set G54, G92 or a
tool-length offset. Establish those correctly on the machine yourself.

The **Material / stock** panel takes the place of FDM Support in the same
movable UI slot. Allocate a blank with Auto or enter its dimensions manually
before generation. The amber outline is the original stock in both views.
Read [stock allocation and safety](stock-and-safety.md) before relying on it.

## Creating a setup

1. Choose a CAM machine and import the part. Verify negative-Z placement,
   work area and orientation. Pick a face for orientation separately from
   selecting machining geometry.
2. Configure stock and set **safe Z strictly above** the stock surface, model
   maximum Z and every operation start Z.
3. Choose an allowed tool and **Add tool change**. A group references the tool
   library ID. Check its T number, diameter, feed, plunge feed, RPM and max DOC.
4. Select the group, choose the operation kind (Pocket, Profile, Drill or
   Contour), then **Add operation**.
5. Select machining faces/edges (part, material blank or
   [drawn reference geometry](reference-geometry.md)) and define start/end
   heights. Uncheck a row's **Use for machining** when it should supply depth
   but not cutting paths; **Remove** drops a row.
6. Set operation options. Rename operations so logs and output are identifiable.
7. Use the up/down arrows to move an operation within its group or a whole
   group in the setup. Delete removes the selected operation or entire group.
8. Generate paths and inspect every operation/depth pass. Handle all warnings
   and independently verify controller behaviour before exporting or cutting.

Operations can be disabled individually. Disabled operations generate no paths;
they do not imply previous operations have removed stock. Empty setups or
setups without enabled operations fail generation.

## Output order

`cam_profile` generates the ordered paths for a setup, and `cam_emit` emits
motion. The first entry after start-up or a tool change comes from safe Z.
Later entries stay at depth across cleared material when that is verified,
or use a short retract above the current material, then a rapid to just above
the material and a ramp limited by the operation’s lead-in angle (10° by default) (or a plunge at lead/plunge feed when
lead-in is off); see [material state and leads](material-state-and-leads.md).
Wall-parallel pockets can then follow nearby contours
using clearance-checked same-depth feed links. Blocked/disconnected links and
other path strategies retain retract/position/plunge handling. Cuts and links
use tool cutting feed adjusted by estimated engagement (including heavier
entry links), capped by a positive machine max feed. The first full-width
slot is neutral; later pass direction follows remaining material. Enabled
contour-constrained leads ramp into the path and exit through calculated
cleared material; no controller helix is implied. Contour paths are written
as XYZ feed moves; see [Operations limited by the model surface](surface-operations.md).

Between tool groups, output retracts to safe Z, stops the spindle (`M5`),
issues `T… M6`, and restarts the spindle (`M3 S…`). A real controller may need
additional tool-change macros, manual handling or offsets. The machine's
start/end templates see the first and last active tool respectively.

**Highest tool number** (same group, default 0 = no limit) is the largest T
number the changer can load. Generation warns about any tool group whose tool
number falls outside T1 to that limit. The field is hidden, and the check
skipped, when the machine has no automatic tool changer.

### Machines without an automatic tool changer

Turn off **Libraries → Machine → Tool changes → Automatic tool changer** to
split the program at every tool group. **Save G-code** then writes one file
per tool, numbered in run order, for example `part_01_T1-6mm-flat.nc` and
`part_02_T2-3mm-ball.nc`. Each file is wrapped in the machine's start and end
G-code, rendered for that file's tool and spindle speed. After the start block,
each later file returns to safe Z before moving, then starts the spindle. No
`M5`/`T… M6` is written between groups, and the shared tool-number warning is
not raised. The default CAM start template still contains `T{tool} M6`; remove
it if your controller rejects `M6`.

Planning still runs as one job: material removed by earlier files is known to
later ones (no recutting), and Preview shows the whole sequence. The files must
run in order on the same work zero. Re-touch Z (tool length) after each manual
change; the program cannot detect a different stick-out. The CLI writes the
same numbered files. Generic
startup/shutdown templates must be qualified for the machine.

Each depth pass receives preview layer metadata, with operation labels and
cut/plunge/rapid features. These layer indices describe execution order, not
necessarily monotonically decreasing Z across the entire setup: a later
operation may restart near the top.

## Persistence and invalidation

Setup state is automatically saved per model path in Qt settings. FDM process
Save/Revert/Import/Export controls are not the CAM setup storage mechanism.
Reopening the same model restores its stock and tree. Tool references remain
IDs, not copied tool definitions; editing a tool library changes the tool
values used on subsequent generation.

Changing the source mesh fingerprint resets the saved CAM setup, including
tool groups, selections, stock, holding tabs and reference geometry, instead of applying references to unrelated
triangles. This is logged when reopening the changed source. Moving the file to another path may
start with a fresh setup. See [persistent state](../profiles-and-state.md).
Stock does not silently move or resize when the part is moved—use Auto again
if the current blank is no longer suitable.

## Scope and next topics

Implemented machining is 2.5D from STL-derived topology, plus 3-axis
machining limited by the model surface (Pocket with *Limit by the model
surface* checked, and Contour):

- [Pocket limited by the model surface and depth-limited Contour](surface-operations.md)

- [Geometry selection and linked depths](selection-and-depths.md)
- [Draw circles, rectangles and lines as reference geometry](reference-geometry.md)
- [Two-sided machining: Side A, turn the stock over, Side B](two-sided.md)
- [4-axis machining: the stock turns about A or B, Contour spirals round the model](four-axis.md)
- [Laser work: Laser 3D and Laser 4D, engraving and cutting with a beam](laser.md)
- [SFM, chip load, machining materials and axial defaults](cutting-data.md)
- [Current material, process outputs and lead-in/out](material-state-and-leads.md)
- [Holding tabs: click side walls to retain rails to stock XY edges](holding-tabs.md)
- [Engagement-aware direction and feed factors](engagement-and-feeds.md)
- [Clearing strategies and cutting direction](toolpaths.md)
- [Adaptive clearing restart plan](adaptive-restart-plan.md)
- [Adaptive clearing research and comparison cases](adaptive-clearing-design.md)
- [Wavefront clearing: the planner behind Adaptive clearing](wavefront-clearing.md)
- [Development notes, 0.2.0 to 0.2.96](development-notes.md): the working record behind the CAM entries of the [changelog](../../CHANGELOG.md); old names, not a guide
- [Operation-by-operation settings and restrictions](operations.md)
- [Stock, warnings and verification checklist](stock-and-safety.md)
- [Pipeline architecture: the planner section and operation generators](architecture.md)

Model-owned rectangular holding tabs are implemented, including radius-aware
path splits and protected-tab travel checks. 3-axis work is limited to flat-cutter
full-area level roughing (Pocket limited by the model surface, including Adaptive clearing)
and depth-limited surface-following Contour passes (wall-parallel, raster or spiral): no
rest machining, ball/bull-nose compensation, scallop strategies, true 3D adaptive,
CAD/STEP topology, cutter-holder or fixture simulation is provided. Segmented contour lead ramps and progressive 2.5D
material outputs/checks are implemented, not a general solid-removal solver. Tool type labels do not implement V-carving
or ballnose surface compensation. The legacy CLI silhouette profile is a
separate, narrower workflow; see [CLI scope](../cli.md#legacy-cam-command).
