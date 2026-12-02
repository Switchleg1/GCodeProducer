"""Subsystem boundaries, compatibility exports and shared configuration sources."""

import ast
import re
import importlib
from pathlib import Path

import pytest

from gcodeproducer.core.libraries.defaults import builtin_profiles, builtin_processes
from gcodeproducer.core.libraries.schemas import schema
from tools.generate_reference import STAGES

ROOT = Path(__file__).resolve().parents[1] / "gcodeproducer"


def test_one_class_per_python_file():
    for path in ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
        assert len(classes) <= 1, (path, [node.name for node in classes])


def test_named_module_constants_live_in_local_constants_files():
    for path in ROOT.rglob("*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
                if isinstance(node, ast.AnnAssign)
                else []
            )
            names = [n.id for target in targets for n in ast.walk(target) if isinstance(n, ast.Name)]
            if any(name.lstrip("_").isupper() for name in names):
                assert path.name == path.parent.name + "_constants.py", (path, names)


def test_constants_modules_hold_only_constants():
    """Builders, helpers and GLSL sources live in modules (or files) of their own."""
    offenders = []
    for path in ROOT.rglob("*_constants.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                offenders.append(f"{path.relative_to(ROOT)}: {node.name}")
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                if isinstance(node.value.value, str) and "#version" in node.value.value:
                    offenders.append(f"{path.relative_to(ROOT)}: shader source {node.targets[0].id}")
    assert not offenders, offenders


def test_shader_sources_load_with_their_includes():
    from gcodeproducer.gui.rendering.shader_source import shader

    names = sorted(p.stem for p in (ROOT / "gui" / "rendering" / "shaders").glob("*.glsl"))
    assert "seg_vs" in names and "clip" in names
    for name in names:
        source = shader(name)
        assert "#include" not in source
        assert name == "clip" or "#version 330 core" in source
    assert "bool clipped(vec3 w)" in shader("tube_fs")


def test_schema_names_and_defaults_are_consistent():
    lists = [
        schema(kind, workflow)
        for kind, workflow in (
            ("machine", "fdm"),
            ("machine", "cam"),
            ("material", "fdm"),
            ("nozzle", "fdm"),
            ("tool", "cam"),
        )
    ]
    lists += [stage.parameters() for stage in STAGES]
    for params in lists:
        assert len({p.name for p in params}) == len(params)
        for param in params:
            assert param.coerce(param.default) == param.default, param.name


def test_stage_parameters_use_local_configuration_tables():
    for stage in STAGES:
        workflow = stage.workflows[0]
        table = importlib.import_module(f"gcodeproducer.stages.{workflow}.{workflow}_constants")
        assert stage.params is getattr(table, stage.__name__.upper() + "_PARAMS")


def test_builtin_tables_create_independent_profiles_and_processes():
    first = builtin_profiles()
    original = first[0].values["bed_x"]
    first[0].values["bed_x"] = -1
    assert builtin_profiles()[0].values["bed_x"] == original
    processes = builtin_processes()
    processes[0].pipeline["steps"][0]["params"]["layer_height"] = 99
    assert builtin_processes()[0].pipeline["steps"][0]["params"]["layer_height"] == 0.2
    for profile in builtin_profiles():
        profile.resolved()


def test_package_exports_resolve_and_no_re_export_modules_remain():
    routes = {
        "core.cam": ("Reference", "core.cam.reference"),
        "core.geometry": ("Mesh", "core.geometry.mesh"),
        "core.gcode": ("GCodeProgram", "core.gcode.program"),
        "core.pipeline": ("Step", "core.pipeline.step"),
    }
    for package, (name, new) in routes.items():
        assert getattr(importlib.import_module("gcodeproducer." + package), name) is getattr(
            importlib.import_module("gcodeproducer." + new), name
        )
    # The plugin API is the one place names are re-exported from a module, and it says which.
    for public in (
        "gcodeproducer.stages.base",
        "gcodeproducer.stages.base.api",
        "gcodeproducer.importers.base",
        "gcodeproducer.gui.app",
    ):
        api = importlib.import_module(public)
        assert api.__all__ and all(hasattr(api, name) for name in api.__all__)
    # No other module consists only of imports: a name has one home.
    allowed = {"stages/base/api.py", "importers/base.py"}
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT).as_posix()
        if path.name in ("__init__.py", "__main__.py") or relative in allowed:
            continue
        body = [
            node
            for node in ast.parse(path.read_text(encoding="utf-8")).body
            if not (isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant))
        ]
        only_imports = body and all(
            isinstance(node, (ast.Import, ast.ImportFrom))
            or (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "__all__")
            for node in body
        )
        assert not only_imports, f"{relative} only re-exports names; import them from where they are defined"


def test_recursive_builtin_discovery_registers_each_implementation_once(monkeypatch):
    from gcodeproducer.core.plugins import discovery
    from gcodeproducer.core.plugins.registry import Registry

    monkeypatch.setattr(discovery, "stages", Registry("stage"))
    monkeypatch.setattr(discovery, "importers", Registry("importer"))
    monkeypatch.setattr(discovery, "_loaded", False)
    monkeypatch.setattr(discovery, "_errors", [])
    monkeypatch.setattr(discovery, "plugin_dirs", lambda: [])
    discovery.ensure_loaded()
    assert not discovery.load_errors()
    assert len(discovery.stages.all()) == len(STAGES)
    for stage in STAGES:
        assert discovery.stages.get(stage.id) is stage
        assert stage.__module__.startswith("gcodeproducer.stages." + stage.workflows[0] + ".")
    assert discovery.importers.get("stl").__module__ == "gcodeproducer.importers.stl_importer"


