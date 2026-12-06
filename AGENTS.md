# Repository instructions

## Versioning

The operator uses `major.minor.build`. Increment the build component once
for each request that changes what the program does or what its guides say
it does, keeping `pyproject.toml` and `gcodeproducer/__init__.py` in sync. A
request that changes nothing a user could notice (a question answered, a
refactoring with identical output, notes) does not get a new number: the
number tells the operator which build they are running, and it should only
move when the build does. Change minor or major only when the operator
explicitly requests it. Regenerate documentation with
`python tools/generate_reference.py` after a version change.

## Architecture and validation

- Keep one class per Python file and subsystem tables/constants in the local
  `<directory>_constants.py`. Import a name from the module that defines it: there are no
  re-export modules except the plugin API (`stages/base/api.py`, `importers/base.py`)
  and package `__init__` files, each with `__all__`.
- Model placement, support, CAM setup/stock/tabs/references are model-owned;
  process presets must not change them.
- Keep expensive geometry/picking in the spawned compute process.
- Isolate `GCODEPRODUCER_LIBRARY` and `GCODEPRODUCER_SETTINGS` in tests/captures;
  never alter the operator's actual library or settings.
- Update relevant offline guides for user-visible changes. Before finishing run
  `python -m ruff check gcodeproducer tests tools`, `python -m ruff format --check
  gcodeproducer tests tools`, `python -m mypy`, the generated-reference check, the
  relevant pytest tests (below) and `git diff --check`.

## Testing each change

The full suite takes about 20 minutes. **Do not run it for an ordinary
change**: run the tests of the area touched, plus `tests/test_structure.py`
(seconds) whenever a module, class or constant was added or moved. Run the
full suite only when the operator asks, for a release, or for a change that
touches several areas at once (a rename across the package, a shared base
class); say in the reply which tests were run and which were not.

| Area changed | Run |
|---|---|
| FDM slicing and stages | `test_fdm_*.py`, `test_walls.py`, `test_support.py`, `test_adhesion.py`, `test_pipeline.py` |
| CAM operations and planner | `test_cam*.py` of that operation, `test_cutting_strategy.py`, `test_hsm_*.py`, `test_wavefront_entry.py`; then `python tools/check_example_part.py --check` |
| Material, stock, tabs | `test_cam_material.py`, `test_live_material.py`, `test_hybrid_stock.py`, `test_sweep_stock.py`, `test_cam_tabs.py`, `test_stock.py` |
| 4-axis | the tests in `test_rotary.py` named for it (`-k`): the whole file takes about 11 minutes |
| Laser | `test_laser.py`, `test_gui_laser.py` |
| G-code writing, simulation, Preview | `test_playback.py`, `test_preview_sweeps.py`, `test_gcode_template.py`, `test_limits.py` |
| GUI | the `test_gui_*.py` of the workflow, `test_gui.py` for the window in general, `test_history.py`, `test_ui_defaults.py` |
| Libraries, settings | `test_profiles.py`, `test_library_exchange.py`, `test_process.py`, `test_docs.py` |
| Documentation only | `python tools/generate_reference.py --check`, `test_docs.py` |

A refactoring that must not change output is shown not to by comparing the
whole program before and after (a hash of `program.to_text()` on a job the
change reaches), not by the suite alone.

## Adding code

These rules exist because the 0.2 series grew by addition: a second planner
beside the first, four ways of measuring one thing, a 750-line function, a
2,700-line window, and then a release spent taking it apart
(`docs/code-quality-assessment.md`). `tests/test_structure.py` enforces the
ones marked **(test)**; a change that needs a limit raised says why in the
commit and raises it in that test, on its own line.

**Before writing**

- Search first (`rg`): if something already measures, models or builds what
  you need, use it or extend it. There is one of each of these, and no second
  may be added: how a move cuts (`core/cam/cut_contact.py`); bands, hand and
  feed factor (`engagement_bands.py`, `planner/engagement_model.py`); the
  Pocket area (`operations/clearing_region.py`); what a Contour strategy is
  given (`surface_band.py`); which material model decides what
  (`docs/cam/material-state-and-leads.md`).
- A request about geometry that can be read two ways is asked about, not
  guessed ("parallel to the walls": of the area, or of the model?).

