"""MachineState — the modal state of a machine while a program is walked (``simulation.simulate``)."""

from __future__ import annotations

import math


class MachineState:
    """Where the machine is and how it reads the next line: position, extruder, feed, absolute or relative,
    millimetres or inches, the tool. A move updates it in place (``move``); every other command that changes it
    is a method named in gcode_constants.STATE_COMMANDS."""

    __slots__ = ("x", "y", "z", "e", "feed", "xyz_rel", "e_rel", "e_rel_explicit", "scale", "tool", "modal")

    def __init__(self):
        self.x = self.y = self.z = self.e = 0.0
        self.feed = math.nan
        self.xyz_rel = self.e_rel = False
        self.e_rel_explicit = None  # M82 / M83 seen: G90 then keeps the extruder's own mode
        self.scale = 1.0
        self.tool = -1
        self.modal = None  # the motion command lines without one repeat

    def move(self, p):
        """A G0 to G3 with parameters ``p``: the new position and feed; the extrusion of the line."""
        scale = self.scale
        if "F" in p:
            self.feed = p["F"] * scale
        if self.xyz_rel:
            if "X" in p:
                self.x += p["X"] * scale
            if "Y" in p:
                self.y += p["Y"] * scale
            if "Z" in p:
                self.z += p["Z"] * scale
        else:
            if "X" in p:
                self.x = p["X"] * scale
            if "Y" in p:
                self.y = p["Y"] * scale
            if "Z" in p:
                self.z = p["Z"] * scale
        if "E" not in p:
            return 0.0
        if self.e_rel:
            delta = p["E"] * scale
            self.e += delta
            return delta
        to = p["E"] * scale
        delta, self.e = to - self.e, to
        return delta

    def set_position(self, p):
        """G92: the position is what the line says it is (all zero when it says nothing)."""
        if not p:
            self.x = self.y = self.z = self.e = 0.0
            return
        for axis in "XYZE":
            if axis in p:
                setattr(self, axis.lower(), p[axis] * self.scale)

    def absolute(self, _p):
        """G90: absolute positions; the extruder too unless M82/M83 said otherwise."""
        self.xyz_rel = False
        self.e_rel = bool(self.e_rel_explicit) if self.e_rel_explicit is not None else False

    def relative(self, _p):
        """G91: relative positions, the extruder too."""
        self.xyz_rel = self.e_rel = True

    def extruder_absolute(self, _p):
        """M82."""
        self.e_rel = self.e_rel_explicit = False

    def extruder_relative(self, _p):
        """M83."""
        self.e_rel = self.e_rel_explicit = True

    def inches(self, _p):
        """G20."""
        self.scale = 25.4

    def millimetres(self, _p):
        """G21."""
        self.scale = 1.0

    def home(self, p):
        """G28: the axes named (all three when none is) go to zero."""
        named = [axis for axis in "XYZ" if axis in p] or ["X", "Y", "Z"]
        for axis in named:
            setattr(self, axis.lower(), 0.0)

    def change_tool(self, p):
        """M6 T<n>: that tool."""
        if "T" in p:
            self.tool = int(p["T"])
