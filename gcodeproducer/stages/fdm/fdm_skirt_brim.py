"""FDM stage: skirt and brim (bed adhesion).

* **Skirt** - loops around the convex hull of the first layer, a set distance
  away from the part, to prime the nozzle (optionally several layers tall).
* **Brim** - loops attached to the outside of the first-layer outline to hold
  the part down.  Holes are not brimmed.

Both go round **what is printed on the bed, support included**: the stage runs
after the support stage (``after``) and takes each layer's support footprint
(``Layer.support_region``) with the model's outline. The skirt's hull holds the
support of every layer the skirt is printed on; the brim goes round the part
and the first layer's support as one shape, so no loop is laid where support
is printed. A gap between the part and its support too narrow for a brim
line from each side without the two overlapping gets none.

Both are printed before anything else on their layer and tagged ``skirt``.
"""

from __future__ import annotations

from gcodeproducer.stages.fdm.fdm_constants import FDMSKIRTBRIM_PARAMS
import math
import numpy as np
import gcodeproducer.core.geometry.kernel as geometry
from gcodeproducer.core.jobs.path import Path
from gcodeproducer.core.parameters.parameters_constants import AUTO
from gcodeproducer.core.workflows.workflows_constants import FDM
from gcodeproducer.stages.base.slice_stage import SliceStage
from shapely import BufferJoinStyle
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union


class FDMSkirtBrim(SliceStage):
    """FDM stage: skirt and brim round the first layer."""

    id = "fdm_skirt_brim"
    name = "Skirt / brim"
    description = "Bed adhesion: a skirt around the part and / or a brim attached to it."
    workflows = (FDM,)
    category = "Adhesion"
    optional = False  # always runs; Type = None turns it off
    params = FDMSKIRTBRIM_PARAMS

    after = ("fdm_support",)  # it goes round the support too

    def run(self, job, params, ctx):
        kind = params["type"]
        if kind == "none" or not job.layers:
            return "no skirt / brim"
        lw = params["line_width"]
        lw = job.line_width if lw in (0, AUTO) else float(lw)
        first = job.layers[0]
        outline = first.outline or first.contours
        support = self.support_outlines(job.layers[:1])
        on_bed = bool(outline) or bool(support)
        if not on_bed:  # model lifted off the bed, nothing under it: skirt around its lowest layer
            outline = next((layer.outline for layer in job.layers if layer.outline), [])
        outers = geometry.outer_contours([np.asarray(c, float) for c in outline if len(c) >= 3])
        if not outers and not support:
            return "model is empty"

        msgs = []
        brim_extent = 0.0
        if kind in ("brim", "both") and params["brim_width"] > 0 and not on_bed:
            msgs.append("no brim (the model does not touch the bed)")
        elif kind in ("brim", "both") and params["brim_width"] > 0:
            n = max(1, int(math.ceil(params["brim_width"] / lw)))
            gap = params["brim_gap"]
            loops = self.brim_loops(self.bed_shape(outers, support, lw + gap), n, gap, lw)
            first.paths[0:0] = [Path("skirt", r, closed=True, width=lw) for r in loops]
            brim_extent = gap + n * lw
            msgs.append(f"brim {n} loops" + (" round the part and its support" if support else ""))

        if kind in ("skirt", "both"):
            layers = job.layers[: params["skirt_height"]]
            hull = geometry.convex_hull(np.concatenate([*outers, *self.support_outlines(layers)]))
            if len(hull) >= 3:
                base = brim_extent + params["skirt_distance"]
                rings = []
                for k in range(params["skirt_loops"]):
                    got = geometry.offset(hull, base + lw * (0.5 + k))
                    if got:
                        rings.append(got[0])
                rings = list(reversed(rings))  # outermost first
                for layer in layers:
                    layer.paths[0:0] = [Path("skirt", r.copy(), closed=True, width=lw) for r in rings]
                msgs.append(f"skirt {len(rings)} loops x {min(params['skirt_height'], len(job.layers))} layers")
        return ", ".join(msgs) or "nothing generated"

    @staticmethod
    def support_outlines(layers):
        """The outer outlines ((N, 2) each) of the support printed on ``layers``: holes in it are not kept (as a
        model's are not brimmed).

        A layer's support footprint is the grid cells its lines are laid in: a line's edge may lie up to half its
        width outside them, so the footprint is taken that much larger.
        """
        outlines = []
        for layer in layers:
            if layer.support_region is None:
                continue
            half = max((p.width for p in layer.paths if p.feature.startswith("support")), default=0.0) / 2
            region = layer.support_region.shape().buffer(half, join_style=BufferJoinStyle.mitre)
            for piece in getattr(region, "geoms", [region]):
                if piece.geom_type == "Polygon" and not piece.is_empty:
                    outlines.append(np.asarray(piece.exterior.coords, float)[:-1, :2])
        return outlines

    @staticmethod
    def bed_shape(outers, support, reach):
        """What the brim goes round: the first layer's parts as a whole and, with them, the support printed on it.

        The brim goes round the first layer as a whole: parts (or teeth) closer together than the brim is wide
        share its loops instead of each getting rings that cross the others. Where support stands within twice
        ``reach`` (a line width and the brim's gap) of a part, the gap between them belongs to the shape: a brim
        line from each side would overlap there.
        """
        part = unary_union([Polygon(c).buffer(0) for c in outers])
        if not support:
            return part
        beside = unary_union([Polygon(c).buffer(0) for c in support])
        between = part.buffer(2 * reach).intersection(beside.buffer(2 * reach))
        return unary_union([part, beside, between])

    @staticmethod
    def brim_loops(shape, n, gap, lw):
        """``n`` brim loops round ``shape``, outermost first (to finish next to the part). Each loop is the true
        offset of the shape, so the innermost touches the outer wall."""
        loops = []
        for k in reversed(range(n)):
            grown = shape.buffer(gap + lw * (0.5 + k), join_style=BufferJoinStyle.round, quad_segs=8)
            for g in sorted(getattr(grown, "geoms", [grown]), key=lambda g: -g.area):
                if g.geom_type != "Polygon" or g.is_empty:
                    continue
                g = orient(g, 1.0)
                # Rings inside the grown outline lie between parts: brim there too.
                for ring in (g.exterior, *g.interiors):
                    loop = np.asarray(ring.coords, float)[:-1]
                    if len(loop) >= 3:
                        loops.append(loop)
        return loops
