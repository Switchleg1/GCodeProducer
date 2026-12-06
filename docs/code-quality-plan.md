[Documentation](README.md)

# Code quality plan (after 0.3.40)

A review of the code as it stands after 4-axis work, laser work, the leads
and the height maps were added (0.3.14 to 0.3.40), and a plan of what to
correct, refactor and consolidate. Nothing in this document has been done
yet. It follows the earlier review
([code-quality-assessment.md](code-quality-assessment.md), 0.2.97), whose
rules are in `AGENTS.md` and enforced by `tests/test_structure.py`.

The 0.3 series grew the same way the 0.2 series did: each new kind of work
(4-axis, then laser) was added beside three-axis CAM rather than into one
structure, each with its own tables, its own way of being switched on, and
its own copies of a few rules. The structure tests held (no function over
200 lines, no module over 900), so the debt is in *sameness*, not size.

## The numbers

Measured on `gcodeproducer/` at 0.3.40 (`python` AST scan, not a linter):

| Measure | Value |
|---|---|
| Modules at or within 30 lines of the 900-line limit | `libraries_constants.py` 900, `cam_editor.py` 899, `window_docks.py` 875 |
| Functions over 100 lines | 17 (longest: `plan_engagement` 189, `fdm_emit.run` 168, `surface_pocket_generator.generate` 144, `simulate` 133) |
| `if / elif` chains of 4 or more arms | 10 (longest: `simulate` 8, `widget_state.restore` 7, `model_viewer.keyPressEvent` 7, `view_state.segment_colors` 7) |
| Places that test `setup.rotary` / `.rotary` | 42 |
| Places outside `core/laser` that test `setup.laser` / `.laser` | 37 |
| Operation kinds and strategies written as string literals outside constants files | `"contour"` 30, `"pocket"` 27, `"meander"` 20, `"climb"` 19, `"endmill"` 18, `"adaptive"` 16, `"profile"` 15 |
| Fields of `Operation` | 53, of which 11 belong to one kind of work only (`laser_*`, `index_*`, `reach_*`, `edges_first`) |
| Attributes put on a `Layer` that are not fields of it | 12 (`cam_*` 10, `laser`, `laser_axis`), read back with `getattr(layer, "...", None)` in 18 places |

## A. Lists the user sees: one table, one wording, one order

### A1. Cutting strategies differ between workflows for no reason

The same strategy has three names and two orders:

| Strategy | CAM 3D | CAM 4 Axis | Laser 3D | Laser 4D |
|---|---|---|---|---|
| Lines one way | Raster lines X | Raster along X | Lines along X | Lines along X |
| Lines the other way | Raster lines Y | Raster around A (a spiral) | Lines along Y | Lines around A |
| Rings in the area's shape | Wall-parallel contours | none | Wall contours | none |
| Spiral | Spiral from the centre | none | Spiral from the centre | none |
| Order of a Pocket's list | contours, X, Y, adaptive | none | X, Y, contours | none |
| Order of a Contour's list | contours, X, Y, spiral | around, along | X, Y, spiral | along, around |

And the same strategy has two identifiers: a Pocket's rings are
`"contour"`, a Contour's are `"wall_parallel"`.

The tables are in four places: `STRATEGIES` (core, identifiers only),
`CUTTING_STRATEGIES` and `ROTARY_CUTTING_STRATEGIES`
(`gui/editors/editors_constants.py`, labels), `LASER_STRATEGIES` and
`LASER_ROTARY_STRATEGIES` (`core/laser/laser_constants.py`, labels in core),
and `LINES` (laser, a third set of words for the log).

**Plan.** One table in `core/cam/cam_constants.py`, keyed by strategy, with
its label (a template for the axis letter where it has one) and its words
for the log; one table of which strategies each (work, kind) offers, in one
order. The editor and the planners read only those.

```
STRATEGY_LABELS = {"wall": "Wall-parallel contours", "raster_x": "Raster lines X", ...}
STRATEGIES_OF = {            # (work, kind): strategies, in the order shown
    ("cam", "pocket"):    ("wall", "raster_x", "raster_y", "adaptive"),
    ("cam", "contour"):   ("wall", "raster_x", "raster_y", "spiral"),
    ("laser", "pocket"):  ("wall", "raster_x", "raster_y"),
    ("laser", "contour"): ("raster_x", "raster_y", "spiral"),      # wall contours: to be added, see D3
    ("cam4", "contour"):  ("around", "along"),
    ("laser4", "contour"): ("around", "along"),
}
```

