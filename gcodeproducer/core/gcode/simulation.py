"""Machine state simulation.

``simulate(program)`` walks every line keeping track of positioning modes,
G92 offsets, units and the modal feed rate.  It returns per-line arrays that
readers, modules and the tool-path builder all share.
"""

from __future__ import annotations

import numpy as np

from gcodeproducer.core.gcode.gcode_constants import EPS_XYZ, MOTION_COMMANDS, STATE_COMMANDS
from gcodeproducer.core.gcode.machine_state import MachineState
from gcodeproducer.core.gcode.program import GCodeProgram
from gcodeproducer.core.gcode.sim_result import SimResult


def simulate(program: GCodeProgram) -> SimResult:
    """Walk a program keeping the machine's modal state; per-line arrays of position, feed, extrusion and tool."""
    lines = program.lines
    n = len(lines)
    X, Y, Z, E = np.empty(n), np.empty(n), np.empty(n), np.empty(n)
    F = np.full(n, np.nan)
    DE = np.zeros(n)
    MOT = np.zeros(n, dtype=bool)
    ERel = np.zeros(n, dtype=bool)
    XRel = np.zeros(n, dtype=bool)
    SC = np.ones(n)
    TL = np.full(n, -1, dtype=np.int64)
    mcmd: list[str | None] = [None] * n
    state = MachineState()
    for i, ln in enumerate(lines):
        cmd = ln.cmd
        p = ln.params
        if cmd is None and p and state.modal is not None and ("X" in p or "Y" in p or "Z" in p):
            cmd = state.modal  # modal motion (common in CNC posts)
        if cmd in MOTION_COMMANDS:
            state.modal = mcmd[i] = cmd
            MOT[i] = True
            DE[i] = state.move(p)
        elif cmd is not None:
            if cmd[0] == "T" and cmd[1:].isdigit():
                state.tool = int(cmd[1:])
            else:
                change = STATE_COMMANDS.get(cmd)
                if change is not None:
                    getattr(state, change)(p)
        X[i], Y[i], Z[i], E[i], F[i] = state.x, state.y, state.z, state.e, state.feed
        ERel[i], XRel[i], SC[i], TL[i] = state.e_rel, state.xyz_rel, state.scale, state.tool
    PX, PY, PZ, PE = _before(X), _before(Y), _before(Z), _before(E)
    dx = X - PX
    dy = Y - PY
    dz = Z - PZ
    dxy = np.hypot(dx, dy)
    dist = np.sqrt(dxy * dxy + dz * dz)
    moved = MOT & (dist > EPS_XYZ)
    # full-circle arcs start and end at the same point but still move
    for i, c in enumerate(mcmd):
        if (c == "G2" or c == "G3") and not moved[i]:
            p = lines[i].params
            if "I" in p or "J" in p or "R" in p:
                moved[i] = True
    return SimResult(X, Y, Z, E, PX, PY, PZ, PE, F, DE, MOT, moved, dist, dxy, ERel, XRel, mcmd, SC, TL)


def _before(values, first=0.0):
    """Each line's value of the line before (``first`` for the first)."""
    out = np.empty_like(values)
    if len(values):
        out[0] = first
        out[1:] = values[:-1]
    return out
