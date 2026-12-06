"""EngagementPass — one operation's paths oriented and annotated against the material they remove, in order.

Measurement is the material model's planar sampler; classification is the shared EngagementModel used by every
operation and the XYZ sampler. See ``engagement.plan_engagement``, which runs one.
"""

from __future__ import annotations

from collections import Counter
import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import (
    ADAPTIVE_ENGAGEMENT_BATCH_DIAMETERS,
    SLOT_ADVANCE_REACH,
    SLOT_ADVANCE_SAMPLES,
    SLOT_ADVANCE_SHARE,
)
from gcodeproducer.core.cam.paths import direction_for
from gcodeproducer.core.cam.planner.engagement_model import EngagementModel
from gcodeproducer.core.cam.planner.material_model import MaterialModel
from gcodeproducer.core.cam.planner.planar_sampler import PlanarSampler
from gcodeproducer.core.jobs.cut_condition import CutCondition


def side_of(points, closed, others):
    """Which side of a path other points lie on: positive left of its travel, negative right, 0 unclear."""
    q = np.vstack((points, points[0])) if closed else np.asarray(points, float)
    a, b = q[:-1], q[1:]
    d = b - a
    size = np.einsum("ij,ij->i", d, d)
    keep = size > 1e-18
    a, d, size = a[keep], d[keep], size[keep]
    if not len(a) or not len(others):
        return 0.0
    sample = others[np.linspace(0, len(others) - 1, min(len(others), SLOT_ADVANCE_SAMPLES), dtype=int)]
    votes = 0.0
    for point in sample:
        w = point - a
        t = np.clip(np.einsum("ij,ij->i", w, d) / size, 0, 1)
        off = w - t[:, None] * d
        k = int(np.argmin(np.einsum("ij,ij->i", off, off)))
        cross = d[k, 0] * off[k, 1] - d[k, 1] * off[k, 0]
        if abs(cross) > 1e-9:
            votes += 1.0 if cross > 0 else -1.0
    return votes / len(sample) if abs(votes) > SLOT_ADVANCE_SHARE * len(sample) else 0.0


