"""LaserBeam — the beam of a laser machine: how wide it is at a depth, and what its power is written as."""

from __future__ import annotations

import math

from gcodeproducer.core.libraries.profile import Profile

from gcodeproducer.core.laser.laser_constants import LASER_TOOL_ID


class LaserBeam:
    """A laser machine's beam (from its machine profile).

    With a Z axis the head follows the depth of each pass, so the beam stays in
    focus and as wide as its diameter at focus. Without one (work area Z 0) the
    focus stays on the top of the material, and at the depth of a pass the beam
    is wider by its focal angle.
    """

    def __init__(self, machine):
        self.spot = max(float(machine.get("laser_diameter", 0.2)), 1e-3)  # mm at focus
        self.angle = min(max(float(machine.get("laser_focal_angle", 0.0)), 0.0), 170.0)  # degrees, the full cone
        self.has_z = float(machine.get("work_z", 0.0) or 0.0) > 0
        self.full = max(float(machine.get("laser_max_power", 1000.0)), 1.0)  # S at 100 %
        self.on = str(machine.get("laser_on", "M4") or "M4").strip()
        self.off = str(machine.get("laser_off", "M5") or "M5").strip()
        self.air = bool(machine.get("air_assist", True))
        self.air_on = str(machine.get("air_on", "M8") or "").strip()
        self.air_off = str(machine.get("air_off", "M9") or "").strip()

    def diameter(self, depth):
        """How wide the beam is ``depth`` mm below the top of the material."""
        if self.has_z:
            return self.spot
        return self.spot + 2 * max(float(depth), 0.0) * math.tan(math.radians(self.angle / 2))

    def tool(self, depth=0.0):
        """The beam as the tool the planner offsets paths by: a tool profile as wide as the beam at ``depth``."""
        values = {"type": "endmill", "diameter": self.diameter(depth), "tool_number": 1}
        return Profile("tool", "Laser beam", values, id=LASER_TOOL_ID)

    def power(self, percent, share=1.0):
        """The S word of ``percent`` of full power (times ``share``, 0 to 1), a whole number."""
        return int(round(self.full * min(max(float(percent), 0.0), 100.0) / 100.0 * min(max(float(share), 0.0), 1.0)))
