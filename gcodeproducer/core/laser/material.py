"""LaserMaterial — the material of laser work as Preview shows it: burnt away where the beam went.

Every burning move takes the material down to the bottom of what it burns (the
pass's depth at full power, the model's surface where that is above it: the
height the move is drawn at), as wide as the beam. That is a picture of what
the program asks for, taking each pass to remove its depth of cut: what a
given power and feed really remove is not known to the program.

The material is the height field CAM work shows (one flat column per grid
cell). A beam is much narrower than a cell of it, so a move is drawn at least
LASER_SHOWN_CELLS of a cell wide: lines further apart than the grid's cells
show as lines, closer ones as a floor.

It gives the entries of Preview's *Calculated operation output*: the material
before any pass and after each operation (left out above LASER_MATERIAL_MOVES
moves, which would take too long), and the material at the playback position
(LiveMaterial, which replays only as far as it is asked).
"""

from __future__ import annotations

import numpy as np

from gcodeproducer.core.cam.cam_constants import LIVE_DISPLAY_CELLS, LIVE_MAX_CELLS
from gcodeproducer.core.cam.height_stock import HeightStock
from gcodeproducer.core.cam.live_material import LiveMaterial
from gcodeproducer.core.cam.material_output import MaterialOutput
from gcodeproducer.core.settings.preferences import pref

from gcodeproducer.core.laser.laser_constants import LASER_MATERIAL_MOVES, LASER_SHOWN_CELLS


class LaserMaterial:
    """Collects the burning moves of a laser program and gives the material they leave: see the module."""

    def __init__(self, job):
        self.job = job
        self.stock = job.cam_setup.stock
        self.cells = min(int(pref(job, "stock_max_cells")), LIVE_MAX_CELLS)
        self.resolution = float(pref(job, "stock_resolution"))
        grid = HeightStock(self.stock, self.resolution, self.cells)
        self.least = LASER_SHOWN_CELLS * grid.resolution  # the narrowest a move is drawn (as a radius)
        self.rows = []  # (program line, start XYZ, end XYZ, radius) of every burning move
        self.ends = []  # (label, last layer, rows so far) at the end of each operation

    def burn(self, line, start, end, z, width):
        """Note a burning move of program line ``line`` from ``start`` to ``end`` (XY) down to ``z``, the beam
        ``width`` wide."""
        radius = max(width / 2, self.least)
        self.rows.append((line, start[0], start[1], z, end[0], end[1], z, radius))

    def end_operation(self, label, layer):
        """Note that the operation ``label`` ends here (its last layer ``layer``)."""
        self.ends.append((label, layer, len(self.rows)))

    def results(self, log=None):
        """Set ``job.material_results`` (the material before any pass and after each operation) and
        ``job.material_live`` (the material at the playback position)."""
        job = self.job
        rows = np.asarray(self.rows, np.float64).reshape(-1, 8)
        state = HeightStock(self.stock, self.resolution, self.cells)
        outputs = [MaterialOutput("Initial material", -1, state.surface(), state.resolution, state.heights.copy())]
        if len(rows) <= LASER_MATERIAL_MOVES:
            done = 0
            for label, layer, count in self.ends:
                for _, ax, ay, az, bx, by, bz, radius in rows[done:count]:
                    state.cut(np.array((ax, ay, az)), np.array((bx, by, bz)), radius)
                done = count
                surface = state.surface(LIVE_DISPLAY_CELLS)
                outputs.append(MaterialOutput(label, layer, surface, state.resolution, state.heights.copy()))
        elif log:
            log(
                f"  Laser material: {len(rows):,} burning moves; the material after each operation is not worked "
                "out above "
                f"{LASER_MATERIAL_MOVES:,} (the material at the playback position is)"
            )
        job.material_results = outputs
        job.material_live = LiveMaterial(self.stock, self.resolution, self.cells, [], rows)
