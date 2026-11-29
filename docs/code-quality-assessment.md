[Documentation](README.md)

# Code quality assessment (0.2.96) and what was done (0.2.97)

A read-only review of the repository as it stands at 0.2.96. Nothing was
changed for it. Figures come from walking the source with Python's `ast`
module and `ripgrep`; no linter, type checker or coverage tool is installed in
this environment, so those results are absent rather than clean.

Each finding says what was seen, why it matters and what would fix it.
Priorities: **High** = a defect risk or something that slows every change;
**Medium** = worth doing when the area is next touched; **Low** = tidiness.

## What was done about it (0.2.97)

Every finding below was worked through in 0.2.97. The findings are kept as
written, as the record of what was wrong; this section says what became of
each and what is still open.

| Measure | 0.2.96 | 0.2.97 |
|---|---|---|
| Package | 323 files, 30,761 lines | 278 files, 34,385 lines (formatted; 52 re-export modules and the old Adaptive code gone) |
| Tests | 989 cases, about 8 minutes | 834 cases, about 6 minutes (tests of deleted code went with it) |
| Functions over 200 lines | 4 | 0 (longest 182) |
| Functions over 100 lines | 19 | 14 |
| `MainWindow` | 2,703 lines, 159 methods | 614 lines; eight more classes of 160 to 840 lines |
| Function-local imports | 371 | 0 |
| `except Exception` | 19 | 7: plug-in loading, the worker loop, shader compilation, importers, the last-resort hook |
| Lines over 120 characters | 171 | 0 |
| Re-export modules | 79 | 3, the plug-in API, with `__all__` |
| Public classes and module functions without a docstring | 192 | 0 |

**High**

1. `MainWindow`: split into `WindowDocks`, `ProcessPresets`, `PlateModels`,
   `ModelPlacement`, `CamPicking`, `SupportBlocks`, `Slicing` and
   `PreviewInspection` (one file each), plus `SessionKeeper`. *Open:* the
   split is by responsibility, not by state. The classes still work on the
   window's widgets and fields through `self.w`; none can be built or tested
   without a window. `WindowDocks` is 842 lines of widget construction.
2. `clear_pocket`: now `PocketClearing` (its phases as methods) and
   `IslandWave`, with identical output on 25 shape and option cases. No
   function in the package is over 200 lines.