class EngagementPass:
    """Walks an operation's paths in order: links each to the one before where it may stay down, measures it
    against what is left, turns it to cut with the hand asked for, classifies its moves, and takes what it cuts
    out of the material the later paths are measured against (see ``engagement.plan_engagement``)."""

    def __init__(self, job, operation, tool, log=None, floor=None, skin=0.0):
        self.job, self.operation, self.log, self.floor, self.skin = job, operation, log, floor, skin
        self.model = EngagementModel(operation, tool, job.machine)
        self.radius = float(self.model.tool.get("diameter", 0)) / 2
        if self.radius <= 0 or not math.isfinite(self.radius):
            raise ValueError("Engagement estimation requires a positive tool diameter")
        self.mode = direction_for(job, operation) if operation.kind in ("pocket", "profile") else None
        slot = float(self.model.machine.get("slot_engagement_threshold", 95)) / 100
        self.slot_limit = slot - 1e-9
        self.totals = Counter()
        self.flipped = self.slots = self.handed = self.conflicts = 0
        self.warnings = []
        self.sampler = None
        # Material for choosing the cutting hand of paths that follow the surface. They are kept out of the main
        # sampler (it must not certify later air moves through what they did not clear at the floor), but each
        # one has cut its own band beside the next: measured against the main sampler, every following ring read
        # as a full slot and kept whatever hand it was planned with.
        self.hand = None

    def run(self, paths, initial_material=None):
        """Plan ``paths`` (in place) starting from ``initial_material``: the warnings."""
        stock = getattr(self.job.cam_setup, "stock", None)
        allocated = stock is not None and stock.allocated
        if initial_material is None and not allocated and self.log:
            self.log("  engagement uses a conservative XY blank estimate (stock not allocated)")
        points = np.concatenate([np.asarray(p.points)[:, :2] for p in paths]) if paths else np.zeros((1, 2))
        self.sampler = MaterialModel(self.job, stock).planar_sampler(
            material=initial_material, fallback_points=points, radius=self.radius
        )
        previous = None
        for index, path in enumerate(paths):
            following = paths[index + 1] if index + 1 < len(paths) else None
            previous = self.path(path, previous, following)
        self.report()
        return self.warnings

    # ------------------------------------------------------------------ one path
    def path(self, path, previous, following):
        """Plan one path after the one that ended at ``previous``; where it ends."""
        operation, sampler = self.operation, self.sampler
        full = np.asarray(path.points, float)
        p = full[:, :2]  # measured in plan; a path that follows the surface keeps its own Z
        self.link(path, previous, p)
        spiral = operation.strategy == "adaptive" and not path.closed
        # A lifted pass does not clear its XY projection at the nominal floor.
        # Without depth-resolved history, never use it to certify a later air move.
        lifted = full.shape[1] == 3
        if lifted and self.hand is None:
            self.hand = PlanarSampler(sampler.material)
        measurer = self.hand if lifted else sampler
        measured = self.measure(p, path.closed, spiral, lifted, measurer)
        full, p, measured, neutral, desired = self.orient(path, (full, p, measured), spiral, measurer, following)
        self.slots += int(neutral)
        path.moves.conditions = self.model.classify(*measured[:3], neutral=neutral)
        self.totals.update(c.regime for c in path.moves.conditions)
        if desired in ("climb", "conventional") and not neutral:
            self.mark_conflicts(path, measured, desired)
        self.clear(path, full, p, spiral, lifted)
        loop = np.vstack((p, p[0])) if path.closed else p
        return loop[-1]

    def link(self, path, previous, p):
        """Keep the path's stay-down link to the one before where it is still valid and cuts as asked."""
        path.link_condition = None
        if path.stay_down and (
            previous is None
            or path.stay_down_from is None
            or not np.allclose(previous, path.stay_down_from, atol=1e-7, rtol=0)
        ):
            path.stay_down = False
            path.stay_down_from = None
        condition = None
        if previous is not None and path.stay_down:
            condition = self.measure_link(np.array([previous, p[0]]))
            if not self.allowed(condition):
                condition = None
        path.stay_down = condition is not None
        path.stay_down_from = tuple(previous) if path.stay_down else None
        if condition is not None:
            path.link_condition = condition
            self.sampler.remove_path(np.array([previous, p[0]]), False, self.radius)
            self.totals[condition.regime] += 1

    def measure_link(self, link):
        """The cut condition of a stay-down link."""
        left, right, engagement, _ = self.sampler.measure_path(link, False, self.radius)
        condition = self.model.classify(left, right, engagement)[0]
        if condition.hand == "mixed":
            # A balanced frontal entry has no unique climb/conventional hand.
            condition = CutCondition(condition.engagement, condition.regime, "neutral", condition.feed_factor)
        return condition

    def allowed(self, condition):
        """Whether a link cuts with the hand asked for (or none)."""
        return self.mode not in ("climb", "conventional") or condition.hand in (self.mode, "air", "neutral")

    def measure(self, p, closed, spiral, lifted, measurer):
        """(left, right, engagement, lengths) of each move of the path. An adaptive spiral is measured in short
        stretches against the stock left by its earlier turns, rather than the whole uncut pocket as a slot."""
        sampler, radius = self.sampler, self.radius
        if not (spiral and len(p) > 1 and not lifted):
            return measurer.measure_path(p, closed, radius)
        distance = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        bands = np.floor(distance / (2 * radius * ADAPTIVE_ENGAGEMENT_BATCH_DIAMETERS))
        limits = np.r_[0, np.flatnonzero(np.diff(bands[:-1]) > 0) + 1, len(p) - 1]
        measured = [[], [], [], []]
        for a, b in zip(limits, limits[1:]):
            stretch = p[a : b + 1]
            for values, part in zip(measured, sampler.measure_path(stretch, False, radius)):
                values.append(part)
            sampler.remove_path(stretch, False, radius)
        return [np.concatenate(parts) for parts in measured]

    def orient(self, path, shape, spiral, measurer, following):
        """Turn the path round where it would cut the other hand: (points, plan points, measurement, whether it
        is a full-width cut, the hand it was to cut with)."""
        full, p, measured = shape
        operation, mode = self.operation, self.mode
        left, right, engagement, lengths = measured
        neutral = float(lengths[engagement >= self.slot_limit].sum()) >= 0.75 * max(float(lengths.sum()), 1e-12)
        active = (engagement > 1e-6) & (engagement < self.slot_limit)
        vote = float(((right - left) * lengths * active).sum())
        desired = mode
        both_ways = spiral or (mode == "meander" and not path.closed and operation.strategy in ("raster_x", "raster_y"))
        if mode == "meander" and not neutral and abs(vote) > 1e-9 and not both_ways:
            # (An adaptive chain, or Meander raster lines, are cut both ways by design: nothing to alternate.)
            desired = "climb" if self.handed % 2 == 0 else "conventional"
        if neutral and mode in ("climb", "conventional") and not spiral and len(p) > 1:
            vote = self.advance_side(path, p, measurer, following)
        if mode and (not neutral or mode in ("climb", "conventional")) and abs(vote) > 1e-9:
            reverse = (desired == "climb" and vote < 0) or (desired == "conventional" and vote > 0)
            # A spiral must enter at its already chosen inner start, not run wall-in.
            if reverse and not spiral:
                full = np.vstack((full[0], full[:0:-1])) if path.closed else full[::-1].copy()
                path.points = full
                p = full[:, :2]
                if not path.closed:
                    path.stay_down = False
                    path.stay_down_from = None
                    path.link_condition = None
                measured = measurer.measure_path(p, path.closed, self.radius)
                self.flipped += 1
            self.handed += 1
        return full, p, measured, neutral, desired

    def advance_side(self, path, p, measurer, following):
        """A full-width cut has stock on both flanks, so its own engagement names no hand. It is the first move of
        an advance, though: cut it as the passes that follow will be cut, with the stock still to be taken (the
        side it advances into) on the climb side. The vote for that side."""
        wide = measurer.measure_path(p, path.closed, SLOT_ADVANCE_REACH * self.radius)
        beside = float(((wide[1] - wide[0]) * wide[3]).sum())
        total = float(((wide[1] + wide[0]) * wide[3]).sum())
        if abs(beside) <= SLOT_ADVANCE_SHARE * max(total, 1e-12):
            # Stock on both sides alike (a wall of the part on one): go by where the next path lies.
            beside = (
                -side_of(p, path.closed, np.asarray(following.points, float)[:, :2]) if following is not None else 0.0
            )
        return beside

    def mark_conflicts(self, path, measured, desired):
        """Where material switches sides along a path, mark the moves that cut the other hand as conflicts."""
        checked = [(c, d) for c, d in zip(path.moves.conditions, measured[3]) if c.hand not in ("neutral", "air")]
        wrong = sum(d for c, d in checked if c.hand != desired)
        if wrong <= 0.02 * max(sum(d for _, d in checked), 1e-12):
            return
        path.moves.conditions = [
            CutCondition(
                c.engagement, c.regime, c.hand, c.feed_factor, conflict=c.hand not in ("neutral", "air", desired)
            )
            for c in path.moves.conditions
        ]
        self.conflicts += sum(c.conflict for c in path.moves.conditions)
        message = (
            f"{self.operation.name}: local material switches sides along a path; "
            f"not every non-slot segment can remain {desired}. "
            f"Segments cutting the other hand are highlighted as Conflict."
        )
        if message not in self.warnings:
            self.warnings.append(message)

    def clear(self, path, full, p, spiral, lifted):
        """Take what the path cut out of the material the later paths are measured against."""
        sampler, radius, hand = self.sampler, self.radius, self.hand
        if not spiral or len(p) < 2:
            if not lifted:
                sampler.remove_path(p, path.closed, radius)
            elif self.floor is not None:
                # (A closed path's last side, back to its first point, is a side like the others.)
                around = np.vstack((full, full[:1])) if path.closed else full
                low = around[:, 2] <= self.floor + max(float(self.skin), 1e-6)
                both = low[:-1] & low[1:]
                edges = np.flatnonzero(np.diff(np.r_[False, both, False].astype(int)))
                for first, last in zip(edges[::2], edges[1::2]):
                    sampler.remove_path(around[first : last + 1, :2], False, radius)
            if hand is not None:
                hand.remove_path(p, path.closed, radius)
        elif hand is not None:
            hand.remove_path(p, path.closed, radius)

    def report(self):
        """Log what was reversed and how the moves cut."""
        log, totals = self.log, self.totals
        if not log:
            return
        log(
            f"  {self.operation.name}: remaining-material direction, {self.flipped} paths reversed; "
            f"{self.slots} full-slot/neutral paths (do not choose cutting hand)"
        )
        log(
            "  engagement moves: "
            + ", ".join(f"{k}={totals[k]}" for k in ("slot", "high", "cut", "hsm", "air"))
            + (f", conflict segments={self.conflicts}" if self.conflicts else "")
        )
        for warning in self.warnings:
            log("ENGAGEMENT WARNING: " + warning)
