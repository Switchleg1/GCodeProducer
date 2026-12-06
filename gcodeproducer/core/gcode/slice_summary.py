"""The line Messages gives when a slice ends: how long it took and what it made."""

from __future__ import annotations

from gcodeproducer.core.gcode.toolpath import format_duration
from gcodeproducer.core.workflows.workflows_constants import FDM


def slice_summary(program, toolpath, seconds):
    """'Sliced in 3.2 s: 4 operations, 12,345 lines, machine time 1h 02m 03s' (a print counts its layers, having
    no operations); the machine time is the program's estimate."""
    if program.machine == FDM:
        made = f"{program.num_layers} layers"
    else:
        count = len([name for name in toolpath.op_names if name])
        made = f"{count} operation{'s' if count != 1 else ''}"
    estimate = format_duration(toolpath.stats.get("est_time_s", 0))
    return f"Sliced in {seconds:.1f} s: {made}, {len(program.lines):,} lines, machine time {estimate}"