**To decide (operator):** the wording (I propose CAM's: "Wall-parallel
contours", "Raster lines X / Y", "Raster around A", "Raster along X",
"Spiral from the centre") and the order (I propose CAM's: contours, lines
X, lines Y, spiral, adaptive; around before along). Renaming the
identifier `"contour"` / `"wall_parallel"` to one changes saved setups:
under the no-migration rule the old one would be reported as unreadable, so
either keep both identifiers and unify only the label, or you ask for a
migration.

### A2. Operation kinds: two orders

`KINDS` is pocket, profile, drill, contour; `LASER_KINDS` is profile,
pocket, contour; 4-axis offers contour first by code
(`CAMEditor.set_setup`), Laser 4D by a tuple written inline in
`WorkRows.prepare`. `ROTARY_KINDS` (which kinds have 4-axis settings) is in
the GUI's constants.

**Plan.** One `KINDS_OF = {work: kinds in order}` in `cam_constants.py`
beside `KINDS`, the same order everywhere (as `KINDS`, less what a kind of
work has not got). The planners' refusals ("4-axis work has Contour and
Pocket so far", "Laser 4D has Contour only") read the same table instead
of repeating it.

### A3. Other lists

| List | Now | Plan |
|---|---|---|
| Workflow choices | `WORKFLOW_CHOICES` plus four tuples of membership (`CAM_CHOICES`, `LASER_CHOICES`, `ROTARY_CHOICES`, the two-sided test) | One table of rows: choice, label, workflow, laser, turning, two-sided, machine workflow, pane title (see B1) |
| "CAM 4 Axis" / "Laser 4D" | two words for the same thing | to decide: "4 Axis" or "4D" for both |
| Color by | `COLOR_MODES` lists 8; the combo adds 6 by an inline tuple; which are enabled is code in `_on_workflow` | a column in the table: which kinds of work offer it |
| Holding-tab directions | `TAB_DIRECTIONS` is (label, key) pairs, `ROTARY_TAB_DIRECTIONS` a dict of key to label | same shape, same order |
| Lead modes | `(key, label)`; every other list is `(label, key)` | `(label, key)` |
| Profile sides | `OPERATION_SIDES` is keys only, labelled in the editor | `(label, key)` in the table |
| Machine settings | CAM and laser machines name the same things (work area, rapids, Max feed, rotary) in separate `Param` lists with different help texts | shared `Param`s defined once and used in both lists |

## B. One structure for every kind of work

Three-axis CAM, 4-axis CAM and laser work are switched on in three
different ways and laid out in three different shapes.

### B1. How a kind of work is chosen

| | Three-axis CAM | 4-axis | Laser |
|---|---|---|---|
| In the setup | (default) | `setup.rotary` ("a" / "b" / "") | `setup.laser` (bool) |
| In the window | `workflow == "cam"` | choice `cam4`, read from the setup | choice `laser` / `laser4`, plus `window.laser` |
| Planner entry | `Sequencer.operation` | `if setup.rotary` inside `Sequencer.operation` | `if setup.laser` at the top of `Sequencer.run` |
| Per operation | `generator_for(op)` (a table) | `if op.kind == "pocket"` / else | `if op.kind == "contour"` / else |
| Program | `MotionPlanner` + `CAMEmit` | `layer.cam_rotary` tested per layer in `MotionPlanner.run` | `if setup.laser` at the top of `CAMEmit.run` |
| Material replay | `simulate_material` | `if prog.rotary` in `CAMEmit.run` | inside `LaserProgram` |

**Plan.** One description of a kind of work, and one table of them:

```
@dataclass(frozen=True)
class WorkMode:            # core/cam/work_mode.py
    key: str               # "cam", "cam2", "cam4", "laser", "laser4"
    label: str
    laser: bool
    turning: bool
    two_sided: bool
    machine_workflow: str  # which machines are offered
    planner: type          # plans one operation into layers
    program: type          # writes the layers as G-code
    material: type | None  # replays the program for Preview
```

