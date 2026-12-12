"""PrintLimits — the machine's and nozzle's limits on how fast an FDM print may go, and what they capped."""

from __future__ import annotations

import math


class PrintLimits:
    """Caps requested print and travel speeds by the machine's max speeds and the volumetric flow limit (the lower
    of the nozzle's and the machine's), and keeps what it capped for the log."""

    def __init__(self, job):
        fil = job.mat("filament_diameter", 1.75) or 1.75
        self.filament_area = math.pi * (fil / 2) ** 2
        self.max_print = job.m("max_print_speed", 0) or math.inf
        self.max_travel = job.m("max_travel_speed", 0) or math.inf
        self.max_travel_z = float(job.m("max_travel_speed_z"))
        if not math.isfinite(self.max_travel_z) or self.max_travel_z <= 0:
            raise ValueError("Max travel speed Z must be a positive, finite speed.")
        flow_limits = [v for v in (job.noz("max_flow", 0), job.m("max_flow", 0)) if v and v > 0]
        self.max_flow = min(flow_limits) if flow_limits else math.inf
        self.caps: dict = {}  # what was limited, for the log

    def travel(self, requested):
        """The travel speed (mm/s), capped by the machine's max travel speed."""
        if requested > self.max_travel:
            self.caps["travel"] = f"travel {requested:g} \u2192 {self.max_travel:g} mm/s (machine max travel speed)"
            return self.max_travel
        return requested

    def z_feed(self, travel):
        """The vertical feed in mm/min, additionally limited by the printer's Z axis."""
        return min(travel, self.max_travel_z) * 60.0

    def print_feed(self, feature, requested, epm):
        """Requested speed capped by the machine max speed and the volumetric flow limit (mm/min)."""
        caps, max_print, max_flow = self.caps, self.max_print, self.max_flow
        spd = requested
        if spd > max_print:
            caps.setdefault(feature, f"{feature} {requested:g} \u2192 {max_print:g} mm/s (machine max print speed)")
            spd = max_print
        if max_flow < math.inf and epm > 0:
            flow_cap = max_flow / (epm * self.filament_area)  # mm/s at which the bead needs max_flow mm3/s
            if spd > flow_cap:
                caps.setdefault(
                    feature + "/flow",
                    f"{feature} {spd:g} \u2192 {flow_cap:.1f} mm/s (max flow {max_flow:g} mm\u00b3/s)",
                )
                spd = flow_cap
        return spd * 60.0
