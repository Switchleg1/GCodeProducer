"""Operation — cam subsystem."""

from __future__ import annotations
from dataclasses import dataclass, field
from gcodeproducer.core.cam.reference import Reference
from gcodeproducer.core.cam.depth import Depth
from gcodeproducer.core.cam.cam_constants import (
    KIND_LABELS,
    KINDS,
    LEAD_MODE_KEYS,
    PROFILE_SIDES,
    RAMP_ANGLE,
    STRATEGIES,
)


@dataclass
class Operation:
    """One machining operation of a tool change: its kind, the geometry picked for it, depths, and every cutting
    setting.
    """

    name: str = ""  # empty: named after its kind (Pocket, Profile, Drill, Contour)
    kind: str = "profile"
    geometry: list[Reference] = field(default_factory=list)
    start: Depth = field(default_factory=Depth)
    end: Depth = field(default_factory=lambda: Depth("bottom"))
    stepdown: float = 1.0
    stepover: float = 40.0  # % of the cutter diameter; Adaptive: the most of its width a cut may engage
    side: str = "outside"  # Profile: outside / inside / middle (on the edge itself)
    stock: float = 0.0
    enabled: bool = True
    strategy: str | None = None  # one of STRATEGIES[kind]; unset: the kind's first. None for kinds without any
    cut_direction: str = "machine"  # inherit machine default, climb/conventional/meander
    stay_down: bool = True  # pocket contours: region-validated same-depth feed links
    stay_down_lines: bool = False  # Contour cut one way: come back along the line just cut instead of lifting
    low_engagement_feed: float = 0.0  # percent of tool feed; 0 = inherit tool defaults
    standard_engagement_feed: float = 0.0
    high_engagement_feed: float = 0.0
    slotting_feed: float = 0.0
    lead_in_feed_modifier: float = 0.0  # percent of tool feed; 0 = the tool's lead-in feed
    plunge_feed_modifier: float = 0.0  # percent of tool feed; 0 = the machine's plunge feed modifier
    auto_stepdown: bool = False  # new GUI operations use per-material axial defaults
    unlock_rpm: bool = False
    rpm: float = 18000.0
    unlock_feed: bool = False
    feed: float = 800.0
    unlock_lead_feed: bool = False
    lead_feed: float = 300.0
    unlock_plunge_feed: bool = False
    plunge_feed: float = 150.0
    lead_in: str = "every"  # every entry / first entry of each layer / none (LEAD_MODES)
    lead_out: str = "every"  # every exit / last exit of each layer / none
    lead_length: float = 0.0  # 0 = auto: lengthens as needed to respect lead_angle
    overcut: float = 0.0  # Pocket: grow the removal region into void material
    material_limit: float = 0.0  # cutter edge vs blank edge: 0 touch, <0 leave material, >0 pass beyond
    area_order: str = "area"  # area: each area to full depth; depth: all areas at each depth
    limit_by_model: bool = False  # Pocket: stop at the model (each depth clears only what stands free of it)
    follow_surface: bool = False  # model-limited Pocket: each depth rides up the model to the depth above
    # Laser work (core.laser): Depth of cut is ``stepdown``; these are its other settings.
    laser_power: float = 50.0  # percent of the machine's full power
    laser_feed: float = 1000.0  # mm/min
    laser_passes: int = 1  # how many passes, each a depth of cut deeper (Contour: the most; 0 = as the model needs)
    laser_line_distance: float = 0.1  # mm between neighbouring lines (Pocket, Contour)
    laser_air: bool = True  # air assist on for this operation
    laser_model_only: bool = False  # Contour: the beam is off where no model is under it (else: full power there)
    index_to_face: bool = True  # 4-axis Pocket: hold the stock turned so the picked face faces up
    index_angle: float = 0.0  # degrees: 4-axis Pocket, the angle to hold the stock at otherwise
    edges_first: bool = True  # 4-axis Contour: outer passes in lines along the axis where turning is mostly air
    reach_sides: bool = False  # 4-axis Contour: passes with the cutter to the side where those square on left stock
    reach_max: float = 10.0  # mm: how far to the side of the turning axis they may go
    height_references: list[Reference] = field(default_factory=list)  # picked but excluded from machining

    lead_angle: float = RAMP_ANGLE  # maximum lead-in descent, in degrees
    lead_out_angle: float = RAMP_ANGLE  # lead-out climb along the cleared path, in degrees (0 = level)
    lead_in_arc: bool = False  # lead in by an arc tangent to the path where the drop fits one (else a ramp)
    lead_out_arc: bool = True  # lead out by an arc off the path where there is room (else a ramp)

    @staticmethod
    def lead_mode(value):
        """'every', 'layer' or 'none'; saved booleans (older files) read as every / none."""
        if isinstance(value, str) and value in LEAD_MODE_KEYS:
            return value
        return "every" if value is True or (value and not isinstance(value, str)) else "none"

    def __post_init__(self):
        self.lead_in, self.lead_out = self.lead_mode(self.lead_in), self.lead_mode(self.lead_out)
        if self.kind not in KINDS:
            raise ValueError(f"Unsupported CAM operation kind: {self.kind!r}")
        if self.kind == "profile" and self.side not in PROFILE_SIDES:
            raise ValueError(f"Unsupported profile side {self.side!r}")
        if not self.name:
            self.name = KIND_LABELS[self.kind]
        choices = STRATEGIES.get(self.kind, ())
        if not choices:
            self.strategy = None
        elif not self.strategy:
            self.strategy = choices[0]
        elif self.strategy not in choices:
            raise ValueError(f"Unsupported cutting strategy {self.strategy!r} for a {self.kind} operation")

    @property
    def surface_limited(self) -> bool:
        """Whether the model's surface bounds the cut: always for Contour, for Pocket when it is switched on."""
        return self.kind == "contour" or (self.kind == "pocket" and self.limit_by_model)