`CAMSetup.mode` gives it (from `rotary`, `laser`, `two_sided`: no saved
data changes). The sequencer, the emitter and the window ask the mode
instead of testing the three flags: the 79 tests of `.rotary` and `.laser`
fall to a handful.

### B2. Where the code of a kind of work lives

| | Three-axis | 4-axis | Laser |
|---|---|---|---|
| Generators | `core/cam/operations/*_generator.py` | `core/cam/operations/rotary_*.py` (6 files) | `core/laser/laser_contour.py`, `laser_rotary.py`, and in `laser_planner.py` |
| Motion | `core/cam/planner/motion_planner.py` | `planner/rotary_motion.py`, `planner/rotary_pocket.py` | `core/laser/laser_program.py` (plans and writes) |
| Material | `core/cam/material*.py`, `height_stock.py` | `core/cam/rotary_stock.py`, `rotary_material.py` | `core/laser/laser_material.py` |
| Program writer | `stages/cam/cam_emit.py` | same, branches on `s.turn` | `core/laser/laser_program.py` |
| GUI rows | inline in `cam_editor.py` | `rotary_row.py` | `laser_row.py`, both via `work_rows.py` |

**Plan.** The same four parts for each, under the same names:

```
core/cam/three_axis/   operations/  motion.py  material.py  program.py
core/cam/four_axis/    operations/  motion.py  material.py  program.py
core/laser/            operations/  motion.py  material.py  program.py
```

with a shared base for what is the same (an `OperationPlanner` giving
layers; a `ProgramWriter` taking moves). `LaserProgram` is split into its
planning of moves and its writing, as CAM's are; `CAMEmit._serialize_segments`
(one function for three-axis and turning moves, told apart by `s.turn`) is
split the same way. The cutter's rows of the Operation pane become a
`CutterRows` class beside `LaserRow` and `RotaryRow`, which takes
`cam_editor.py` (899 lines) well under the limit.

This is the largest item: it moves about 25 files and changes no behaviour.
It should be done in three steps (4-axis, laser, three-axis), each with the
whole suite, the relief example and the Yoda check before and after.

### B3. What crosses between the parts is not declared

- A `Layer` is given 12 attributes it does not declare (`cam_rotary`,
  `cam_rotary_lift`, `cam_index`, `laser`, `laser_axis`, ...), read back
  with `getattr(layer, "...", None)`. **Plan:** a `LayerPlan` dataclass
  (tool, operation, cutting data, and one optional part per kind of work)
  as a declared field of `Layer`.
- `Path` grew `phases` (4-axis) and `power` (laser) beside
  `cut_conditions`: three parallel per-move lists. **Plan:** one per-move
  record.
- `Operation` holds every kind of work's settings flat (53 fields).
  **Plan:** keep the saved form (no migration), but give the planners a
  typed view per kind of work (`op.laser`, `op.four_axis`) so that a laser
  planner cannot read a cutter's field by mistake. Decide whether the saved
  form may change.
- `GCodeProgram` has `rotary` and `display_z` added by attribute and copied
  by hand in `clone`.

## C. Rules that exist more than once

