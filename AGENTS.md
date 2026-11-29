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
  relevant pytest tests and `git diff --check`. Reserve the full suite for broad
  changes, release checks, or explicit requests.
- Constants modules hold only constants; a function over 200 lines is split;
  shared test builders live in `tests/helpers.py` (`tests/test_structure.py`
  enforces the first and the last).
- A change to a wavefront planner constant is judged on `python
  tools/benchmark_shapes.py`, not on one part.
