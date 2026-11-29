"""ClearingReport — what clearing one pocket at one depth came to."""

from __future__ import annotations

from dataclasses import dataclass, field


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
