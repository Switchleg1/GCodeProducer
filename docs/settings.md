[Documentation](README.md)

# Global settings

**File → Settings… (Ctrl+,)** opens preferences that apply to every model,
machine and process. They are stored as `settings.json` next to the profile
libraries (`~/.gcodeproducer`, or `GCODEPRODUCER_LIBRARY`), not in QSettings
window state and not in a machine or process profile, because they change
generated output. The CLI reads the same file; `gcodeproducer settings`
lists the current values and `--pref KEY=VALUE` overrides one for a single run.

![Settings dialog](pictures/settings-dialog.png)

| Setting | Default | Effect |
|---|---|---|
| Minimum line segment length (FDM paths) | 0.2 mm | Slice contours and print paths drop vertices that leave segments shorter than this, as long as every removed point stays within the maximum deviation. Finely tessellated STLs otherwise produce many 0.01–0.05 mm moves, which bloat the G-code and slow slicing, travel planning and the firmware. 0 keeps every segment. |
| Maximum path deviation (FDM paths) | 0.02 mm | How far simplified contours and paths may move from the sliced model; points closer than this to a straight line are removed at any segment length (Douglas–Peucker). Real corners and features larger than this stay. 0 disables simplification. |
| Travel waypoint simplification (FDM travel) | 0.1 mm | Simplifies waypoint candidates for open-space detours. Legs are checked against the original outline; detailed waypoints are retried if needed. Set to 0 to use detailed waypoints only. |
| Remove air cutting | On | CAM operations start at the first depth that still holds material (estimated from earlier operations in the same setup), pocket contours lying entirely in removed material are dropped, and operations/passes with nothing left to cut are skipped. Contour moves that would only pass through material already removed by earlier passes or tools are left out (see [3D operations](cam/surface-operations.md)). Everything skipped is logged. |
| Short retracts within cleared material | On | Between entries, stay at the current depth when the straight move to the next cut or ramp start is clear of current material (including planar paths at the same cutting depth); otherwise retract only to *Short retract clearance* above the current material along the travel, then rapid down to the ramp start, instead of safe Z + feeding down through air. Needs allocated stock (without it, safe Z is used). Fixtures and clamps are not modelled: turn this off if anything stands above the material. |
| Short retract clearance | 1 mm | Height of short rapid travels above the highest current material under the cutter along the move. |
| Lead-in start above material | 0.5 mm | Where a lead-in ramp begins above the current local material (also the rapid-down target). A plain plunge stops its rapid at the short retract clearance and feeds from there. |
| Material grid resolution | 0.2 mm | Height-field cell size for current-material contact checks, lead entry heights and the Material display. |
| Maximum grid cells | 2,000,000 | Memory guard. If `width × depth / resolution²` exceeds it the grid is coarsened and a warning is issued. |
| 3D surface grid (CAM planner resolution) | 0 = auto | Contour model height grid. See below. |
| 3D path tolerance (CAM planner resolution) | 0.005 mm | Contour path simplification. See below. |
| Engagement sample spacing (CAM planner resolution) | 0 = auto | Length of measured XYZ sub-moves. See below. |
| Combine same-condition feed moves (CAM planner resolution) | On | Writes matching measured sub-moves as one G1. See below. |
| Feed smoothing length (CAM planner resolution) | 2 mm | Short moves take the lowest feed nearby, so feeds do not flicker. See below. |
| Colour conflicts and collisions | On | Moves flagged by the planner/stock checks are recoloured as the **Conflict** and **Collision** features in Feature colour mode. |
| Material boundary limit (Default operation settings) | 0 mm | Initial value for new operations' *Material boundary limit* (see [Pocket](cam/operations.md#overcut-into-void-material)). |
| Overcut (Default operation settings) | 0 mm | Initial overcut for new Pocket operations. Existing operations keep their saved values. |
| Area order (Default operation settings) | Each area to full depth | New operations finish each disconnected area before the next. Select *Each depth across all areas* to visit every area at each depth. Each saved operation has its own override; see [multiple areas](cam/operations.md#multiple-machining-areas). |
| Messages | all shown | Which pop-ups appear; see below. |

Changing a setting marks an existing CAM result stale; regenerate before
exporting. Changing FDM travel waypoint simplification or the FDM path
settings marks an existing FDM result stale. **Restore Defaults** resets the dialog, and OK saves it. A corrupt
or missing settings file silently falls back to defaults at start-up.
Settings forms and CLI parameters share scalar/choice conversion: for example,
saved `"false"` is false, not a truthy nonempty string. Null fields use declared
defaults; invalid preference choices recover to their defaults. See
[shared default loading](cleanup-and-ui-audit.md#material-order-and-default-loading).

### Default operation settings

![Default operation settings](pictures/settings-operation-defaults.png)

These fields seed new operations only. Saved operation values do not change
when global defaults change.

## Messages and the Messages panel

Every warning and error — pop-up or not — is recorded in the **Messages**
panel, docked at the bottom of the window a few lines tall. Hide or show it
with **View → Messages**; drag it elsewhere like any dock (the layout is
remembered). Rows are coloured by level, hover for the full text, and
**Clear** (bottom right, in the same status-bar row as status text and progress) empties it. The error/warning counts are shown in
the dock title, e.g. *Messages — 1 errors, 2 warnings*. CAM job warnings (stock, engagement, reach, tool,
lead) are listed once per generation; pipeline log lines containing
`WARNING:` are added too. The full detail remains in the **Log** dock.

Each warning/error pop-up has a **Don't show this again** checkbox. Ticking
it turns that message type off in **Settings → Messages** (saved
immediately); **Show all** or **Restore Defaults** turns them back on. A
suppressed message still appears in the Messages panel and briefly in the
status bar. Suppressing a pop-up does not bypass setup validation.

For warnings that ask whether to continue, ticking the box and choosing
**Yes** means "continue without asking"; **No** is never remembered. This
includes saving out-of-date G-code and exporting a CAM program with warnings;
these are separate settings. Saving out-of-date G-code writes the existing
program unchanged. Deleting profiles/processes and discarding unsaved changes
still ask every time. Deleting **reference geometry** is the one
deletion that can be remembered: Yes with the box ticked deletes later unused
references without asking, until *Confirm deleting reference geometry* is
switched back on here. References still in use are never deleted. The previous *Show warning dialog after
generation* setting migrates to the *CAM material / engagement warnings*
message switch.

![Messages panel](pictures/messages-panel.png)

## Air-cut removal: what it knows and does not know

The estimate subtracts the planar cutter sweeps of earlier operations at each
recorded depth. It does not know material removed by a previous program, by
hand, or by a tool change outside this setup, and it ignores rapid moves and
lead ramps. An operation lowered to a later start therefore relies on the
earlier operations actually having run. A path is dropped only when its
**entire** cutter sweep meets no remaining material; partially engaged paths
are kept and their engagement classified normally. When a dropped path broke
a stay-down chain the next path makes its own entry (short retract above the
current material, or safe Z when short retracts are off).

## CAM planner resolution

These settings trade 3D accuracy against planning time, memory and G-code size.
They apply to every CAM job and mark existing CAM output stale.

| Setting | Default | Effect |
|---|---|---|
| 3D surface grid | 0 (auto) | Cell size of the drop-cutter height grid for Contour. Auto uses the material grid resolution, no coarser than tool diameter / 40 and no finer than 0.05 mm. A coarser grid leaves more stock on slopes; it never cuts below the conservative surface. |
| 3D path tolerance | 0.005 mm | Maximum deviation when simplifying Contour paths. Larger values write fewer points; paths can deviate up to this much from the sampled surface heights, in either direction. |
| Engagement sample spacing | 0 (auto) | Length of each XYZ sub-move measured for engagement, feed and material removal. Auto is half the tool radius (at least one material grid cell). Longer spacing plans faster but averages engagement over more distance. |
| Combine same-condition feed moves | On | Consecutive measured sub-moves of one straight move are written as a single G1 when phase, feed and engagement band match; the merged line reports the peak engagement. Every sub-move is still measured and removes material. Lead-ins and plunges are never merged, so entry checks see the same spans. |
| Feed smoothing length | 2 mm | Along a continuous run of cut, link and lead moves (no rapid or retract between), every move shorter than this takes the lowest feed within half this length on either side, so a rough surface or a band edge does not give a string of tiny moves jumping between feeds. Feeds are only lowered; longer moves keep their own. Collinear moves that then share phase, feature and feed are combined (when combining is on). Applies to every CAM operation. 0 turns it off. On the Mini Yoda model-limited Pocket following the surface, tiny moves whose feed differs by over 30 % from both neighbours fell from 942 to 15, for 7 % more estimated machining time. |

On a 23-pass Baby Yoda Contour test, combining moves alone cut the program
from 473,632 to 68,318 lines (10.4 MB to 2.1 MB) with identical warnings;
also setting a 0.02 mm path tolerance and 1.5 mm engagement spacing brought it
to 41,373 lines and halved computation time. Results depend on the model.

## Material grid resolution

The previous per-machine `stock_resolution` field is ignored and hidden;
the global value replaces it. Small tools (diameter below twice the grid
cell) trigger a warning because sub-cell contacts can be missed. Finer grids
are slower and use more memory: a 300 × 300 mm blank at 0.1 mm is 9 million
cells and is coarsened by the default cell limit. Raise the limit knowingly.

## Large models

A scanned or sculpted relief can have millions of triangles. Two settings deal
with that, and they do different jobs.

| Setting | Default | What it does |
|---|---|---|
| Draw large models with fewer triangles | On | In the **Prepare** view a model with more triangles than the limit is drawn from a reduced copy. Only the picture: placement, size, picking, slicing and CAM use the model as loaded |
| Most triangles drawn per model | 250,000 | Size of that copy. It is made once when the model is first shown (under a second for 2 million triangles) and the log says how many are drawn |
| Reduce models when they are loaded | Off | Merges vertices closer together than the tolerance as the file is read, for everything: the picture, slicing and CAM |
| Reduction tolerance | 0.05 mm | No vertex moves further than this, in the model's own units (before it is scaled). Nothing is removed until it is about the size of the model's triangles |

**The picture.** Every step of dragging or turning a model rebuilds what is
drawn. On a 2-million-triangle relief that is about 1.2 s and 244 MB a step
from the full model and 0.15 s and 26 MB from a 250,000-triangle copy. The
copy is made by merging the vertices in each cell of a grid, so detail smaller
than a cell (about 0.45 mm in that case) is not drawn, and a CAM selection
highlight, which is drawn from the real model, can sit a little above or
below the picture's surface.

**Reducing on load** is off for a reason. Measured on that same relief (a
Pocket limited by the model, 308,000 program lines), halving the triangles
did not shorten CAM planning at all: its time follows the length of the
program and the material and surface grids, not the triangle count (see
[CAM generation is slow](troubleshooting.md#cam-generation-is-slow)). What it
costs: the surface deviates from the file by up to the tolerance, downwards
as well as upwards, so a cut can go that far into the true model; the faceting
of the reduced surface adds path points; and a CAM setup saved for the model
as it was no longer fits and is cleared when the model is next opened. It
helps where the model itself is handed about: opening, and each CAM pick,
which sends the model to the compute process. Use it for roughing a relief
you will finish from the full model, or for a model far finer than the
machine can show.

The reduction is vertex clustering: fast, with a hard bound on how far a
vertex moves, but it does not keep more triangles where the surface curves.
A closed solid stays closed.

## Preview: tool and spindle

How the tool is drawn at the playback position in CAM Preview (see
[the GUI guide](gui.md)). These only change the picture: changing them does
not make the generated G-code out of date.

| Setting | Default | Effect |
|---|---|---|
| Show the tool | on | Draw the cutter (flute length and stickout). Off: the plain marker. |
| Show the spindle chuck | on | Draw the chuck. Needs the machine's Chuck diameter and the tool's Stickout length. |
| Flute length colour | `#e8c547` | The cutting length. |
| Stickout colour | `#9aa3ad` | The tool between its flute length and the chuck's face. |
| Spindle colour | `#4f6fa8` | The chuck. |
| Tool transparency | 25 % | 0 % solid, up to 95 %. Applies to the flute length and the stickout. |
| Spindle transparency | 55 % | 0 % solid, up to 95 %. |

A colour is chosen with the button showing it. **Show → Tool head** in the
View panel still switches the whole tool (or the marker) on and off.

## Conflict and collision colouring

- **Conflict** (yellow): cut segments inside a path that the planner could not
  keep on the requested climb/conventional hand because remaining material
  switches sides. They are cut at the measured engagement feed; the colour is
  a review aid, and the warning text still appears.
- **Collision** (magenta): moves named by a `Line N:` stock finding — rapid or
  spindle-off contact with current material, unclassified feed contact,
  motion below the blank bottom, an entry deeper than the tool's depth per
  pass, or contact with a protected [holding tab](cam/holding-tabs.md). Setup-level findings (unallocated stock, safe Z, part containment)
  have no single move and are not coloured.

Colouring does not alter the G-code. A program with coloured moves must be
corrected, not exported with the warning confirmed.