| Rule | Copies | Plan |
|---|---|---|
| "Does this move cut?" (below what is left by more than a little) | `FOLLOW_CUT_LEAST` 0.02 (`follow_pieces.py`), `ROTARY_CUT_LEAST` 0.01 (`rotary_passes.py`, `rotary_lines.py`), `LASER_LEAST_POWER` | one function and one constant |
| "Lift over a stretch with nothing to cut longer than ..." | `FOLLOW_GAP_DIAMETERS` 10 (Contour after another), `ROTARY_FOLLOW_GAP` 3 turns, `LASER_SKIP` 2 mm, `AIR_GAP_DIAMETERS` 2 (model-limited Pocket), each with its own splitting code (`cutting_pieces`, `RotaryPasses._stretches`, `LaserDepth.burnt`, `LaserRotary._stretches`, `MotionPlanner._material_runs`) | one `stretches(flags, lengths, gap)`; the four gaps stay as constants, stated in one place with why they differ |
| The material an operation leaves for the next | `LeftMaterial` (three-axis), `RotaryContourGenerator.leave_stock`, `RotaryPocket.leave_stock` | one interface (`cut(layers)`, `rest(...)`) with a flat and a turning implementation |
| Replaying the program for Preview | `MaterialSimulation`, `RotaryMaterial`, `LaserMaterial` | one interface giving outputs and the live material; three implementations behind it |
| Power or height from the model under a move | `LaserDepth` (flat) and `LaserRotary.paths` (turning) repeat the share, quantising, stretch and merge code | `LaserRotary` uses `LaserDepth`'s with a turning surface |
| "A pass no lower than the model, a depth of cut below what is left" | `ContourGenerator.follow`, `RotaryPasses._target`, `LaserDepth.burnt` | one statement of the rule; three surfaces |
| Lines across an area | `surface_raster`, `scan_fill` via `pocket_paths`, `LaserContour._rows` | the laser Contour uses `surface_raster`'s rows, as its spiral already uses `surface_spiral` |
| Whether an operation follows this one | `RotaryContourGenerator.more_after`, used by `RotaryPocket` from another class | a method of the planning context |
| Joining neighbouring moves | `simplify3d`, `LaserDepth.burnt` (the 0.3.38 fault: joined across corners) | one function, with the corner rule |

## D. Logic that should be a table

### D1. Chains of `if / elif`

| Function | Chain | Table |
|---|---|---|
| `core/gcode/simulation.simulate` (133 lines, 36 branches, 33 comparisons with strings) | G0/G1/G2/G3/G90/G91/G92/M82/M83/T... | `{command: handler}` |
| `gui/rendering/view_state.segment_colors` | 7 colour modes | `{mode: colouring function}`, the same table as the Color by list (A3) |
| `gui/history/widget_state.restore` and `capture` | 7 widget classes | `{widget class: (read, write)}` |
| `gui/rendering/model_viewer.keyPressEvent`, `_update_info` | 7 and 6 arms | `{key: action}`, `{mode: text}` |
| `gui/application/preview_inspection._update_legend` | 4 modes | a column of the Color by table |
| `core/settings/preferences.validated` | 4 arms by type | `{type: check}` |
| `CAMEmit._serialize_segments` | by phase, then by `s.turn` | `{phase: writer}` per program writer (B2) |

### D2. Visibility and enabling in the Operation pane

`CAMEditor._selected` decides which rows show with 9 comparisons against
kind names (`op.kind == "profile"`, `== "pocket"`, `in AREA_KINDS`, ...),
then `WorkRows.show` hides a list of them again for laser work, then
`_update_stay_down`, `_limit_toggled` adjust further.

**Plan.** One table:

```
ROWS = {            # row: the (work, kind) pairs that show it
    "side":           {("cam", "profile"), ("laser", "profile")},
    "overcut":        {("cam", "pocket"), ("laser", "pocket")},
    "limit_by_model": {("cam", "pocket")},
    "stepover":       {("cam", "pocket"), ("cam", "contour")},
    ...
}
```

and one loop. The same for which fields a new operation starts with
(`CAMEditor.add_operation` and `WorkRows.new` set them in code).

### D3. What a kind of work has

Refusals are written out where they happen ("laser work has Profile, Pocket
and Contour", "Laser 4D has Contour only so far", "wall contours can be at
most the beam's width apart", 4-axis strategies refused in three-axis work
in `ContourGenerator.generate`). With A1 and A2 these become one check
against the tables, with one sentence.

## E. Other findings

- **Long functions** (over 100 lines, the "split now" mark in `AGENTS.md`):
  `plan_engagement` 189, `fdm_emit.run` 168,
  `surface_pocket_generator.generate` 144, `simulate` 133,
  `surface_raster` 123, `MotionPlanner.feed_move` 122 and `run` 115,
  `param_editor._make` 122, `resolve_cutting` 112. `MotionPlanner.run`
  gained branches for 4-axis and held angles; B1 takes them out again.
- **Modules at the limit:** `libraries_constants.py` (900) cannot take
  another line: the laser machine's table already had to go elsewhere
  (`laser_constants.py`), so machine schemas are now in two packages.
  **Plan:** one `*_constants.py` per profile kind (`machine_constants.py`
  with FDM, CAM and laser side by side; `tool_constants.py`;
  `catalog_constants.py`).
