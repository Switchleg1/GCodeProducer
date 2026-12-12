"""Job — jobs subsystem."""

from __future__ import annotations
from dataclasses import dataclass, field
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.libraries.profile import Profile


@dataclass
class Job:
    """Everything one slice works on and produces: machine, consumables, mesh and placement, the layers, the program,
    warnings.
    """

    workflow: str
    machine: Profile
    material: Profile | None = None
    nozzle: Profile | None = None
    tools: list = field(default_factory=list)  # CAM: list[Profile]
    mesh: object = None  # imported geometry
    placement: object = None  # core.placement.Placement (None = default)
    support_blocks: list = field(default_factory=list)  # core.support.SupportBlock (manual support)
    support: object = None  # core.support.ModelSupport (None = no support)
    infill_modifiers: list = field(default_factory=list)  # core.fdm.InfillModifier of every model, bed coordinates
    cam_setup: object = None  # core.cam.CAMSetup (None = legacy CLI profile)
    model_path: str | None = None
    settings: dict = field(default_factory=dict)  # resolved per-job overrides
    preferences: dict = field(default_factory=dict)  # global application preferences (core.app_settings)
    layers: list = field(default_factory=list)  # list[Layer]
    material_results: list = field(default_factory=list)  # operation output surfaces from progressive stock simulation
    material_live: object = None  # core.cam.live_material.LiveMaterial: material at any program line
    holder_lines: list = field(default_factory=list)  # CAM: program lines where shank, chuck or spindle met material
    warnings: list = field(default_factory=list)  # advisory CAM stock safety findings
    program: object = None  # GCodeProgram once emitted
    plate_models: list = field(default_factory=list)  # independently placed source instances
    placed_models: list = field(default_factory=list)  # matching meshes in build coordinates

    def __post_init__(self):
        self.workflow = wf.normalize(self.workflow)

    # ---- convenience accessors (machine speeds live on the machine profile)
    def m(self, key, default=None):
        return self.machine.get(key, default)

    def mat(self, key, default=None):
        return self.material.get(key, default) if self.material else default

    def noz(self, key, default=None):
        return self.nozzle.get(key, default) if self.nozzle else default

    @property
    def line_width(self) -> float:
        lw = self.noz("line_width", 0.0) or 0.0
        if lw > 0:
            return lw
        d = self.noz("diameter", 0.4) or 0.4
        return round(d * 1.1, 3)

    @property
    def layer_height(self) -> float:
        h = self.settings.get("layer_height")
        if h:
            return float(h)
        d = self.noz("diameter", 0.4) or 0.4
        return round(d * 0.5, 3)
