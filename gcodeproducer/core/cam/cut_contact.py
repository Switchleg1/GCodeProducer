"""The one measurement of how a moving cutter meets material.

Everything that asks "how hard is this move cutting" asks it here: the
Adaptive fronts and their wall passes (which are held to a limit), the feed
planner (which names the band and the cutting hand of every move), and the
audit tool that replays a finished program.

**What is measured.** The cutter is a circle moving along a heading. It has
swept everything behind it, so only the half of its edge that faces forward
can touch material. On that half:

- the *contact angle* is how much of the edge is in material, in degrees;
- the *width* is how far across the cutter, square to its travel, the touched
  edge reaches, as a share of the diameter. A straight cut of radial depth a
  has width a/2r; a slot has 1;
- *left* and *right* are the parts of that width either side of the travel,
  in mm. Material on the right of the travel is a climb cut (M3 spindle).

The width is what the feed bands and the Adaptive limit are both stated in.

**Two evaluators, one definition.** Material kept as polygons at one depth is
measured exactly, from where the cutter circle crosses the outline
(:func:`chunk_contact`, :func:`path_contact`). Material kept as a height field
is measured by testing points along the same half of the edge
(:func:`grid_contact`). ``tests/test_cut_contact.py`` holds the two to the
same answers on the same cuts.
"""

import math

import numpy as np
from shapely import contains_xy
from shapely.geometry import LineString, box

from gcodeproducer.core.geometry.polygon_parts import polygons
from .cam_constants import CONTACT_ARC_SAMPLES, CONTACT_CHUNK, CONTACT_FLOOR, CONTACT_STEP_SHARE