- **`getattr(obj, "name", default)` for things that always exist** (23 in
  the planner): hides a missing field. Goes with B3.
- **String literals for kinds, strategies, cutter types and directions**
  (150+): `op.kind == "contour"` in 30 places. **Plan:** named constants
  (`KIND_CONTOUR`) or, better, the tables of A and D so that the code rarely
  names one at all.
- **The beam as a tool:** `LaserBeam.tool()` makes a tool profile of type
  `"endmill"` because the tool schema has no laser. It works; it is a
  disguise. **Plan:** with B1 a kind of work says what its tool is.
- **Laser machines and the CAM workflow:** `wf.LASER` is a machine's
  workflow but not in `wf.ALL`; `render_box` reads `job.machine.workflow`
  where everything else reads `job.workflow`. With B1 this is one place.
- **Tests:** `test_gui.py` is 1,795 lines, `test_rotary.py` 938; laser
  tests parse G-code text with three hand-written loops. **Plan:** a shared
  `moves(program)` helper in `tests/helpers.py`; split `test_gui.py` by
  workflow.
- **Guides:** `four-axis.md` and `laser.md` each describe leads, feeds on
  turning moves and Preview material that also apply to the other. **Plan:**
  state each once and link.
- **The 0.3.35 fault** (a laser machine without Z drew a printer's bed) came
  from a rule spread over two files with no name: "a work volume's height is
  negative for CAM". **Plan:** the `WorkMode` says whether work is below Z0.

## Suggested order

Each step is one request: behaviour unchanged unless stated, the whole
suite, the relief example, the Yoda check and the benchmark table before
and after.

| Step | What | Changes what the user sees |
|---|---|---|
| 1 (done, 0.3.41) | A1, A2, A3: the tables of strategies, kinds and other lists, in core; one wording and order | Yes: names and order of list entries |
| 2 (done) | D2, D3: the Operation pane's rows and defaults from a table; `CutterRows` out of `cam_editor.py` | No |
| 3 (done) | B1: `WorkMode`; the flags' tests replaced | No |
| 4 (done) | C: the shared rules (cuts?, stretches, joining moves, material left) | No (the constants stay as they are) |
| 5 (done, 0.3.43) | B3: `LayerPlan`, per-move record, typed views of `Operation` | Yes: operations saved before are left out |
| 6 (done) | B2: the same four parts per kind of work, in three sub-steps | No |
| 7 (done) | D1: the `if / elif` chains as tables | No |
| 8 (done, 0.3.44) | E: long functions, constants files split, tests and guides | Laser machine form: one wording with CAM's |

Steps 1 to 3 are small and remove most of what makes a new kind of work
costly to add. Step 6 is the large one and is safer after 3 to 5.

## Decided (operator, after the review)

1. Wording and order of cutting strategies: CAM's, as proposed in A1.
2. One identifier for wall contours. No migration: a saved operation with
   the old identifier is reported as left out (`CAMSetup.left_out`).
3. "CAM 4D" and "Laser 4D".
4. The saved form of an operation may change (B3): each kind of work's
   settings grouped in the file, no migration. Operations saved before
   that step will be reported as left out and made again.
5. A laser Contour offers wall contours too. No adaptive clearing for laser
   work. Each kind's list is then CAM's, less adaptive: Pocket wall, X, Y;
   Contour wall, X, Y, spiral.

## Done

**Step 1 (0.3.41).** `cam_constants.py` holds `WORK_LABELS`, `KINDS_OF`,
`STRATEGY_LABELS` and `STRATEGIES_OF`; `CAMSetup.work` says which kind of
work a setup is; `core/cam/work_offers.py` gives the lists
(`strategy_choices`) and the one refusal (`check_offered`), called once per
operation by the sequencer. Gone: `CUTTING_STRATEGIES`,
`ROTARY_CUTTING_STRATEGIES`, `CLEARING_STRATEGIES`, `OPERATION_SIDES`,
`ROTARY_KINDS` (GUI), `LASER_KINDS`, `LASER_STRATEGIES`,
`LASER_ROTARY_STRATEGIES`, `LINES` (laser), `ROTARY_STRATEGIES`, and five
refusals written out where they happened. One identifier for wall contours
(`wall_parallel`). Lead modes, profile sides and both tab-direction lists
are `(label, key)`. Color by: `COLOR_BY` and `COLOR_MODE_WORK` replace an
inline tuple and three comparisons. The strategy list of the Operation pane
is filled in one place (`CAMEditor._selected`) for every kind of work;
`WorkRows` no longer fills it for laser work.

Left for later steps: the workflow choices' four membership tuples (step 3,
with `WorkMode`); the machine settings shared by CAM and laser machines
(step 8, when `libraries_constants.py` is split: it is at 900 lines).

