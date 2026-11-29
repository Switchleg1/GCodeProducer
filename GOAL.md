# Code quality: work through the 0.2.96 assessment

Source: [docs/code-quality-assessment.md](docs/code-quality-assessment.md).
Every item below is to be fixed. Behaviour must not change unless an item
says so; the test suite and the Mini Yoda replay (2,356.2 s (2,354.8 s before item 3), 10 layers,
complete) are the guard. Tick an item only when it is done and verified.
**When every item is ticked, delete this file.**

Rules while working: one commit per item or coherent part; full suite before
each commit that touches code paths; no function over 200 lines anywhere in
`gcodeproducer/` at the end; do not qualify output for a physical machine.

## High

- [x] **1. Break up `MainWindow`.** Separate GUI classes (one per file) owned
  by the window: preview / playback / material display; slicing and results;
  sessions and saved state; CAM picking; model list and placement; support
  blocks. `MainWindow` keeps construction and wiring. Target: under 800
  lines, no method over 100.
- [x] **2. Split `clear_pocket`.** A class holding the clearing state with the
  phases as methods (islands, wave, restarts, corners, wall profile, rest);
  `wave` split into choosing, shaping, cutting and advancing. No function
  over 200 lines; also `cam_editor.__init__` (300) and `_build_docks` (237).
- [x] **3. One engagement measurement.** A single module that answers
  "how wide / what angle is this move cutting against this stock", used by
  the Adaptive fronts, the wall pass after an Adaptive depth, the feed
  planner and `tools/audit_linear_air.py`. Document which material model is
  authoritative for planning, for safety vetoes and for display.
- [x] **4. Automated checks.** `ruff` lint and format configuration, a CI
  workflow (Windows, lint + tests), coverage configuration, `mypy` on the
  typed parts. Development dependencies in `pyproject.toml`.
- [x] **5. GUI tests cannot hang.** Autouse fixture that makes any modal
  dialog raise; `faulthandler_timeout` so a hang reports where it is.
- [x] **6. Superseded Adaptive code.** Keep what live code uses (moved under
  `wavefront/`), delete the rest with its tools and tests; decide the XYZ
  prototype (keep outside the package, or delete).

## Medium

- [x] **7. Re-export modules.** The package stops importing through them;
  those kept get `__all__`; those only tests use are deleted and the tests
  repointed. Update AGENTS.md's rule to say for whom facades are kept.
- [x] **8. One code style.** Format the whole package once, in its own commit.
- [x] **9. Types for data that crosses boundaries.** Dataclasses for the
  compute result, a material output and the wavefront report.
- [x] **10. Function-local imports.** Move to module level; fix the cycles
  that this exposes.
- [x] **11. Constants modules hold only constants.** Shaders, schema builders
  and helper functions move out; `cam_constants.py` split by user.
- [x] **12. Tuning constants.** Lengths that are physically shares of the
  cutter or limit become shares; evidence recorded beside tuned values; a
  benchmark tool prints the shape table.
- [x] **13. One Pocket region builder** shared by the planar and the
  model-limited generator.
- [x] **14. Contour strategies share one band object** instead of twelve
  arguments each.
- [x] **15. Test helpers** live in `tests/helpers.py` / `conftest.py`; tests
  build operations through the constructor.
- [x] **16. Loading says what it dropped.** Schema version in the saved
  setup, a visible message, and the stored session is not overwritten until
  the user changes something.
- [x] **17. Live material checkpoints** are not pickled across the process
  boundary.

## Low

- [ ] **L1.** Narrow the over-broad `except Exception` blocks and log.
- [ ] **L2.** `Operation` default name follows its kind; strategy is `None`
  for kinds without one.
- [x] **L3.** `tools/`: keep the scripts in use, delete the rest.
- [ ] **L4.** A reproducible real-part check under `examples/` (model +
  session), not one user's settings and a network path.
- [ ] **L5.** `requirements.txt` no longer duplicates `pyproject.toml`.
- [ ] **L6.** AGENTS.md: version bump per behaviour change, not per request.
- [ ] **L7.** `PROGRESS.md` becomes a readable changelog.
- [ ] **L8.** Screenshots that show removed controls are replaced or dropped.
- [x] **L9.** No line over 120 characters.
- [ ] **L10.** Docstrings on public functions and classes that lack them.

## Order

4 and 5 first (they make the rest safe), then 6, L3, 7, 8, 10, 11, then 2,
3, 13, 14, then 1, then the remaining medium and low items.
