"""Shared scalar conversions for forms, CLI values and preferences."""

from .parameters_constants import TRUE_STRINGS


def coerce_bool(value) -> bool:
    """A setting read as a boolean: strings by their meaning ('1', 'true', 'yes', 'on'), anything else by truth."""
    return value.strip().lower() in TRUE_STRINGS if isinstance(value, str) else bool(value)