**Step 2 (after 0.3.41, no change to what the program does).** Which rows
of the Operation pane show, and which are enabled, are two tables
(`OPERATION_ROWS`: row, kinds of work, operation kinds, a flag of the
operation; `OPERATION_ENABLED`: row, (kind, strategy) pairs) read by one
method, `CAMEditor.show_rows`; gone are 14 visibility and enabling
statements spread over `_selected`, `_edit`, `_update_stay_down`,
`_limit_toggled` and `WorkRows.show`/`cutter_rows`. What a new operation
starts with by kind of work is `NEW_OPERATIONS` (was `WorkRows.new` and an
inline test in `add_operation`). The cutter's rows (Start and End Z, depth
of cut, spindle and feeds, direction, leads, stepover, roughing clearance,
engagement feeds) are `CutterRows` (`gui/editors/cutter_rows.py`), with
their own load and store; their tooltips are a table (`CUTTER_TIPS`).
`cam_editor.py` went from 895 to 650 lines. `LeadArcs` takes its two boxes
and a callback instead of the editor.

**Step 3 (after 0.3.42, no change to what the program does).** `WorkMode`
(`core/cam/work_mode.py`) describes a kind of work: its key and label, whose
operations it offers, laser or cutter, turning, two-sided, and the workflow
of its machines. `WORK_MODES` (`cam_constants.py`) holds the five, in the
Workflow box's order, and replaces `WORK_LABELS`; the Workflow box is built
from it. `CAMSetup.mode` gives a setup's (`work_offers.mode_of` from the
saved flags: no saved data changed) and `CAMSetup.set_mode(key, axis)`
replaces `set_two_sided`, `set_laser` and three-way flag juggling;
`set_rotary` now only turns the axis of turning work. Gone from the window:
`TWO_SIDED_CHOICE`, `ROTARY_CHOICE`, `LASER_CHOICE`, `LASER_ROTARY_CHOICE`,
`CAM_CHOICES`, `LASER_CHOICES`, `ROTARY_CHOICES` and the choice-from-flags
chains in `MainWindow` and `PlateModels._sync_sides`; the window keeps the
chosen `work_mode` (`window.laser` and `machine_workflow()` read it). The
sequencer, the laser planner, `CAMEmit`, `CAMProfile`, `build_job` (which
machines a setup runs on), the Operation pane and `WorkRows` ask the mode.
`CUTTER_WORK` and `LASER_WORK` of the Operation pane's table come from it.

Not done here: the mode does not yet name its planner, program writer and
material replay (they move in step 6, B2, when each kind of work has the
same four parts); `setup.rotary` stays where the axis letter itself is
meant, and `setup.two_sided` where sides are handled.