def chunk_contact(chunk, stock, radius, step, *, widths=None, sides=None):
    """Contact angle in degrees at each sample along a short stretch of path: (angles, distances).

    widths, if a list, receives the engaged width at each sample, as a share of
    the cutter diameter: how far across the cutter, square to its travel, the
    material it touches reaches. A straight cut of radial depth a has width
    a/2r; a slot has 1. A thin crescent deep in a corner has a large angle but
    a small width. sides, if a list, receives two arrays: how much of that
    width lies left and right of the travel, as shares of the cutter radius
    (together twice the width).

    stock is the material before this stretch. The cutter has swept
    everything behind it, so only the half of its edge facing forward can
    touch material; that half is measured against stock, and the path's own
    sweep never has to be subtracted sample by sample. The window reaches a
    little past the half, by the angle the previous sample's disc leaves
    uncovered, which is what a replay that subtracts each step would see. This
    holds where the path turns no tighter than the cutter radius; a tighter
    turn reads high, never low. hsm_contact_replay.indexed_contact is the
    reference this is checked against.
    """
    poses, headings, lengths = [], [], []
    for start, end in zip(chunk, chunk[1:]):
        span = math.dist(start, end)
        if not span:
            continue
        count = math.ceil(span / step)
        heading = math.atan2(end[1] - start[1], end[0] - start[0])
        for k in range(1, count + 1):
            t = k / count
            poses.append((start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t))
            headings.append(heading)
            lengths.append(span / count)
    angles = np.zeros(len(poses))
    if widths is not None:
        widths[:] = [0.0] * len(poses)
    if sides is not None:
        sides[:] = [np.zeros(len(poses)), np.zeros(len(poses))]
    if stock.is_empty or not poses:
        return angles.tolist(), lengths
    a, b = [], []
    for part in polygons(stock):
        for ring in (part.exterior, *part.interiors):
            coords = np.asarray(ring.coords)[:, :2]
            a.append(coords[:-1])
            b.append(coords[1:])
    if not a:
        return angles.tolist(), lengths
    a, b = np.concatenate(a), np.concatenate(b)
    delta = (b - a) / radius
    norm2 = (delta * delta).sum(axis=1)
    a, delta, norm2 = a[norm2 > 0], delta[norm2 > 0], norm2[norm2 > 0]
    centres, heading = np.asarray(poses), np.asarray(headings)
    half = math.pi / 2 + np.arcsin(np.minimum(1.0, np.asarray(lengths) / (2 * radius)))
    # Every sample against every edge at once: where the cutter circle crosses the stock outline.
    p = (a[None, :, :] - centres[:, None, :]) / radius
    t = -(p * delta[None, :, :]).sum(axis=2) / norm2[None, :]
    closest = p + t[:, :, None] * delta[None, :, :]
    h2 = 1.0 - (closest * closest).sum(axis=2)
    reach = np.sqrt(np.maximum(0.0, h2) / norm2[None, :])
    sample, angle = [np.arange(len(poses)), np.arange(len(poses))], [-half, half]
    for sense in (-1, 1):
        at = t + sense * reach
        on = (h2 >= -1e-12) & (at >= -1e-12) & (at <= 1.0 + 1e-12)
        rows, cols = np.nonzero(on)
        q = p[rows, cols] + np.clip(at[rows, cols], 0.0, 1.0)[:, None] * delta[cols]
        phi = (np.arctan2(q[:, 1], q[:, 0]) - heading[rows] + math.pi) % math.tau - math.pi
        inside = np.abs(phi) < half[rows]
        sample.append(rows[inside])
        angle.append(phi[inside])
    sample, angle = np.concatenate(sample), np.concatenate(angle)
    order = np.lexsort((angle, sample))
    sample, angle = sample[order], angle[order]
    # Between neighbouring crossings the edge is either all in stock or all out: test the middle.
    pair = (sample[1:] == sample[:-1]) & (angle[1:] - angle[:-1] > 1e-12)
    owner, lo, hi = sample[:-1][pair], angle[:-1][pair], angle[1:][pair]
    middle = heading[owner] + (lo + hi) / 2
    inside = contains_xy(
        stock, centres[owner, 0] + radius * np.cos(middle), centres[owner, 1] + radius * np.sin(middle)
    )
    np.add.at(angles, owner[inside], np.degrees((hi - lo)[inside]))
    if widths is not None or sides is not None:
        # Across the cutter: sin of the angle from the heading. Over each touched stretch of edge the
        # extremes are at its ends, or at a quarter turn either side where the stretch passes one.
        owner, lo, hi = owner[inside], lo[inside], hi[inside]
        top = np.maximum(np.sin(lo), np.sin(hi))
        top = np.where((lo < math.pi / 2) & (hi > math.pi / 2), 1.0, top)
        low = np.minimum(np.sin(lo), np.sin(hi))
        low = np.where((lo < -math.pi / 2) & (hi > -math.pi / 2), -1.0, low)
        high = np.full(len(poses), -np.inf)
        least = np.full(len(poses), np.inf)
        np.maximum.at(high, owner, top)
        np.minimum.at(least, owner, low)
        touched = np.isfinite(high)
        high, least = np.where(touched, high, 0.0), np.where(touched, least, 0.0)
        if widths is not None:
            widths[:] = ((high - least) / 2).tolist()
        if sides is not None:
            sides[:] = [np.maximum(high, 0) - np.maximum(least, 0), np.minimum(high, 0) - np.minimum(least, 0)]
    return angles.tolist(), lengths


