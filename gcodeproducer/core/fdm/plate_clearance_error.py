"""Clearance failures that prevent printing one object at a time."""


class PlateClearanceError(ValueError):
    """No print order clears the finished objects, or the printer measurements are missing."""
