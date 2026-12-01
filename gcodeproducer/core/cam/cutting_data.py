"""CuttingData — cam subsystem."""

from __future__ import annotations
from dataclasses import dataclass
from gcodeproducer.core.cam.cam_constants import MATERIALS


@dataclass
class CuttingData:
    """The spindle speed, feeds and depth of cut resolved for one operation, with where each value came from."""

    rpm: float
    feed: float
    lead_feed: float
    stepdown: float
    material: str
    depth_source: str = ""
    requested_stepdown: float = 0.0
    plunge_feed: float = 0.0  # 0: same as the lead-in feed (older saved data)
    requested_rpm: float = 0.0  # before the machine/tool spindle ceilings
    rpm_limit_source: str = ""  # which ceiling capped it
    requested_feed: float = 0.0  # the cut feed before the machine's Max feed limited it
    feed_limit_source: str = ""  # what limited it, and what was done about the spindle speed

    @property
    def plunge(self):
        return self.plunge_feed or self.lead_feed

    def summary(self):
        label = next((m[1] for m in MATERIALS if m[0] == self.material), self.material)
        source = f" • {self.depth_source}" if self.depth_source else ""
        cap = f" (capped from {self.requested_stepdown:.3f})" if self.requested_stepdown > self.stepdown + 1e-9 else ""
        limited = (
            f" (limited from {self.requested_feed:.0f} by the {self.feed_limit_source})"
            if self.feed_limit_source
            else ""
        )
        return (
            f"{label}{source} • {self.rpm:.0f} rpm • requested cut {self.feed:g}{limited} • "
            f"lead-in {self.lead_feed:g} • "
            f"plunge {self.plunge:g} mm/min "
            f"• depth/pass {self.stepdown:.3f} mm{cap}"
        )
