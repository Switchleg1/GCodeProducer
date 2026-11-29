"""Compatibility exports. Implementation: gcodeproducer.core.plugins.discovery."""
from gcodeproducer.core.plugins.discovery import (
    _loaded,
    _errors,
    stages,
    importers,
    _scan,
    _load_package,
    plugin_dirs,
    _load_file,
    ensure_loaded,
    load_errors,
)
from gcodeproducer.core.plugins.registry import Registry

__all__ = [
    "Registry", "_errors", "_load_file", "_load_package", "_loaded", "_scan", "ensure_loaded", "importers",
    "load_errors", "plugin_dirs", "stages",
]
