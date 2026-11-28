"""LiveMaterial — the material as it stands at any line of the program, for the Preview's playback."""
from __future__ import annotations
import numpy as np

from .cam_constants import LIVE_CHECKPOINTS, LIVE_CHECKPOINT_BYTES, LIVE_DISPLAY_CELLS
from .height_stock import HeightStock


class LiveMaterial:
    """Height-field material replayed up to a program line.

    ``cuts`` holds every cutting sweep of the program in order, one row each:
    program line, start XYZ, end XYZ, radius (an arc is its chords; a ball
    or V cutter is a stack of inscribed cylinders, one row per cylinder).
    Material is only ever removed, so the state at a later line is the state
    at an earlier one with the rows between applied: playing forward costs
    only the new rows. Going back restarts from the nearest saved state
    before the line (``checkpoints``, taken at even spacing while the program
    is replayed once, in the compute process).

    Like the height field the planner checks moves with, this shows a flat
    column of material per grid cell: no undercuts, and no detail finer than
    the material grid. The per-operation outputs are drawn from exact sweeps
    and are finer; this one follows the playback.
    """

    def __init__(self, stock, resolution, max_cells, tabs, cuts):
        self.stock, self.resolution, self.max_cells, self.tabs = stock, resolution, max_cells, list(tabs)
        cuts = np.asarray(cuts, np.float64).reshape(-1, 8)
        self.lines = cuts[:, 0].astype(np.int64)
        self.cuts = cuts[:, 1:]
        self.checkpoints = []          # (rows applied, heights), ascending
        self._state = None
        self._done = 0                 # rows applied to the state
        self._partial = None           # (line, fraction) of the move in progress last drawn

    # ------------------------------------------------------------------ build
    def _fresh(self):
        state = HeightStock(self.stock, self.resolution, self.max_cells)
        state.tabs = list(self.tabs)
        return state

    def _apply(self, state, start, stop):
        for ax, ay, az, bx, by, bz, radius in self.cuts[start:stop]:
            state.cut(np.array((ax, ay, az)), np.array((bx, by, bz)), radius)

    def prepare(self):
        """Replay the whole program once, keeping evenly spaced states to restart from."""
        state = self._fresh()
        count = len(self.cuts)
        most = max(1, min(LIVE_CHECKPOINTS, LIVE_CHECKPOINT_BYTES//max(1, state.heights.nbytes)))
        marks = sorted({int(round(count*k/most)) for k in range(most)})
        self.checkpoints, done = [], 0
        for mark in marks:
            self._apply(state, done, mark)
            done = mark
            self.checkpoints.append((mark, state.heights.copy()))
        return self

    # ------------------------------------------------------------------- seek
    def rows_through(self, line):
        """Number of rows whose program line is at or before ``line``."""
        return int(np.searchsorted(self.lines, int(line), side='right'))

    def seek(self, line, head=None):
        """Bring the state to the end of ``line``; True if the material changed.

        head, if given, is where the tool is on the move after ``line``: that
        move's sweep is applied as far as the tool has come.
        """
        target = self.rows_through(line)
        changed = False
        # Material cannot be put back: an earlier line, or a move drawn part-way that the cursor has
        # been taken off, starts again from a saved state.
        stale = self._partial is not None and head is None and target < self.rows_through(self._partial[0])
        if self._state is None or target < self._done or stale:
            self._state = self._fresh()
            at, heights = 0, None
            for mark, saved in self.checkpoints:
                if mark <= target:
                    at, heights = mark, saved
            if heights is not None:
                self._state.heights[:] = heights
            self._done, self._partial, changed = at, None, True
        if target > self._done:
            self._apply(self._state, self._done, target)
            self._done, changed = target, True
        if head is not None and target < len(self.cuts):
            changed = self._advance_part(target, head) or changed
        return changed

    def _advance_part(self, start, head):
        """Apply the move in progress up to the tool's position; True if it cut further than before."""
        line = self.lines[start]
        stop = self.rows_through(line)
        rows = self.cuts[start:stop]
        a, b = rows[0, :3], rows[0, 3:6]
        # One straight move (all its rows share the XY of its ends): an arc's chords are left whole.
        if np.abs(rows[:, :2]-a[:2]).max() > 1e-9 or np.abs(rows[:, 3:5]-b[:2]).max() > 1e-9:
            return False
        along = b-a
        length = float(along@along)
        if length < 1e-18:
            return False
        fraction = float(np.clip(((np.asarray(head, float)-a)@along)/length, 0., 1.))
        if self._partial is not None and self._partial[0] == line and fraction <= self._partial[1]+1e-9:
            return False
        for ax, ay, az, bx, by, bz, radius in rows:
            p, q = np.array((ax, ay, az)), np.array((bx, by, bz))
            self._state.cut(p, p+(q-p)*fraction, radius)
        self._partial = (int(line), fraction)
        return True

    # ---------------------------------------------------------------- display
    @property
    def heights(self):
        return None if self._state is None else self._state.heights

    def surface(self):
        """Triangles (N, 3) of the material as it stands; the state must have been sought first."""
        if self._state is None:
            self.seek(-1)
        return self._state.surface(LIVE_DISPLAY_CELLS)

    def __getstate__(self):
        # The working state is rebuilt where it is used; only the inputs and the saved states travel.
        state = dict(self.__dict__)
        state['_state'], state['_done'], state['_partial'] = None, 0, None
        return state
