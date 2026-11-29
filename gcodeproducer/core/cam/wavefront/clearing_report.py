"""ClearingReport — what clearing one pocket at one depth came to."""

from __future__ import annotations

from dataclasses import dataclass, field, fields


@dataclass
class ClearingReport:
    """Figures of one :func:`clear_pocket` run. Areas in mm², lengths in mm, angles in degrees.

    ``stop`` is why the planner finished: ``front_exhausted`` (nothing left
    it can reach), ``blocked`` (stock left that no legal cut reaches) or
    ``time_budget``. The nested records (``islands``, ``corners``, ``rest``,
    ``wall_profile``, ``entries``, ``machine_time``) are plain dicts as the
    phases that fill them write them.
    """

    stop: str
    placement: str
    wall_pull_back: bool
    lobes: list
    islands: list
    front_passes: int
    front_arcs: int
    wall_profile: dict | None
    corners: dict
    rest: dict
    stuck_spots: list
    reachable_stock_before_profile_mm2: float
    reachable_mm2: float
    reachable_residual_mm2: float
    cleared_fraction: float | None
    peak_contact_deg: float | None
    mean_contact_deg: float | None
    mean_contact_while_cutting_deg: float | None
    share_of_cut_feed_in_contact: float | None
    cut_feed_mm: float
    link_feed_mm: float
    spiral_feed_mm: float
    stay_down_links: int
    retract_rapids: int
    retract_reasons: dict
    arcs_at_0_2_mm_or_less: int
    front_stepover_histogram: dict
    seconds: float
    entries: list = field(default_factory=list)
    wall_crescents_mm2: float = 0.0
    wall_scraps_left: int = 0
    top_mm: float = 0.0
    depth_mm: float = 0.0
    machine_time: dict = field(default_factory=dict)
    reused_from_mm: float | None = None  # the depth this one repeats (clear_depths), if any

    def resized(self, factor):
        """This report for the same plan ``factor`` times the size: lengths and areas follow, by their names.

        A name ending ``_mm`` is a length (or points) and ``_mm2`` an area, at
        any depth of the nested records; the helices and stuck spots are
        points. ``machine_time`` is left for the caller to work out again
        from the resized strokes.
        """

        def resize(name, value):
            if isinstance(value, dict):
                return {key: resize(key, item) for key, item in value.items()}
            if isinstance(value, (list, tuple)):
                return type(value)(resize(name, item) for item in value)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                return value
            if name.endswith("_mm2"):
                return value * factor * factor
            return value * factor if name.endswith("_mm") or name in ("helix_xyz", "stuck_spots") else value

        values = {f.name: resize(f.name, getattr(self, f.name)) for f in fields(self) if f.name != "machine_time"}
        values["front_stepover_histogram"] = {
            f"{float(step) * factor:g}": count for step, count in self.front_stepover_histogram.items()
        }
        return type(self)(**values, machine_time=self.machine_time)
