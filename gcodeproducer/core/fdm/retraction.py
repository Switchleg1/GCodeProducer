"""Retraction of a job: the machine's own, scaled by the material and the nozzle."""

from __future__ import annotations


def retraction(job) -> tuple:
    """(length mm, speed mm/s) the job retracts with.

    The machine holds the base (short and slow for a direct-drive extruder,
    longer and faster for a Bowden tube). The material scales both by its
    percentages (soft filament: further and slower) and the nozzle scales
    the length by its own (a wide bore oozes more). A length of 0 means no
    retraction.
    """
    length = float(job.m("retract_length", 0.0) or 0.0)
    speed = float(job.m("retract_speed", 35.0) or 35.0)
    length *= float(job.mat("retract_length_modifier", 100.0)) / 100.0
    length *= float(job.noz("retract_length_modifier", 100.0)) / 100.0
    speed *= float(job.mat("retract_speed_modifier", 100.0) or 100.0) / 100.0
    return max(0.0, length), max(1.0, speed)