**Replacing is not adding**

- Code that replaces other code deletes it in the same change, with its
  tests, tools and documentation. Nothing superseded stays "for comparison".
- An experiment lives in `tools/` (or a branch) with its own tests, is named
  as one in its docstring, and is removed when it is decided either way. It
  is never imported by the package.
- No compatibility shims, aliases, re-export modules or migrations of saved
  data unless the operator asks for one. Old data that cannot be read is
  reported (`CAMSetup.left_out`), not converted.

**Shape of the code**

- A function is at most 200 lines **(test)**; over 100 is a reason to split
  now, not later. At most 14 parameters **(test)**: more means a dataclass
  for what belongs together. At most 4 nested functions **(test)**: more
  means a class.
- A module is at most 900 lines and a class at most 40 methods **(test)**. A
  window, editor or planner that needs more gets a second class with its own
  responsibility, built and owned by the first.
- One class per file; constants only in `<directory>_constants.py`, which
  hold nothing else **(test)**; imports at module level, from the module that
  defines the name **(ruff, test)**. An import cycle is fixed by moving what
  both sides need, not by importing inside a function.
- What crosses a boundary (between processes, between planner and window,
  out of a public function) is a dataclass, not a dict or a tuple of more
  than three things.
- `except Exception` only where anything at all may be raised and must not
  stop the program (plug-ins, the worker loop, the last-resort hook), with
  the reason on that line **(test)**. Everything else names what it catches
  and logs or reports it.
- Every public class and module-level function has a docstring saying what
  it gives or does, in the user's terms where there are any **(test)**.

**One way to do each thing** (from the code quality plan, `docs/code-quality-plan.md`)

- A kind of work (CAM 3D, 2Sided, 4D, Laser 3D, 4D) is asked of its
  `WorkMode` (`setup.mode`, `window.work_mode`, `cam_constants.WORK_MODES`),
  never by testing `laser`, `rotary` and `two_sided` together. A new kind of
  work is an entry there and the same four parts as the others
  (`operations/`, `motion`, `material`, `program`).
- A list the user sees (kinds, strategies, sides, lead modes, Color by) is
  one table in core, `(label, key)`, read by the GUI and checked by the
  planner (`work_offers`). The GUI keeps no copy of its own.
- Which rows of a pane show, are enabled, and what a new item starts with are
  tables (`OPERATION_ROWS`, `OPERATION_ENABLED`, `NEW_OPERATIONS`), not
  `setVisible` calls per kind.
- A chain of five or more `if/elif` arms on names is a table in the
  constants file naming methods (`STATE_COMMANDS`, `COLORINGS`,
  `WIDGET_KINDS`).
- Nothing is attached to an object by hand: what a layer is a pass of is
  `Layer.plan` (`LayerPlan`), what is known of each move is `Path.moves`
  (`PathMoves`). A field that always exists is read directly, never with
  `getattr(obj, "name", default)`.
- Settings that belong to one kind of work go in its group of an operation
  (`Operation.laser`, `Operation.four_axis`). Changing what is saved raises
  `SETUP_SCHEMA`; what an older form cannot give is reported
  (`CAMSetup.left_out`), not converted.
- A rule several kinds of work share is written once (`pass_rules`: does a
  move cut, where a pass lifts, which moves are joined; `MAX_MOVES`), each
  kind giving its own figures in one block of constants that says why they
  differ.
- Before adding a class, a parameter or a branch for one kind of work, look
  for the place the others do the same thing and extend that.

**Constants**

- A new constant states its unit and what it was set on (the shape or part,
  and the figure). A length in the wavefront planner is in the planner's own
  millimetres at `PLANNED_RADIUS`, so it is a share of the cutter. A change
  to one is judged on `python tools/benchmark_shapes.py`, not on one part.

**Evidence**

- A change in behaviour comes with a test that fails without it. A
  refactoring comes with evidence that output did not change: the tests of
  the area, the whole program compared before and after (see *Testing each
  change*), `python tools/check_example_part.py --check`, and for the
  planner the benchmark table.
- Shared test builders live in `tests/helpers.py`; a test module does not
  import from another **(test)**. A test that means to show a dialog
  replaces it with `monkeypatch`; any other dialog fails the test.
