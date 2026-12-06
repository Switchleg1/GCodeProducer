"""LayerWriting — what writing each layer of an FDM print needs, worked out once for the whole print."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LayerWriting:
    """The settings FDMEmit writes every layer with (FDMEmit._write_layer)."""

    params: dict  # the stage's resolved parameters
    limits: object  # PrintLimits
    plan_cfg: dict  # the travel planning settings (emit_plan)
    bridge: dict  # the material's resolved values (bridge speed, flow and cooling)
    bridge_speed: float  # mm/s
    bridge_pwm: int  # fan PWM on bridges
    travel_f: float  # travel feed, mm/min
    detour: float  # mm a travel may go round to stay over the part
    retraction: tuple  # (length, speed, z hop)
    heights: tuple  # (first layer height, layer height)
    filament: tuple  # (diameter, flow share)