**Step 4 (after 0.3.42, no change to what the program does).**
`core/cam/pass_rules.py` states three rules once: `cutting` (a move cuts
what is left when more than a least below it), `stretches` (the stretches a
pass runs: off at its ends left out, off between split when it spans more
than a gap) and `joined` (neighbouring moves made one unless the value
changes or the way turns a corner or back: the 0.3.38 corner rule). Their
users: `follow_pieces.cutting_pieces` (three-axis Contour after others),
`RotaryPasses` and `RotaryLines` (4-axis), `MotionPlanner._material_runs`
(air in three-axis paths), `LaserDepth` and `LaserRotary`; gone are the
five hand-written splitting loops and `LaserRotary._stretches`.
`LaserRotary` makes its paths with `LaserDepth.paths`. The figures stay as
they were, but stand in one block of `cam_constants.py` saying why they
differ (`FOLLOW_CUT_LEAST`, `ROTARY_CUT_LEAST`, `FOLLOW_GAP_DIAMETERS`,
`ROTARY_FOLLOW_GAP`, and `AIR_GAP_DIAMETERS` and `LASER_SKIP` moved there
from `planner_constants.py` and `laser_constants.py`). The planning
context gives `more_after(place)` (was a static method of
`RotaryContourGenerator` used by `RotaryPocket`) and `turning_stock(axis)`
(the turning stock was made in two places). Evidence: the suite, the relief
example, the Yoda check, and the laser Contour of the cat's paw session
(identical paths and powers, 1,575 paths).

Left, with reasons: one interface for the material left and for the
Preview replays belongs with step 6 (B2), where each kind of work's
material part is made; the rule "a pass no lower than the model, a depth of
cut below what is left" and lines across an area (`surface_raster` rows for
the laser Contour) change how passes are built and are not one-for-one
replacements, so they wait for a request that may change output;
`simplify3d` joins by a tolerance, not by equal values, and stays apart.

**Step 5 (0.3.43).** `LayerPlan` is a declared field of `Layer`
(`Layer.plan`): tool, group, operation and its key, cutting data, area,
and one part per kind of work (`rotary` and `rotary_lift`, `held`,
`laser`). Gone: eleven attributes added to layers by hand and read back
with `getattr(layer, "...", None)`, and `laser_axis` (never read). A
toolpath's per-move data is `Path.moves` (`PathMoves`: `conditions`,
`phases`, `power`), columns rather than a record per move because a laser
pass may have millions of moves. `GCodeProgram.clone` copies `rotary` and
`display_z` without `getattr` (both were already declared). The laser's and
4-axis work's settings of an operation are `Operation.laser`
(`LaserSettings`) and `Operation.four_axis` (`FourAxisSettings`), saved as
groups (`SETUP_SCHEMA` 2). An operation saved in the flat form is left out
and named (`CAMSetup.earlier`), as decided. The cutter's settings stay at
the top level of `Operation`: all kinds of work but the laser read them.

**Step 6 (after 0.3.43, no change to what the program does).** Each kind of
work has its parts under the same names:

| | Operations | Motion | Material | Program |
|---|---|---|---|---|
| 4-axis (`core/cam/four_axis/`) | `operations/` (`contour`, `pocket`, `passes`, `lines`, `partial`, `leads`, `rates`) | `motion` (RotaryMotion) | `material` (RotaryMaterial), `stock` | `program` |
| Laser (`core/laser/`) | `operations/` (`planner`, `contour`, `turning`, `depth`, `flat_surface`) | `motion` (LaserMotion) | `material` (LaserMaterial) | `program` (LaserProgram) |
| Three-axis | `core/cam/operations/` | `core/cam/planner/` | `core/cam/material_simulation.py` and the height grids | `core/cam/three_axis/program` |

6a moved fourteen 4-axis modules (and `FourAxisSettings`) into
`core/cam/four_axis/`, with their 36 constants in `four_axis_constants.py`
(`ROTARY_CUT_LEAST` and `ROTARY_FOLLOW_GAP` stay in the shared block of
step 4). 6b gave the laser the same layout; `LaserMotion` (lengths, the
work-area check, the angle unwound, the feed of a turning move) is split
from `LaserProgram`, which now only writes; `LaserSettings` moved to
`core/laser/settings.py`. 6c: `CAMEmit._serialize_segments` asks each kind
of work's program part (`move_words`, `rate_text`) instead of branching on
`s.turn` through its body.

Three-axis operations, motion and material were **not** moved under
`three_axis/`: they are the base the others build on (the laser plans
Profile and Pocket with the same generators; a 4-axis Pocket is three-axis
work at a held angle), and naming them three-axis would mislabel shared
code. Evidence: the suite, the relief example, the Yoda check, and the
programs of the Zombie head (4-axis, 1,695,907 lines) and the cat's paw laser
Contour (1,183,885 lines), identical before and after.

**Step 7 (no change to what the program does).** The chains are tables
of method names, each method saying what it does:

