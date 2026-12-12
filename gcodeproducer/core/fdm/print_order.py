"""Clearance for printing complete models in turn, without moving them on the plate."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from gcodeproducer.core.fdm.fdm_constants import MODEL_TRANSFER_LIFT
from gcodeproducer.core.fdm.plate_clearance_error import PlateClearanceError
from gcodeproducer.core.libraries.machines.machines_constants import CARRIAGE_FIELDS


@dataclass(frozen=True)
class PrintEnvelope:
    """The XY rectangle and height occupied by one placed model, including its generated beads when available."""

    x0: float
    y0: float
    x1: float
    y1: float
    top: float

    @classmethod
    def of(cls, mesh, layers=(), line_width=0.0):
        """Use placed bounds for preflight. Before writing also include support, adhesion and variable-width lines."""
        lo, hi = mesh.bounds
        low, high, top = lo[:2].copy(), hi[:2].copy(), float(hi[2])
        for layer in layers:
            top = max(top, layer.z)
            for path in layer.paths:
                if not len(path.points):
                    continue
                half = (path.width or line_width) / 2
                if path.widths is not None and len(path.widths):
                    half = max(half, float(np.max(path.widths)) / 2)
                points = np.asarray(path.points)[:, :2]
                low = np.minimum(low, points.min(axis=0) - half)
                high = np.maximum(high, points.max(axis=0) + half)
        return cls(*low, *high, top)

    def reaches(self, finished, machine):
        """Can the carriage on this model reach the finished one? Left/front are negative X/Y from the nozzle."""
        if machine["carriage_shape"] == "round":
            dx = max(0, self.x0 - finished.x1, finished.x0 - self.x1)
            dy = max(0, self.y0 - finished.y1, finished.y0 - self.y1)
            return math.hypot(dx, dy) <= machine["carriage_radius"]
        return not (
            self.x0 - machine["carriage_left"] > finished.x1
            or self.x1 + machine["carriage_right"] < finished.x0
            or self.y0 - machine["carriage_front"] > finished.y1
            or self.y1 + machine["carriage_back"] < finished.y0
        )


def order_text(numbers):
    """The sequence of model list numbers shown in Messages and the slicing log."""
    order = " → ".join(map(str, numbers))
    return order + (" (list order)" if list(numbers) == sorted(numbers) else " (reordered for clearance)")


def model_order(machine, envelopes):
    """Zero-based plate indices, list order where possible. Raise if no order clears the carriage and gantry.

    If printing B after A could hit A, B must precede A. A model reaching the gantry or leaving no room for
    the transfer lift must follow every other model. Taking the first ready model preserves an already valid
    list and finds a valid order whenever these constraints allow one, even for chains of dependencies.
    """
    values = machine.resolved()
    dimensions = (*CARRIAGE_FIELDS[values["carriage_shape"]], "gantry_clearance")
    if not all(math.isfinite(values[key]) and values[key] > 0 for key in dimensions):
        raise PlateClearanceError(
            "First measure the carriage from the nozzle and the gantry clearance (Z). Enter positive distances "
            "in Libraries → Machines → Carriage, or select Print by layer."
        )
    clearance, height = values["gantry_clearance"], values["height"]
    needs = [set() for _ in envelopes]
    reasons = {}
    for i, finished in enumerate(envelopes):
        if not all(math.isfinite(v) for v in (finished.x0, finished.x1, finished.y0, finished.y1, finished.top)):
            raise PlateClearanceError(f"Model {i + 1} has invalid bounds. Check its geometry and placement.")
        if not math.isfinite(height) or finished.top > height:
            raise PlateClearanceError(f"Model {i + 1} at Z{finished.top:g} exceeds the build height ({height:g} mm).")
        for j, printing in enumerate(envelopes):
            if i == j:
                continue
            hazards = []
            if printing.reaches(finished, values):
                hazards.append(f"the carriage (XY) may hit model {i + 1} while printing model {j + 1}")
            if finished.top >= clearance:
                hazards.append(f"model {i + 1} at Z{finished.top:g} reaches the gantry clearance ({clearance:g} mm)")
            if finished.top + MODEL_TRANSFER_LIFT > height:
                hazards.append(f"the lift above model {i + 1} exceeds the build height ({height:g} mm)")
            if hazards:
                needs[i].add(j)
                reasons[i, j] = "; ".join(hazards)
    order = []
    remaining = set(range(len(envelopes)))
    while remaining:
        ready = [i for i in remaining if needs[i].isdisjoint(remaining)]
        if not ready:
            # Follow blockers until one repeats. Report the cycle, not a model merely waiting for it.
            chain = []
            i = min(remaining)
            while i not in chain:
                chain.append(i)
                i = min(needs[i] & remaining)
            cycle = chain[chain.index(i) :] + [i]
            why = "; ".join(reasons[a, b] for a, b in zip(cycle, cycle[1:]))
            raise PlateClearanceError(
                f"No clear model order: {why}. Check spacing, including support, skirt and brim, or use Print by layer."
            )
        first = min(ready)
        order.append(first)
        remaining.remove(first)
    return order
