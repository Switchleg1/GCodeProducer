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


import numpy as np

from gcodeproducer.core.cam.four_axis.axis import RotaryAxis

from gcodeproducer.core.gcode.builder import GCodeBuilder
from gcodeproducer.core.gcode.number_text import format_number
from gcodeproducer.core.gcode.variables import render_box

from gcodeproducer.core.laser.beam import LaserBeam
from gcodeproducer.core.laser.material import LaserMaterial
from gcodeproducer.core.laser.motion import LaserMotion
from gcodeproducer.core.laser.turning_material import LaserTurningMaterial


class LaserProgram:
    """Writes a laser job's layers as its program: see the module."""

    def __init__(self, job, log=None):
        self.job, self.log = job, log
        self.beam = LaserBeam(job.machine)
        self.b = GCodeBuilder(relative_e=False)
        self.rapid = float(job.m("rapid_xy", 6000))
        self.state = {"S": None, "F": None, "air": None}
        self.axis = RotaryAxis.of(job.cam_setup, job.machine)  # Laser 4D: the turning axis, else None
        self.motion = LaserMotion(job, self.axis)  # where the head goes
        self.shown = {}  # line index: the height its move is drawn at in Preview
        # The material Preview shows, burnt away: flat, or the turning stock of Laser 4D.
        self.material = LaserMaterial(job) if self.axis is None else LaserTurningMaterial(job, self.axis)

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
            plan = layer.plan
            laser = plan.laser if plan else None
            if laser is None:
                continue
            b.layer = index
            name = plan.name
            b.op = f"{plan.key[0] + 1}.{plan.key[1] + 1} {name}"
            b.set_feature("rapid", comment=False)
            b.comment(f"LAYER:{index}")
            if plan.key != key:
                self.end_operation(key, index - 1)
                key = plan.key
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
        self.motion.check_area(self.log)
        motion = self.motion
        return (
            f"{len(program.lines)} lines, {motion.burnt / 1000:.2f} m burnt, {motion.travelled / 1000:.2f} m with the "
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
        motion = self.motion
        b.set_feature("rapid", comment=False)
        b.command(f"G0 {self.xy(points[0])} S0 F{format_number(self.rapid, 1)}")
        self.state["S"], self.state["F"] = 0, None
        motion.reach(points[0], motion.towards(points[0]))
        shares = path.moves.power if path.moves.power is not None else np.ones(len(points) - 1)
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
                self.material.burn(len(b.lines) - 1, motion.at, point, bottom, width)
            motion.reach(point, motion.towards(point), power > 0)

    def turning_path(self, path, laser, step):
        """Laser 4D: one path of (X, Y, Z, degrees) points. A rapid with every axis and the beam off to its
        start (Z only with a Z axis), then its moves: only the axes that move, the feed worked out so that the
        beam goes at the operation's feed over the surface, within the rotary's top speed."""
        b, axis, motion = self.b, self.axis, self.motion
        points = np.asarray(path.points, float)
        if len(points) < 2:
            return
        z = self.beam.has_z
        points = motion.unwound(points)
        start = points[0]
        b.set_feature("rapid", comment=False)
        words = f"G0 {self.xy(start)}" + (f" Z{format_number(start[2], 3)}" if z else "")
        b.command(f"{words} {axis.letter}{format_number(start[3], 3)} S0 F{format_number(self.rapid, 1)}")
        self.state["S"], self.state["F"] = 0, None
        motion.reach(start[:2])
        shares = path.moves.power if path.moves.power is not None else np.ones(len(points) - 1)
        width = self.beam.diameter(laser.depth - step)  # (as wide as where the pass starts)
        for move, (a, q, share) in enumerate(zip(points, points[1:], shares)):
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
            over, feed = motion.turning_move(a, q, laser.feed, z)
            if power != self.state["S"]:
                words += f" S{power}"
                self.state["S"] = power
            if feed != self.state["F"]:
                words += f" F{format_number(feed, 1)}"
                self.state["F"] = feed
            b.set_feature("cut" if power > 0 else "air", comment=True)
            self.burn(words, share, q[2] - float(share) * step)
            if power > 0:
                # (The beam stops at the end of the path, or before a move that burns less deep.)
                whole = move == len(shares) - 1 or shares[move + 1] < share
                self.material.burn(a, q, float(share) * step, width, whole)
            motion.reach(q[:2], over, power > 0)

    @staticmethod
    def xy(point):
        return f"X{format_number(point[0], 3)} Y{format_number(point[1], 3)}"
