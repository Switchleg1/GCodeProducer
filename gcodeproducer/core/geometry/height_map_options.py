"""HeightMapOptions — how an image becomes a solid: its size on the table and how high its brightness stands."""

from __future__ import annotations

from dataclasses import dataclass

from .geometry_constants import HEIGHT_MAP_CELLS


@dataclass
class HeightMapOptions:
    """The size and heights of the solid made from an image (lengths in mm)."""

    width: float = 100.0  # across the image; its height follows from the image's proportions
    relief: float = 5.0  # between the darkest and the lightest the image could hold (black and white)
    base: float = 1.0  # under the lowest point
    lighter_higher: bool = True  # white stands highest; False: black does
    cells: int = HEIGHT_MAP_CELLS  # most cells along the longer side (the image is averaged down to it)
