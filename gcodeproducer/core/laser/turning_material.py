"""LaserTurningMaterial — the material of Laser 4D work as Preview shows it: the turning stock, burnt away.

The same picture as CAM 4D (core.cam.four_axis.material): the stock as placed and after each operation, drawn
round the axis, from the same model of the turning stock (RotaryStock). Every burning move takes the material
down to the bottom of what it burns (the pass's depth at full power, the model's surface where that is above
it), as wide as the beam, taken as a flat cutter pointing at the axis. As for Laser 3D that is a picture of what
the program asks for: what a given power and feed really remove is not known to the program. A beam is much
narrower than a cell of the stock, so a move is drawn at least LASER_SHOWN_CELLS of a cell wide.

The stock at the playback position is not shown, as for CAM 4D.
"""

from __future__ import annotations

import numpy as np

from gcodeproducer.core.cam.four_axis.four_axis_constants import ROTARY_STOCK_CELLS, ROTARY_VIEW_CELLS
from gcodeproducer.core.cam.four_axis.stock import RotaryStock
from gcodeproducer.core.cam.material_output import MaterialOutput
from gcodeproducer.core.laser.laser_constants import LASER_MATERIAL_MOVES, LASER_SHOWN_CELLS
from gcodeproducer.core.settings.preferences import pref


class LaserTurningMaterial:
    """Collects the burning moves of a Laser 4D program and gives the turning stock they leave: see the module."""

    def __init__(self, job, axis):
        self.job, self.axis = job, axis
        self.cells = min(int(pref(job, "stock_max_cells")), ROTARY_STOCK_CELLS)
        self.resolution = float(pref(job, "stock_resolution"))
        self.rows = []  # (start XYZ, end XYZ, (start, end degrees), radius, whole) of every burning move
        self.ends = []  # (label, last layer, rows so far) at the end of each operation

    def burn(self, start, end, depth, width, whole):
        """Note a burning move from ``start`` to ``end`` ((X, Y, Z, degrees) on the stock's surface) down by
        ``depth``, the beam ``width`` wide; ``whole``: the beam stops there (the end of its path, or before a
        move that burns less deep)."""
        bottom = np.array([0.0, 0.0, depth])
        a, b = np.asarray(start[:3], float) - bottom, np.asarray(end[:3], float) - bottom
        self.rows.append((a, b, (float(start[3]), float(end[3])), width / 2, whole))

    def end_operation(self, label, layer):
        """Note that the operation ``label`` ends here (its last layer ``layer``)."""
        self.ends.append((label, layer, len(self.rows)))

    def results(self, log=None):
        """Set ``job.material_results`` (the stock as placed and after each operation); no material at the
        playback position."""
        job = self.job
        stock = RotaryStock(self.axis, self.resolution, self.cells)
        least = LASER_SHOWN_CELLS * stock.resolution
        outputs = [MaterialOutput("Initial material", -1, stock.surface(ROTARY_VIEW_CELLS), stock.resolution)]
        if len(self.rows) <= LASER_MATERIAL_MOVES:
            done = 0
            for label, layer, count in self.ends:
                for a, b, degrees, radius, whole in self.rows[done:count]:
                    stock.cut(a, b, degrees, (max(radius, least), False), whole)
                stock.grid.changed()
                done = count
                outputs.append(MaterialOutput(label, layer, stock.surface(ROTARY_VIEW_CELLS), stock.resolution))
        elif log:
            log(
                f"  Laser material: {len(self.rows):,} burning moves; the material after each operation is not "
                f"worked out above {LASER_MATERIAL_MOVES:,}"
            )
        job.material_results, job.material_live = outputs, None
