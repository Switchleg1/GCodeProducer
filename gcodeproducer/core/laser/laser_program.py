"""LaserProgram — the G-code of laser work, written from the job's layers.

Every pass is its paths in order. A path is reached by a rapid with S0 (the
beam off on any controller), then burnt by G1 moves that state S (the power)
and F (the feed) when they change. Before an operation the air assist is
switched as the operation asks and the laser is switched on at S0; after it
both are switched off. With a Z axis the head goes to each pass's focus
height before the pass; without one no Z word is ever written.

Nothing is checked against the material or the machine's head: a beam cannot
collide. Only the work area is: a move beyond it is a warning.

**For Preview** every burning move carries the share of the operation's power
it burns with (``line.engagement``, shown by Color by: Laser power) and the
height it is drawn at (``program.display_z``): the bottom of what it burns,
which is the pass's depth at full power and the model's surface where the
model is above it. That is so on a machine without a Z axis too, whose
program has no Z at all.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.rotary_axis import RotaryAxis

from gcodeproducer.core.gcode.builder import GCodeBuilder
from gcodeproducer.core.gcode.number_text import format_number
from gcodeproducer.core.gcode.variables import render_box

from .laser_beam import LaserBeam
from .laser_material import LaserMaterial


class LaserProgram:
    """Writes a laser job's layers as its program: see the module."""

    def __init__(self, job, log=None):
        self.job, self.log = job, log
        self.beam = LaserBeam(job.machine)
        self.b = GCodeBuilder(relative_e=False)
        self.rapid = float(job.m("rapid_xy", 6000))
        self.low = np.full(2, np.inf)
        self.high = np.full(2, -np.inf)
        self.state = {"S": None, "F": None, "air": None}
        self.burnt = self.travelled = 0.0
        self.at = None  # where the head is (XY), once it has been anywhere
        self.axis = RotaryAxis.of(job.cam_setup, job.machine)  # Laser 4D: the turning axis, else None
        self.turned = 0.0  # degrees the material is turned to
        self.shown = {}  # line index: the height its move is drawn at in Preview
        # The material Preview shows, burnt away (three-axis laser work only: turning material is not shown).
        self.material = LaserMaterial(job) if self.axis is None else None

    def write(self):
        """Write the program (``job.program``) and the work-area warnings (``job.warnings``): the summary line."""
        job, b = self.job, self.b
        b.comment(f"GCodeProducer Laser - {job.machine.name}")
        if self.axis is not None:
            b.comment(f"Laser 4D: {self.axis.describe()}")
            b.comment(
                f"Set the work zero so that the {self.axis.letter} axis is there. {self.axis.letter}0 is the "
                "material as placed."
            )
        b.comment(
            f"Beam {self.beam.spot:g} mm at focus, focal angle {self.beam.angle:g} degrees; "
            + ("Z follows the depth of each pass" if self.beam.has_z else "no Z axis: Z is never written")
        )
        b.raw(render_box(job, "start_gcode", log=self.log).rstrip("\n"))
        key = None
        for index, layer in enumerate(job.layers):
            laser = getattr(layer, "laser", None)
            if laser is None:
                continue
            b.layer = index
            name = getattr(layer, "cam_operation", None)
            b.op = f"{layer.cam_operation_key[0] + 1}.{layer.cam_operation_key[1] + 1} {name}"
            b.set_feature("rapid", comment=False)
            b.comment(f"LAYER:{index}")
            if layer.cam_operation_key != key:
                self.end_operation(key, index - 1)
                key = layer.cam_operation_key
                b.comment(f"Operation: {name}")
                self.start_operation(laser)
            b.comment(f"Pass {laser.number}: {laser.depth:g} mm deep, {laser.power:g} % power, F{laser.feed:g}")
            if laser.focus is not None and self.axis is None:
                b.command(f"G0 Z{format_number(laser.focus, 3)}", "focus")
            for path in layer.paths:
                if self.axis is not None:
                    self.turning_path(path, laser, float(layer.height))
                else:
                    self.path(path, laser, (float(layer.z), float(layer.height)))
        self.end_operation(key, len(job.layers) - 1)
        b.set_feature("retract", comment=False)
        b.raw(render_box(job, "end_gcode", log=self.log).rstrip("\n"))
        program = b.program()
        program.parts = []
        program.machine = "cam"
        program.layer_z = [layer.z for layer in job.layers]
        program.rotary = self.axis
        program.display_z = np.full(len(program.lines), np.nan)
        for index, z in self.shown.items():
            program.display_z[index] = z
        job.program = program
        job.motion_plan = None
        job.material_results, job.material_live = [], None
        if self.material is not None:
            self.material.results(self.log)
        self.check_area()
        return (
            f"{len(program.lines)} lines, {self.burnt / 1000:.2f} m burnt, {self.travelled / 1000:.2f} m with the "
            f"beam off, {len(job.layers)} passes"
        )

    def start_operation(self, laser):
        """Air as the operation asks, and the laser on at no power."""
        b, beam = self.b, self.beam
        command = beam.air_on if laser.air else beam.air_off
        if beam.air and command and self.state["air"] != laser.air:
            b.command(command, "air assist on" if laser.air else "air assist off")
            self.state["air"] = laser.air
        b.command(f"{beam.on} S0", "laser on, no power")
        self.state["S"] = 0

    def end_operation(self, key, layer):
        """The laser off (and the air, if it was on) after the operation ``key``, whose last layer is ``layer``;
        nothing before the first."""
        if key is None:
            return
        b, beam = self.b, self.beam
        if self.material is not None:
            self.material.end_operation(b.op, layer)
        b.set_feature("rapid", comment=False)
        b.command(beam.off, "laser off")
        self.state["S"] = None
        if self.state["air"] and beam.air_off:
            b.command(beam.air_off, "air assist off")
            self.state["air"] = False

    def burn(self, words, share, shown):
        """Write one burning move: its share of the operation's power and the height it is drawn at go with
        the line, for Preview."""
        line = self.b.command(words)
        line.engagement = float(share)
        self.shown[len(self.b.lines) - 1] = float(shown)

    def path(self, path, laser, level):
        """One path: a rapid to its start with the beam off, then its moves at their power. ``level``: (the Z
        the pass goes down to, its depth of cut)."""
        b = self.b
        points = np.asarray(path.points, float)[:, :2]
        if path.closed and len(points) > 1:
            points = np.vstack([points, points[:1]])
        if len(points) < 2:
            return
        self.travelled += float(np.linalg.norm(points[0] - self.at)) if self.at is not None else 0.0
        b.set_feature("rapid", comment=False)
        b.command(f"G0 {self.xy(points[0])} S0 F{format_number(self.rapid, 1)}")
        self.state["S"], self.state["F"] = 0, None
        self.reach(points[0])
        shares = path.power if path.power is not None else np.ones(len(points) - 1)
        for point, share in zip(points[1:], shares):
            power = self.beam.power(laser.power, share)
            words = f"G1 {self.xy(point)}"
            if power != self.state["S"]:
                words += f" S{power}"
                self.state["S"] = power
            if laser.feed != self.state["F"]:
                words += f" F{format_number(laser.feed, 1)}"
                self.state["F"] = laser.feed
            b.set_feature("cut" if power > 0 else "air", comment=True)
            bottom = level[0] + (1.0 - float(share)) * level[1]
            self.burn(words, share, bottom)
            if power > 0 and self.material is not None:
                width = self.beam.diameter(laser.depth - level[1])
                self.material.burn(len(b.lines) - 1, self.at, point, bottom, width)
            length = float(np.linalg.norm(point - self.at))
            if power > 0:
                self.burnt += length
            else:
                self.travelled += length
            self.reach(point)

    def turning_path(self, path, laser, step):
        """Laser 4D: one path of (X, Y, Z, degrees) points. A rapid with every axis and the beam off to its
        start (Z only with a Z axis), then its moves: only the axes that move, the feed worked out so that the
        beam goes at the operation's feed over the surface, within the rotary's top speed."""
        b, axis = self.b, self.axis
        points = np.asarray(path.points, float)
        if len(points) < 2:
            return
        z = self.beam.has_z
        # The same place on the part is every 360 degrees: start at the turn nearest to where the material is.
        points = points + [0.0, 0.0, 0.0, 360.0 * round((self.turned - points[0, 3]) / 360.0)]
        self.turned = float(points[-1, 3])
        start = points[0]
        b.set_feature("rapid", comment=False)
        words = f"G0 {self.xy(start)}" + (f" Z{format_number(start[2], 3)}" if z else "")
        b.command(f"{words} {axis.letter}{format_number(start[3], 3)} S0 F{format_number(self.rapid, 1)}")
        self.state["S"], self.state["F"] = 0, None
        self.reach(start[:2])
        shares = path.power if path.power is not None else np.ones(len(points) - 1)
        for a, q, share in zip(points, points[1:], shares):
            power = self.beam.power(laser.power, share)
            words = "G1"
            for k, name in enumerate("XYZ" if z else "XY"):
                if abs(q[k] - a[k]) > 1e-9:
                    words += f" {name}{format_number(q[k], 3)}"
            turn = float(q[3] - a[3])
            if abs(turn) > 1e-9:
                words += f" {axis.letter}{format_number(q[3], 3)}"
            if words == "G1":
                continue
            linear = float(np.linalg.norm(q[: 3 if z else 2] - a[: 3 if z else 2]))
            above = max(0.0, (a[2] + q[2]) / 2 - axis.centre[1])
            over = math.hypot(float(abs(q[axis.along] - a[axis.along])), math.radians(abs(turn)) * above)
            minutes = max(over / laser.feed, abs(turn) / axis.most if axis.most > 0 else 0.0)
            feed = round(axis.programmed(linear, abs(turn), minutes), 1) if minutes > 0 else laser.feed
            if power != self.state["S"]:
                words += f" S{power}"
                self.state["S"] = power
            if feed != self.state["F"]:
                words += f" F{format_number(feed, 1)}"
                self.state["F"] = feed
            b.set_feature("cut" if power > 0 else "air", comment=True)
            self.burn(words, share, q[2] - float(share) * step)
            if power > 0:
                self.burnt += over
            else:
                self.travelled += over
            self.reach(q[:2])

    def reach(self, point):
        """Note that the head is at ``point`` (for the lengths and the work-area check)."""
        self.at = np.asarray(point, float)
        self.low, self.high = np.minimum(self.low, self.at), np.maximum(self.high, self.at)

    @staticmethod
    def xy(point):
        return f"X{format_number(point[0], 3)} Y{format_number(point[1], 3)}"

    def check_area(self):
        """Warn where the program goes beyond the machine's work area (X and Y from 0)."""
        job = self.job
        if not np.all(np.isfinite(self.low)):
            return
        size = np.array([float(job.m("work_x", 0) or 0), float(job.m("work_y", 0) or 0)])
        for k, axis in enumerate("XY"):
            if size[k] <= 0:
                continue
            if self.low[k] < -1e-6 or self.high[k] > size[k] + 1e-6:
                warning = (
                    f"The program goes from {axis}{self.low[k]:.3f} to {axis}{self.high[k]:.3f}, beyond the "
                    f"machine's work area ({axis}0 to {axis}{size[k]:g}). Move the material or the model."
                )
                job.warnings.append(warning)
                if self.log:
                    self.log("WORK AREA WARNING: " + warning)
