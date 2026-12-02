"""Whether the parts of a tool above its flutes meet the material: the shank, the chuck, the spindle.

* **Flute length** (tool ``length``): above it the shank, as wide as the
  cutter, rubs a wall the flutes cannot reach.
* **Stickout** (tool ``stickout``): from the chuck's face to the tip.
* **Chuck** (machine ``chuck_diameter`` and ``chuck_stickout``, the length the
  chuck or collet nut stands out below the spindle body).

Nothing is refused for these: every move of the program is checked against
the material as it stands before it (MaterialSimulation.check_holder), and
the moves where a part meets material are reported and shown as Collision in
Preview. Without a chuck diameter the chuck is taken as an ER11 nut
(ASSUMED_CHUCK_DIAMETER). 0 for a length means "not set": that part is not
checked.
"""

from __future__ import annotations
import numpy as np

from .cam_constants import ASSUMED_CHUCK_DIAMETER, HOLDER_PARTS


def chuck_of(machine):
    """(chuck radius, chuck stickout) of a machine, or None when no chuck diameter is set."""
    if machine is None:
        return None
    diameter = float(machine.get("chuck_diameter", 0) or 0)
    return (diameter / 2, max(0.0, float(machine.get("chuck_stickout", 0) or 0))) if diameter > 0 else None


def reach_problems(tool, name, depth_below_material, depth_below_top, machine=None):
    """Before slicing: what the depths alone say the tool may not reach, as notes (flute, stickout); None if fine.

    Only an estimate from the operation's depths: slicing then checks every
    move against the material as it stands (``holder_parts``), and nothing is
    refused on these grounds.
    """
    flute = float(tool.get("length", 0) or 0)
    stickout = float(tool.get("stickout", 0) or 0)
    too_long = (
        (
            f"{name}: cuts {depth_below_material:g} mm below the material around it with {flute:g} mm of flutes: "
            "the shank may rub the wall. Slicing checks each move against the material and shows any contact."
        )
        if flute > 0 and depth_below_material > flute + 1e-3
        else None
    )
    too_deep = None
    chuck = chuck_of(machine)
    reach = stickout + (chuck[1] if chuck is not None else 0.0)
    if stickout > 0 and depth_below_top > reach + 1e-3:
        too_deep = (
            f"{name}: reaches {depth_below_top:g} mm below the top of the stock with the tool {stickout:g} mm out "
            "of the chuck: the chuck may meet the stock. Slicing checks each move against the material and "
            "shows any contact."
        )
    return too_long, too_deep


def holder_parts(tool, machine):
    """The parts above the flutes that may meet material: [(what, height above the tip, radius, note)].

    * the shank, from the top of the flutes (``length``), as wide as the
      tool's shank diameter (the cutter's when not set). A shank no wider
      than the cutter only meets material the flutes have not yet cut (a step
      deeper than the flutes); a wider one also meets the walls;
    * the chuck, from the tool's stickout up, the machine's chuck diameter or,
      without one, ASSUMED_CHUCK_DIAMETER (the nut of the smallest common
      collet chuck), never narrower than the shank;
    * the spindle body, from the chuck's own stickout above that, at least
      as wide as the chuck and as ASSUMED_CHUCK_DIAMETER.

    A length that is not set (0) leaves that part out.
    """
    radius = max(float(tool.get("diameter", 0) or 0), float(tool.get("shank_diameter", 0) or 0)) / 2
    flute = float(tool.get("length", 0) or 0)
    stickout = float(tool.get("stickout", 0) or 0)
    chuck = chuck_of(machine)
    parts = []
    if flute > 0 and radius > 0:
        parts.append(("shank", flute, radius, ""))
    if stickout > 0:
        known = chuck is not None
        width = max(chuck[0] if known else ASSUMED_CHUCK_DIAMETER / 2, radius)
        unknown = f" (the machine has no Chuck diameter: taken as {ASSUMED_CHUCK_DIAMETER:g} mm)"
        parts.append(("chuck", stickout, width, "" if known else unknown))
        if known and chuck[1] > 0:
            body = max(width, ASSUMED_CHUCK_DIAMETER / 2)  # wider than its chuck; its own width is not known
            parts.append(("spindle", stickout + chuck[1], body, " (its width is not known: at least the chuck's)"))
    return parts


def holder_warnings(holder):
    """Warnings for the parts of the tool that met material, one per part, naming the first line.

    ``holder`` maps a part ('shank', 'chuck', 'spindle') to [lines, deepest mm, (first line, X, Y, Z), note,
    height above the tip, radius].
    """
    out = []
    for what, (lines, deepest, (first, x, y, z), note, height, width) in holder.items():
        part, advice = HOLDER_PARTS[what]
        out.append(
            f"Line {first + 1}: {part} ({2 * width:g} mm across, from {height:g} mm above the tip{note}) meets the "
            f"material on {len(lines):,} move(s), first near X{x:.2f} Y{y:.2f} with the tip at Z{z:.2f}, up to "
            f"{deepest:.2f} mm into it. {advice}. These moves are shown as Collision in Preview."
        )
    return out


def part_contact(state, a, b, height, radius):
    """How far material stands into a part ``height`` above the tip while the tip moves a to b (0 if clear).

    ``state`` is the height-field material as it stands before the move.
    """
    if state is None or radius <= 0:
        return 0.0
    lift = np.array([0.0, 0.0, height])
    a, b = np.asarray(a, float) + lift, np.asarray(b, float) + lift
    if min(a[2], b[2]) >= state.stock.top - 1e-9 or not state.contact(a, b, radius):
        return 0.0
    patch = state._patch(a, b, radius)
    if patch is None:
        return 0.0
    region, distance, z = patch
    inside = distance <= radius * radius
    return float(np.max(np.where(inside, state.heights[region] - z, 0.0), initial=0.0))