- `simulate`: the commands that change the machine's state are
  `STATE_COMMANDS` (`gcode_constants`) naming `MachineState` methods
  (`core/gcode/machine_state.py`); 133 lines became 50. Same arrays on a
  600,000-line test program, 7 % slower (0.32 s to 0.34 s).
- Color by: `COLORINGS` names a `ViewState.by_<mode>` method for each mode,
  `COLOR_LEGENDS` the legend of each (Speed's is worked out),
  `OWN_TRAVEL_COLORS` the modes that colour travel themselves.
- Undo: `WIDGET_KINDS` (`history_constants`) names the kind of each widget
  class, read and put back by `WidgetKinds.capture_<kind>` /
  `restore_<kind>` (`gui/history/widget_kinds.py`).
- Preferences: `PREFERENCE_CHECKS` names a `PreferenceChecks` method per
  type.
- `CAMEmit`: each kind of work's program part (step 6c).

Not done: `ModelViewer.keyPressEvent` and `_update_info`. Their arms each
do something different (a signal, a mode change, a method), their order
matters, and `ModelViewer` is at the 40-method limit: a table would need a
method per arm, so it waits for that class to be split (step 8).

**Step 8 (0.3.44).**

- **Constants split.** `libraries_constants.py` went from 900 to 447 lines.
  The machine forms of all three kinds of machine stand side by side in
  `core/libraries/machines/machines_constants.py` (`MACHINE_FDM`,
  `MACHINE_CAM`, `MACHINE_LASER`; the laser's was in `laser_constants.py`).
  The laser's Work area, rapids, Max feed and Rotary axis settings are the
  CAM machine's with its own defaults (`replace`), so the two now read
  alike: "Rotary top speed" (was "Rotary max rate" on a laser), and the
  Feed on turning moves choices name their controllers. The tool catalogue
  is `core/libraries/catalog/` (`tool_catalog.py`, `catalog_constants.py`).
- **Long functions.** `plan_engagement` (189 lines) is `EngagementPass`
  (`core/cam/engagement_pass.py`), a method per step: link, measure,
  orient, the side a slot advances into, conflicts, clear, report;
  `_conditions` (a compatibility wrapper nobody called) is gone.
  `FDMEmit.run` (168) is `PrintLimits` (speed and flow caps),
  `LayerWriting` (what each layer is written with), `_bridge`,
  `_plan_config` and `_write_layer`. `SurfacePocketGenerator.generate`
  (144 to 107) gave up `blank_edge`, `slopes`, `levels` and
  `report_widths`. Evidence: the suite, the relief example, the Yoda check,
  and two FDM prints byte for byte the same.
- **`getattr` on things that always exist:** the operation of a layer
  (`MotionPlanner`) and `Path.closed`.
- **Tests:** `test_gui.py` (1,802 lines) is four files by workflow:
  `test_gui.py` (the window in general), `test_gui_fdm.py`,
  `test_gui_cam.py`, `test_gui_laser.py`; the laser tests read moves with
  one helper, `tests/helpers.motion_words`.
- **`ModelViewer`**: what it says and what Esc does in each mode are two
  tables (`VIEWER_HINTS`, `VIEWER_ESCAPES`) read by `ViewerModes`; the
  step 7 leftover.
- **Guides:** the laser guide links to the 4-axis one for the feed of a
  turning move instead of describing it again.

Still over 100 lines (the 200-line limit holds): `surface_raster` 123,
`ParamEditor._make` 122, `MotionPlanner.feed_move` 122 and `run` 115,
`smooth_link` 118, `build_parser` 116, `job_variables` 113,
`FDMSupport.run` 112, `resolve_cutting` 112, `generate` 107,
`window_state.restore` 106, `_drop_batch` 105, `cut_pieces` 104,
`chain_band` 101. The motion planner's two carry state from layer to layer
in locals and want a class of their own for it; each is a step of its own,
judged on the Yoda check and the benchmark table.

## What this review did not do

It did not run a duplicate-code detector, measure test coverage, or profile.
The counts are from an AST scan and `grep`; the judgements of what is "the
same rule" are from having written or read each copy, and each should be
checked against its tests when it is consolidated.
