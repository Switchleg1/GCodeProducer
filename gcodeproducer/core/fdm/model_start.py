"""The boundary between two objects in a sequential print."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelStart:
    """First layer of a model: its list number, layer count and transfer height (no transfer for the first)."""

    number: int
    count: int
    travel_z: float | None