3. Engagement: one measurement, `core/cam/cut_contact.py`, used by the
   Adaptive fronts, the feed planner, Contour and `tools/audit_linear_air.py`;
   which material model decides what is written down in
   [material state](cam/material-state-and-leads.md#which-one-decides-what).
   This changed output: feed bands now agree with the Adaptive limit (see
   [engagement](cam/engagement-and-feeds.md#estimation-method-and-links)).
   *Open:* the passes along the walls after an Adaptive depth are measured
   and reported, not limited. There are still four material models; they are
   now measured the same way, not merged.
4. Checks: `ruff` (lint and format), `mypy` on the typed parts, coverage and
   a Windows CI workflow are configured, and the tree passes them. *Not
   verified:* the workflow has not run on GitHub; it was only run step by
   step here. `mypy` covers three packages, not the whole tree.
5. Hanging GUI tests: any modal dialog in a test raises `UnexpectedDialog`;
   a hang is stopped after 300 s with a stack dump.
6. Superseded Adaptive code: deleted with its tools and tests (71 files);
   the helix entry it still supplied moved to `wavefront/entry.py`.

**Medium**

7. Re-export modules removed; imports name the defining module.
8. One format (`ruff format`), checked in CI.
9. `SliceResult`, `MaterialOutput`, `ClearingReport`, `LevelSummary`
   replace dicts across boundaries. *Open:* 26 % annotation coverage is
   little changed; the nested records inside `ClearingReport` are still dicts.
10. Imports at module level; the cycles this exposed were broken.
11. Constants modules hold only constants (a test enforces it); shaders are
    `.glsl` files; `cam_constants.py` lost what only a sub-package used.
12. Tuning constants: every cutter is planned at the size the lengths were
    tuned for, so each acts as a share of the cutter
    ([wavefront clearing](cam/wavefront-clearing.md#every-cutter-is-planned-at-one-size));
    the evidence that exists is recorded in `wavefront_constants.py`;
    `tools/benchmark_shapes.py` prints the table. This changed output for
    every cutter that is not 4 mm. *Open:* for about half the constants no
    figure was ever kept, and the file says so.
13. One Pocket area builder (`clearing_region.pocket_area`) for both
    generators. *Open:* they are still two generators.
14. Contour strategies take one `SurfaceBand`.
15. Shared test builders are in `tests/helpers.py`; operations are built
    through the constructor.
16. A saved setup carries a format number; a partial read is reported and
    the stored copy kept until something changes
    ([profiles and state](profiles-and-state.md#when-a-saved-setup-or-session-cannot-be-read-in-full)).
17. Live material: only the cut rows cross the process boundary (3.5 MB
    instead of about 36 MB on the Mini Yoda); the window replays them a
    moment at a time.

**Low**: `except` blocks narrowed and what they catch logged; unreadable
library files named; `Operation` named after its kind; `requirements.txt`
removed; AGENTS.md versioning rule changed; `PROGRESS.md` became
`CHANGELOG.md` and the working notes; three captures retaken and four
historical pictures dropped; `examples/relief-part` with a check that needs
no one's settings; docstrings on every public class and module-level
function. *Open:* 390 public methods still have no docstring; the Prepare
and Preview screenshots that predate the current layout could not be retaken
without a display and are still marked as earlier captures.

**Found on the way, and left open:** the relief-part check has two feed
descents typed air whose edge overlaps a sliver of stock a few hundredths of
a millimetre wide that the planner's material grid does not resolve
(`examples/relief-part/README.md`).

## The numbers

| Measure | Value |
|---|---|
| Package | 323 Python files, 30,761 lines |
| Tests | 81 files, 13,014 lines, 723 test functions (989 cases with parameters); full run about 8 minutes |
| Functions | 1,465; 978 (67 %) have no docstring; 382 (26 %) carry any type annotation |
| Functions over 100 lines | 19 (4 over 200) |
| Function-local `import` statements | 371 |
| `except Exception` | 19; bare `except:` 0 |
| Lines over 120 characters | 171 (11 over 160) |
| Re-export modules under 600 bytes | 79 |
| Unused imports outside re-export modules | 99 in 26 files (most are deliberate re-exports without `__all__`) |
| `TODO` / `FIXME` markers | 0 |
| Tuning constants | 89 in `wavefront_constants.py`, 81 in `cam_constants.py`, 21 planner, 15 operations |

## High priority

### 1. `MainWindow` is a 2,703-line class with 159 methods and 142 attributes

`gui/application/main_window.py` owns the menus, docks, model list, placement,
support blocks, stock, CAM picking, slicing, the preview, playback, material
display, sessions, settings and export. `_build_docks` alone is 237 lines.
Every GUI feature this year was added by inserting into this file, and two of
the regressions found while doing so (a test that hung on a modal dialog, a
form edit that overwrote values set directly on the model) came from not being
able to see which method touches what.

*Fix:* move cohesive groups into their own controllers that the window owns:
preview/playback/material (the newest and cleanest seam: `_on_cursor`,
`_on_head`, `_update_live_material`, `_show_tool_at`, `_on_material_output`),
slicing and results, sessions, CAM picking. Each takes the window's widgets it
needs in its constructor. No behaviour change is needed to start.

### 2. `clear_pocket` is one 750-line function

`core/cam/wavefront/planner.py::clear_pocket` has 24 parameters, 14 nested
functions (one of them, `wave`, 262 lines), indentation 14 levels deep, and
shares state between its closures through one-element lists (`cleared[0]`,
`run_off[0]`, `scraps[0]`) and `nonlocal stock`. It is the heart of Adaptive
clearing and the function most often changed; this session's three attempts
at evening out engagement each took several rounds partly because the piece
loop, the ladder and the bookkeeping of two stocks (`stock`, `own`) cannot be
exercised separately.

*Fix:* a `PocketClearing` class holding the state (`stock`, `cleared`,
`strokes`, `travel`, the wall band) with the phases as methods: seeds and
islands, `wave`, restarts, corners, wall profile, rest. `wave` itself splits
into "choose the front", "shape it", "cut its pieces", "advance". The existing
tests on the shape files pin the behaviour while it is moved.

### 3. Four material models and four engagement measures

Stock is modelled by `PlanarStock` (exact 2D per depth), `HeightStock` (grid),
`SweepStock`/`HybridStock` (recorded sweeps with block bounds) and now
`LiveMaterial` (a second `HeightStock` replay for the preview); the model by
`ModelShadow` and `DropSurface`. Engagement is measured by `engagement.py`
(grid samples), `wavefront/contact.py` (exact arcs against polygons),
`surface_engagement.py` and, outside the package, `tools/audit_linear_air.py`
(a third definition of "width").

They do not always agree, and the disagreements have cost time: the audit
reports the Adaptive wall pass as over the limit while the planner does not
measure it at all; a planner-side "air" label was vetoed by recorded sweeps
because the grid could not see a thin skin; `material.py` cuts the planner's
height field at `radius + CLEARANCE_MARGIN` to paper over a rounding
difference.

*Fix:* write down, in one place, which model is authoritative for which
question (planning, safety veto, display) and make the others derive from it
where they can. At minimum the wall pass after an Adaptive depth should be
measured with the same contact function the fronts use, and the audit tool's
width should be the planner's.

### 4. No automated checks beyond the tests

There is no CI, no linter, no formatter, no type checker and no coverage
measurement; `pyproject.toml` lists only `pytest` as a development dependency.
Several rules the project relies on are enforced by convention or by one-off
tests (number boxes, one class per file, generated reference current).

*Fix:* add `ruff` (lint and import order), run it and the test suite in a
GitHub Actions workflow on Windows, and add `coverage` to learn what the 989
cases do not reach. `mypy` on `core/` only is worth it once annotations exist
(see 9).

### 5. GUI tests can hang instead of failing

A slice that fails inside a GUI test opens a modal `QMessageBox` and blocks in
`exec()` for ever; this happened during 0.2.93 and looked like a 50-minute
timeout. `tests/test_gui.py` patches `QMessageBox.warning` in places but not
`exec`.

*Fix:* an autouse fixture in `tests/conftest.py` that replaces
`QMessageBox.exec` (and `QFileDialog` statics) with a function that raises,
and `faulthandler_timeout` in the pytest configuration so a hang prints where
it is.

### 6. Superseded Adaptive code still ships

Nine `core/cam/adaptive_*.py` modules and `hsm_contact.py` (about 1,200 lines
with the offline `wavefront/xyz_*.py` prototype) are the generators the
wavefront planner replaced. The package no longer imports
`adaptive_paths.py`; it is reached only from `tools/check_adaptive_session.py`.
Parts of the old set are still imported by live code (`adaptive_entry.py`
supplies `seed_entry` to the wavefront planner), so what is dead and what is
not cannot be told from the names. Three of the ten functions with the most
parameters in the project are in these files.

*Fix:* move what the wavefront planner still uses (`seed_entry`) into
`wavefront/`, delete the rest with their tools, and keep the XYZ prototype in
`tools/` or a branch until it is either finished or dropped.

## Medium priority

### 7. 79 re-export modules, used by the package itself

`core/cam_paths.py`, `core/profiles.py`, `gui/main_window.py` and 76 more
exist only to keep old import paths working. Tests import through them 104
times, and the package itself 123 times, so a reader meets two names for most
things (`gcodeproducer.core.profiles.Profile` and
`gcodeproducer.core.libraries.profile.Profile`). Five of them are referenced
by tests only. Because none declares `__all__`, a lint run reports 99 unused
imports, hiding real ones.

*Fix:* stop using the facades inside the package (mechanical), add `__all__`
to those kept for plugins or external scripts, and delete the ones only tests
use after pointing the tests at the real modules. AGENTS.md says to preserve
compatibility facades; that rule would need to say for whom.

### 8. Two code styles in one package

Older CAM modules (`material.py`, `height_stock.py`, `leads.py`, parts of
`main_window.py`) are written without spaces after commas, with `if x:return`
on one line and statements joined by semicolons; newer ones follow PEP 8.
`material.py::simulate_material` is 127 lines in the dense style with the
newer code for sweeps and the live material written into it in the other.
The dense files are the hardest to review and to diff.

*Fix:* adopt a formatter (`ruff format`) once, in a commit of its own, so
`git blame` can skip it.

### 9. Few type annotations, and data passed as plain dicts

26 % of functions carry any annotation. The structures that cross module and
process boundaries are untyped dicts: the compute result (`out["program"]`,
`out["material_live"]`, `out["preview_tools"]`), a material result
(`{"label", "positions", "last_layer", "live"}`), a resolved tool
(`tool.get("diameter", 0)`), the wavefront `report`. A misspelt key is found
at run time, in the GUI.

*Fix:* dataclasses for the compute result, the material output and the
wavefront report first; they are created in one place each.

### 10. Function-local imports everywhere (371)

Most functions in `core/cam` import what they need inside the body. Some are
there to break import cycles (`planning` ↔ `cam_setup` ↔ `operation`), many
are habit. They hide a module's dependencies, defeat unused-import checks and
repeat the import machinery on hot paths (`HeightStock.height_at` imports
`tabs.top_along` on every call).

*Fix:* move imports to module level file by file; where that produces a
cycle, the cycle is the finding: `planning.py` re-exporting `Operation`,
`CAMSetup` and constants is the usual cause.

### 11. Constants modules hold code, shaders and schema builders

`rendering_constants.py` (308 lines) contains the GLSL shader sources and a
colour-ramp function; `libraries_constants.py` contains `_machine_schema`, a
114-line function; `cam_constants.py` holds 81 names for a dozen unrelated
subsystems (adaptive, surface, hybrid stock, preview tool, reference
geometry). The "constants live in `<directory>_constants.py`" rule has turned
these files into the place everything without a class goes.

*Fix:* shaders in `shaders.py`, schemas in `schemas.py`, and split
`cam_constants.py` by the module that uses each group.

### 12. 185 hand-tuned constants with thin provenance

`wavefront_constants.py` has 89 values, many tuned on four test shapes and one
model (Mini Yoda): `RELIEF_RETURN = .06`, `WALL_SCRAP_LENGTH = 5.`,
`SPIRAL_SHARE = .75`, `STEADY_STEPOVER = .4` (a length in mm that should scale
with the cutter, like the stepover ladder fixed in 0.2.86). The comment says
what each is, rarely what it was tuned on or what breaks if it moves.

*Fix:* give lengths as shares of the cutter or the limit where they are that
physically; record the evidence for each tuned value (the shape and the
figure) beside it; and keep the shape runs as a benchmark that prints the
table, so a change to a constant is judged on all of them.

### 13. Planar Pocket and model-limited Pocket are two generators with shared halves

After 0.2.93 one operation kind is served by `PocketGenerator` and
`SurfacePocketGenerator` (607 lines). Region building (overcut, material
boundary, stock to leave at the blank edge) is written twice with small
differences; the planar one schedules through `pass_scheduler`, the other has
its own `generate` loop (133 lines) with area ordering missing.

*Fix:* one region builder used by both; then the planar generator becomes the
case "the shadow is empty at every depth".

### 14. Long parameter lists that travel together

`surface_raster`, `surface_spiral` and `surface_contours` each take the same
twelve arguments (`region, surface, radius, spacing, floor, allowance, log,
floors, ceiling, simplifier, direction, stay_down`); `wavefront_paths` takes
14; `fdm_emit._emit_path` 14.

*Fix:* a small `Band` object for the Contour strategies (they then become
three methods of one class with `_cutter_track` and the edge pass shared);
the same for the FDM emitter's path state.

### 15. Tests reach into each other and into private names

18 test modules import helpers from other test modules (`surface_job` and
`MODEL_POCKET` from `test_cam_surface`, `job_for` from `test_pocket_bounds`),
so running or moving one file drags in another's imports and fixtures. Tests
also set fields on an `Operation` after construction (`op.kind = "contour"`),
skipping `__post_init__` validation, which is why the strategy clean-up in
0.2.93 needed a workaround in a helper.

*Fix:* move shared builders to `tests/conftest.py` or a `tests/helpers.py`,
and build operations through the constructor (`dataclasses.replace`).

### 16. Loading drops what it cannot read, quietly

Since 0.2.93 `CAMSetup.from_dict` leaves out operations whose kind or
strategy is unknown and ignores unknown fields; the only notice is a line in
the log. That was the agreed behaviour for the consolidation, but it is now
permanent: a setup written by a newer version, or a typo in a hand-edited
session, loses operations without a prompt, and the next save makes it final.

*Fix:* a schema version in the saved setup, a visible message when anything
is left out, and no overwrite of the stored session until the user changes
something.

### 17. The compute process hands the window 36 MB of pickled height fields

`LiveMaterial` checkpoints (up to 32 MB) cross the process boundary on every
slice, on top of the program, toolpath and material meshes. It measured fine
on one job; it scales with the stock area.

*Fix:* build the checkpoints lazily in the window (they are only needed when
the user scrubs backwards), or keep them at display resolution.

## Low priority

- **19 `except Exception`.** Most guard plugin loading and worker shutdown and
  are right. `main_window.py:1560-1578` swallows three in a row while reading
  a model's saved placement, support blocks and support settings, replacing
  each with a default without a word; `wavefront/app_paths.py:149` re-plans in
  process after any error from the worker pool, so a real planning error is
  only raised on the second, slower attempt. Narrow them and log what was caught.
- **Dataclass default that is wrong for its kind.** `Operation()` is a Profile
  named "Profile"; `Operation(kind="pocket")` is still named "Profile".
- **`Operation.strategy` is `""` for kinds without strategies** and silently
  reset there; a `None` would say "not applicable".
- **`tools/` has 25 scripts**, about half for the superseded generators
  (`hsm_*.py`, `compare_adaptive_peels.py`). They all still import, but none
  is run by a test. Keep the ones in use (`audit_linear_air`,
  `check_wavefront_session`, `generate_reference`, `check_sweep_stock`,
  `compare_yoda_stock`) and delete or archive the rest.
- **Session checks depend on one user's saved Qt settings and a network
  path** (`check_wavefront_session.py session`, the Mini Yoda STL on a
  network share). The only real-part regression evidence is not reproducible
  elsewhere. Commit a small real model and a session file under `examples/`.
- **`requirements.txt` duplicates `pyproject.toml`**; one of them will drift.
- **Version bump on every request** (AGENTS.md) produced commits whose only
  content is the version (0.2.92). Bumping per behaviour change would keep
  the history meaningful.
- **`PROGRESS.md` is a 284-line log of single paragraphs up to 2,000
  characters.** It is the only record of why most tuning decisions were made
  and is close to unreadable. A dated changelog with the evidence in a table
  would serve better.
- **Old screenshots.** About a dozen pictures in `docs/pictures/` show
  operation names and controls that no longer exist; captions say so, but the
  guides would be clearer with current captures.
- **Lines over 120 characters (171)**, a few over 200 in `cam_editor.py`
  tooltips and `planner.py` imports.
- **Docstrings.** 67 % of functions have none. The newer CAM modules are well
  documented (often better than typical); the GUI is not.

## What is in good shape

- **Tests exist and are meaningful**: 989 cases, including geometric checks
  (coverage of an area by the cutter, cutter clear of the model) rather than
  only snapshots; the reference documentation is generated and checked.
- **The planner/generator split** (`core/cam/operations` for geometry,
  `core/cam/planner` for sequencing, entries and feeds) is clear and held up
  through two operation consolidations with small diffs.
- **Qt-free core**: geometry and planning run in a spawned process and are
  testable without a display.
- **No `TODO` debt and no bare `except`.**
- **Honest limits in the docs**: each guide states what is not modelled.

## Suggested order

1. Checks first, because they make the rest safe: `ruff`, CI, the modal-dialog
   fixture and `faulthandler_timeout` (findings 4, 5).
2. Delete the superseded Adaptive code and unused tools (6), then stop using
   facades inside the package (7). Both shrink what the later steps touch.
3. Format once (8).
4. Split `clear_pocket` (2) and write down the material/engagement authority
   (3): these are where Adaptive work is currently being lost.
5. Carve the preview controller out of `MainWindow` (1), then the others.
6. The medium items as their areas are next changed.

## What this review did not do

No linter, type checker, coverage or complexity tool was run (none is
installed). Performance was not profiled. The FDM half was read far less
closely than the CAM half, which is where this year's work has been. The
counts above are syntactic: "unused import" and "not referenced" findings were
checked by name, not by execution.
