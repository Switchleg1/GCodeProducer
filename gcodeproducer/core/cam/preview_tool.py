"""The cutter and the spindle chuck as solids for the Preview (display only, no checks are made with them)."""

from __future__ import annotations
import math

import numpy as np

from .cam_constants import PREVIEW_TOOL_SEGMENTS, PREVIEW_BALL_RINGS
from gcodeproducer.core.cam.cam_constants import V_ANGLE_TOOLS


def revolve(outline, segments=PREVIEW_TOOL_SEGMENTS):
    """Triangles (N, 3, 3) of the solid made by turning ``outline`` about Z.

    outline: (radius, height) points from the bottom up. Where it starts or
    ends off the axis the solid is closed with a flat disc.
    """
    outline = [(max(0.0, float(r)), float(z)) for r, z in outline]
    if outline[0][0] > 0:
        outline.insert(0, (0.0, outline[0][1]))
    if outline[-1][0] > 0:
        outline.append((0.0, outline[-1][1]))
    angle = np.linspace(0, 2 * math.pi, segments + 1)
    cos, sin = np.cos(angle), np.sin(angle)
    triangles = []
    for (r0, z0), (r1, z1) in zip(outline, outline[1:]):
        if r0 == r1 == 0:
            continue
        lower = np.column_stack((r0 * cos, r0 * sin, np.full(segments + 1, z0)))
        upper = np.column_stack((r1 * cos, r1 * sin, np.full(segments + 1, z1)))
        if r0 > 0:
            triangles.append(np.stack((lower[:-1], lower[1:], upper[1:]), axis=1))
        if r1 > 0:
            triangles.append(np.stack((lower[:-1], upper[1:], upper[:-1]), axis=1))
    return np.concatenate(triangles).astype(np.float32) if triangles else np.zeros((0, 3, 3), np.float32)


def tip_outline(tool):
    """(radius, height) of the cutting end from the tip up to where it reaches the full radius."""
    radius = float(tool.get("diameter", 0) or 0) / 2
    kind = tool.get("type", "endmill")
    if kind == "ballnose" and radius > 0:
        steps = np.linspace(0, math.pi / 2, PREVIEW_BALL_RINGS + 1)
        return [(radius * math.sin(t), radius * (1 - math.cos(t))) for t in steps]
    angle = float(tool.get("vangle", 0) or 0)
    if kind in V_ANGLE_TOOLS and 0 < angle < 180:
        return [(0.0, 0.0), (radius, radius / math.tan(math.radians(angle / 2)))]
    return [(radius, 0.0)]


def tool_solids(tool, chuck=None):
    """{'flute' | 'stickout' | 'chuck': triangles} with the tip at the origin and the tool along +Z.

    flute: the cutting end, the tool's Flute length tall. stickout: the rest
    of the tool up to its Stickout length (the chuck's face); left out where
    no stickout is entered. chuck: a cylinder of the machine's Chuck diameter
    standing on that face, Chuck stickout tall (as tall as it is wide where
    that is not entered); left out without a chuck diameter or a stickout.
    Nothing is invented for a dimension that is not entered.
    """
    radius = float(tool.get("diameter", 0) or 0) / 2
    if radius <= 0:
        return {}
    flute = max(0.0, float(tool.get("length", 0) or 0))
    stickout = max(0.0, float(tool.get("stickout", 0) or 0))
    tip = tip_outline(tool)
    top = max(flute, tip[-1][1])  # where the flutes end; at least the shaped end itself
    if stickout > tip[-1][1]:
        top = min(top, stickout)  # never drawn past the chuck's face
    solids = {"flute": revolve([*tip, (radius, top)] if top > tip[-1][1] + 1e-9 else tip)}
    if stickout > top + 1e-9:
        solids["stickout"] = revolve([(radius, top), (radius, stickout)])
    if chuck and stickout > 0 and float(chuck[0] or 0) > 0:
        wide = float(chuck[0]) / 2
        tall = float(chuck[1] or 0) or 2 * wide
        solids["chuck"] = revolve([(wide, stickout), (wide, stickout + tall)])
    return solids


def preview_tools(job):
    """What the Preview needs to draw the tool at any line: {'layers', 'numbers', 'fallback', 'chuck'}."""
    tools = list(getattr(job, "tools", None) or [])
    if not tools:
        return None
    keep = ("type", "diameter", "length", "stickout", "vangle", "tool_number", "name")
    by_id = {}
    for tool in tools:
        values = tool.resolved()
        by_id[tool.id] = {key: values.get(key) for key in keep if key in values} | {"name": tool.name}
    machine = job.machine.resolved() if getattr(job, "machine", None) is not None else {}
    width = float(machine.get("chuck_diameter", 0) or 0)
    return {
        "layers": {
            layer.index: by_id.get(getattr(layer, "cam_tool_id", None))
            for layer in job.layers
            if getattr(layer, "cam_tool_id", None) in by_id
        },
        "numbers": {int(values.get("tool_number", 1) or 1): values for values in by_id.values()},
        "fallback": by_id[tools[0].id],
        "chuck": (width, float(machine.get("chuck_stickout", 0) or 0)) if width > 0 else None,
    }