@pytest.mark.parametrize("value, expected", [("false", False), ("true", True), (None, True)])
def test_settings_boolean_loading_uses_parameter_conversion(value, expected):
    from gcodeproducer.core.settings.preferences import validated

    prefs = validated({"skip_air_cuts": value, "messages": {"cam_warnings": value}})
    assert prefs["skip_air_cuts"] is expected
    assert prefs["messages"]["cam_warnings"] is expected


def test_settings_choices_share_coercion_and_recover_invalid_values():
    from gcodeproducer.core.settings.preferences import validated
    from gcodeproducer.core.settings.settings_constants import DEFAULTS

    assert validated({"default_area_order": "DEPTH"})["default_area_order"] == "depth"
    assert validated({"default_area_order": None})["default_area_order"] == DEFAULTS["default_area_order"]
    assert validated({"default_area_order": "unknown"})["default_area_order"] == DEFAULTS["default_area_order"]


def test_tests_share_builders_through_helpers_not_each_other():
    tests = Path(__file__).resolve().parent
    offenders = []
    for path in tests.glob("test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module:
                name = node.module.removeprefix("tests.")
                if name.startswith("test_") or name == "conftest":
                    offenders.append(f"{path.name}: from {node.module}")
    assert not offenders, offenders


def test_an_unreadable_library_file_is_skipped_and_named(tmp_path):
    from gcodeproducer.core.libraries.library_set import LibrarySet

    libset = LibrarySet(tmp_path / "lib").load()
    libset.save()
    assert libset.unreadable() == []
    folder = next(lib.directory for lib in libset.libraries.values() if lib.directory)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "broken.json").write_text("{ not json", encoding="utf-8")
    again = LibrarySet(tmp_path / "lib").load()
    ((file, error),) = again.unreadable()
    assert file.endswith("broken.json") and "JSONDecodeError" in error


def test_public_classes_and_module_functions_have_docstrings():
    missing = []
    for path in ROOT.rglob("*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and not node.name.startswith("_"):
                if ast.get_docstring(node) is None:
                    missing.append(f"{path.relative_to(ROOT)}: {node.name}")
    assert not missing, missing


# Size limits of AGENTS.md ("Adding code"). The exceptions are what stood when the limits were set; nothing may be
# added to them without saying why.
MAX_FUNCTION_LINES = 200
MAX_MODULE_LINES = 900
MAX_CLASS_METHODS = 40
MAX_PARAMETERS = 14
MAX_NESTED_FUNCTIONS = 4
MANY_PARAMETERS = {  # the planner's options, passed through one call
    ("core/cam/wavefront/planner.py", "clear_pocket"),
    ("core/cam/wavefront/pocket_clearing.py", "__init__"),
}
BROAD_EXCEPT = {  # where anything may be raised and must not stop the program
    "core/plugins/discovery.py": 2,
    "core/runtime/compute.py": 1,
    "gui/application/app.py": 1,
    "gui/application/plate_models.py": 1,
    "gui/rendering/gcode_viewer.py": 1,
    "gui/rendering/model_viewer.py": 1,
}


def test_size_limits_hold():
    over = []
    for path in ROOT.rglob("*.py"):
        name = path.relative_to(ROOT).as_posix()
        source = path.read_text(encoding="utf-8")
        if source.count("\n") + 1 > MAX_MODULE_LINES:
            over.append(f"{name}: {source.count(chr(10)) + 1} lines")
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ClassDef):
                methods = sum(isinstance(m, ast.FunctionDef) for m in node.body)
                if methods > MAX_CLASS_METHODS:
                    over.append(f"{name}: class {node.name} has {methods} methods")
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                lines = node.end_lineno - node.lineno + 1
                if lines > MAX_FUNCTION_LINES:
                    over.append(f"{name}: {node.name} is {lines} lines")
                a = node.args
                count = len(a.args) + len(a.kwonlyargs) + len(a.posonlyargs)
                if count > MAX_PARAMETERS and (name, node.name) not in MANY_PARAMETERS:
                    over.append(f"{name}: {node.name} takes {count} parameters")
                nested = sum(isinstance(m, ast.FunctionDef) for m in ast.walk(node)) - 1
                if nested > MAX_NESTED_FUNCTIONS:
                    over.append(f"{name}: {node.name} holds {nested} nested functions")
    assert not over, over


def test_broad_except_only_where_listed_and_with_its_reason():
    found, bare = {}, []
    for path in ROOT.rglob("*.py"):
        name = path.relative_to(ROOT).as_posix()
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if text.startswith("except:") or text.startswith("except BaseException"):
                bare.append(name)
            if text.startswith("except Exception"):
                found[name] = found.get(name, 0) + 1
    assert not bare, bare
    assert found == BROAD_EXCEPT, found


def test_number_boxes_take_a_unit_not_raw_prefix_or_suffix():
    """A number box's unit goes in through ``unit=`` / ``set_unit``; what it is goes in a label beside it."""
    offenders = []
    for path in (ROOT / "gui").rglob("*.py"):
        if path.parent.name == "controls":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if (
                "setSuffix(" in line
                or "setPrefix(" in line
                or ("Box(" in line and ("suffix=" in line or "prefix=" in line))
                or re.search(r'(addRow|setText)\("[^"]*\((mm|mm/min|mm/s|%|°|rpm|°C|deg/min)\)"', line)
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()}")
    assert not offenders, offenders
