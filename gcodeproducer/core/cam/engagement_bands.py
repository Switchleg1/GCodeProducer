"""From a measured width to a band, a cutting hand and a feed factor.

The measurement itself is :mod:`gcodeproducer.core.cam.cut_contact`; these
are the thresholds and overrides applied to it, the same for every move.
"""

from __future__ import annotations

import math

import numpy as np

from gcodeproducer.core.cam.cam_constants import FEED_FIELDS


def engagement_band(value, machine=None):
    """Machine-set radial bands; no automatic chip-thinning speed increase."""
    if value <= 1e-6:
        return "air"
    percent = round(float(np.clip(value, 0, 1)) * 100, 6)
    low = float(machine.get("hsm_engagement_threshold", 15)) if machine else 15
    high = float(machine.get("high_engagement_threshold", 80)) if machine else 80
    slot = float(machine.get("slot_engagement_threshold", 95)) if machine else 95
    if not 0 < low < high < slot <= 100:
        raise ValueError("Engagement boundaries must satisfy 0 < HSM < High < Slot <= 100")
    if percent >= slot:
        return "slot"
    if percent > high:
        return "high"
    if percent >= low:
        return "cut"
    return "hsm"


def feed_factor(regime, operation, tool, machine=None):
    """Feed multiplier of a band: the operation's override, else the tool's or the machine's."""
    if regime == "air":
        return 1.0
    regime = {"low": "hsm", "standard": "cut"}.get(regime, regime)
    field, default = FEED_FIELDS[regime]
    override = float(getattr(operation, field, 0) or 0)
    inherited = (
        machine.get(field, default) if machine is not None and regime in ("slot", "high") else tool.get(field, default)
    )
    percent = override if override else float(inherited)
    if not math.isfinite(percent) or not 0 < percent <= 300:
        raise ValueError(f"{field} must be 1–300% (operation 0 inherits tool)")
    return percent / 100


def cutting_hand(left, right, engagement, machine=None):
    """Which hand a move cuts with, from the width either side of its travel."""
    if engagement <= 1e-6:
        return "air"
    if engagement_band(engagement, machine) == "slot":
        return "neutral"
    difference = right - left
    if abs(difference) <= 0.2 * max(left + right, 1e-12):
        return "mixed"
    # M3 spindle: uncut material on the right of tool travel is climb.
    return "climb" if difference > 0 else "conventional"
