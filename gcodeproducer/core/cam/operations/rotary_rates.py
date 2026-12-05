"""RotaryRates — the feeds and limits a 4-axis pass is timed with when choosing how to cut it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RotaryRates:
    """Feeds (mm/min) and limits a 4-axis Contour pass is timed with (RotaryPartial)."""

    feed: float  # the cutting feed over the part
    plunge: float  # the plunge feed
    lead: float  # the feed of a lead-in (the lead-in feed at the full-width factor)
    rapid: float  # the rapid feed (and moves through air)
    turn: float = 0.0  # degrees a minute the rotary may turn at (0: no limit)
    max_feed: float = 0.0  # the machine's Max feed (0: no limit)
