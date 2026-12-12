"""SliceResult — everything a finished slice hands from the compute process to the window."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SliceResult:
    """Picklable. ``program`` is None when no output stage ran; the rest is then empty.

    A big program crosses the process boundary with its ``lines`` taken out
    and sent ahead in chunks (see compute.worker_main); the receiving side
    puts them back before anyone sees the result.
    """

    program: Any  # GCodeProgram | None
    steps: list = field(default_factory=list)  # what each pipeline stage reported
    toolpath: Any = None  # Toolpath for the viewer
    filament_mm: float = 0.0
    warnings: list = field(default_factory=list)
    material_results: list = field(default_factory=list)  # MaterialOutput per CAM operation
    material_live: Any = None  # LiveMaterial: the material at the playback position
    preview_tools: Any = None  # tool and chuck solids per tool number
    tab_bounds: list = field(default_factory=list)  # holding tabs in the machine frame
    model_order: tuple[int, ...] = ()  # list numbers in print order (sequential FDM)
    clearance_error: str = ""  # sequential FDM: no program when the head cannot clear finished models
