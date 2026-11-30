"""Shared dialogs constants and declarative tables."""

from __future__ import annotations

_HINT = {
    "machine": "Build volume / work area, speeds & feeds, start / end G-code and which "
    "consumables are available on this machine.",
    "material": "Filament: temperatures, flow, cooling and retraction.",
    "nozzle": "Hot-end orifice: diameter, default line width and flow limits.",
    "tool": "Cutter: geometry, feeds & speeds and engagement limits.",
}
PROFILE_FILE_FILTER = "Profiles (*.json);;All files (*)"  # file dialogs of library import and export
