"""Canonical feature types plus shared annotation helpers used by readers."""

from __future__ import annotations

from gcodeproducer.core.gcode.gcode_constants import (
    FEATURE_LABELS,
    _FEATURE_COLORS,
)
import colorsys
import hashlib


def feature_label(fid: str) -> str:
    """The display name of a feature id."""
    return FEATURE_LABELS.get(fid, fid)


def feature_color(fid: str) -> tuple:
    """The RGB colour of a feature; a stable generated one for names without a fixed colour."""
    c = _FEATURE_COLORS.get(fid)
    if c is not None:
        return c
    # stable colour for dynamic names (e.g. CAM operation names)
    h = int(hashlib.md5(fid.encode("utf-8")).hexdigest()[:8], 16)
    hue = (h % 360) / 360.0
    return colorsys.hsv_to_rgb(hue, 0.65, 0.95)