def path_contact(points, closed, material, radius, step=None):
    """Peak contact of each segment of a path through polygon material: (left, right, width, lengths).

    material is the stock before the path. left and right are in mm, width is
    the share of the diameter (the engagement), lengths the segment lengths.
    A segment that only grazes material reads CONTACT_FLOOR, never air: an
    air move may be made at any feed.
    """
    p = np.asarray(points, float)[:, :2]
    q = np.vstack((p, p[0])) if closed else p
    a, b = q[:-1], q[1:]
    lengths = np.linalg.norm(b - a, axis=1)
    left, right, width = np.zeros(len(a)), np.zeros(len(a)), np.zeros(len(a))
    if material.is_empty or not len(a):
        return left, right, width, lengths
    step = radius * CONTACT_STEP_SHARE if step is None else step
    reach = radius + 0.01
    first = 0
    while first < len(a):
        # A stretch of whole segments about CONTACT_CHUNK long, measured against the stock near it only.
        last, span = first, lengths[first]
        while last + 1 < len(a) and span + lengths[last + 1] <= CONTACT_CHUNK:
            last += 1
            span += lengths[last]
        chunk = q[first : last + 2]
        lo, hi = chunk.min(axis=0) - reach, chunk.max(axis=0) + reach
        local = material.intersection(box(lo[0], lo[1], hi[0], hi[1]))
        if not local.is_empty:
            across, sides = [], []
            chunk_contact(chunk.tolist(), local, radius, step, widths=across, sides=sides)
            at = 0
            for i in range(first, last + 1):
                count = math.ceil(lengths[i] / step) if lengths[i] else 0
                if count:
                    peak = at + int(np.argmax(across[at : at + count]))
                    width[i] = across[peak]
                    left[i], right[i] = sides[0][peak] * radius, sides[1][peak] * radius
                at += count
        first = last + 1
    for i in np.flatnonzero((width <= 1e-6) & (lengths > 1e-9)):
        # A polygonal buffer is inscribed in the true round end cap, so an empty overlay cannot
        # certify air: test the centreline distance first, allowing for 0.001 mm rounding of both sweeps.
        line = LineString((a[i], b[i]))
        if line.distance(material) > radius + 0.002:
            continue
        fresh = material.intersection(line.buffer(radius)).area
        width[i] = max(CONTACT_FLOOR, min(1.0, fresh / (2 * radius * lengths[i])))
        left[i] = right[i] = width[i] * radius
    return left, right, np.clip(width, 0, 1), lengths


def grid_contact(a, b, radius, occupied):
    """Peak contact of one move over height-field material: (left mm, right mm, width share, angle degrees).

    occupied(x, y, t) says, for arrays of points and of how far along the
    move (0 to 1) the cutter is when it reaches them, whether material stands
    there above the cutter's tip. The move is sampled every CONTACT_STEP_SHARE
    of the radius; at each sample CONTACT_ARC_SAMPLES points along the forward
    half of the edge are tested, each standing for the stretch of edge half a
    spacing either side of it.
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    delta = b[:2] - a[:2]
    distance = float(np.hypot(*delta))
    if distance < 1e-9:
        return 0.0, 0.0, 0.0, 0.0
    count = math.ceil(distance / (radius * CONTACT_STEP_SHARE))
    t = np.arange(1, count + 1) / count
    heading = math.atan2(delta[1], delta[0])
    half = math.pi / 2 + math.asin(min(1.0, distance / count / (2 * radius)))
    pad = half / CONTACT_ARC_SAMPLES
    phi = (np.arange(CONTACT_ARC_SAMPLES) + 0.5) * 2 * pad - half
    centres = a[:2] + t[:, None] * delta
    x = centres[:, :1] + radius * np.cos(heading + phi)[None, :]
    y = centres[:, 1:] + radius * np.sin(heading + phi)[None, :]
    hit = occupied(x, y, np.broadcast_to(t[:, None], x.shape))
    if not hit.any():
        return 0.0, 0.0, 0.0, 0.0
    quarter = math.pi / 2
    # Across the cutter: sin of the angle from the heading, a quarter turn either side being the extremes.
    top = np.where(phi + pad > quarter, 1.0, np.sin(np.minimum(phi + pad, quarter)))
    low = np.where(phi - pad < -quarter, -1.0, np.sin(np.maximum(phi - pad, -quarter)))
    high = np.where(hit, top[None, :], -np.inf).max(axis=1)
    least = np.where(hit, low[None, :], np.inf).min(axis=1)
    touched = np.isfinite(high)
    high, least = np.where(touched, high, 0.0), np.where(touched, least, 0.0)
    k = int(np.argmax(high - least))
    left = (max(high[k], 0.0) - max(least[k], 0.0)) * radius
    right = (min(high[k], 0.0) - min(least[k], 0.0)) * radius
    angle = float(np.degrees(hit.sum(axis=1).max() * 2 * pad))
    return float(left), float(right), float((high[k] - least[k]) / 2), angle
