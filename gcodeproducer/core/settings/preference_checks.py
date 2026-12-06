"""PreferenceChecks — how a stored preference is made a valid value of its type (``preferences.validated``)."""

from __future__ import annotations

from gcodeproducer.core.settings.settings_constants import COLOR_PATTERN


class PreferenceChecks:
    """One method per preference type (settings_constants.PREFERENCE_CHECKS): ``(param, stored value)`` -> the
    value used, the default where the stored one cannot be."""

    @staticmethod
    def as_bool(p, v):
        """Yes or no."""
        return p.coerce(v)

    @staticmethod
    def as_number(p, v):
        """A number within the parameter's range (whole for an int)."""
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = p.default
        if v != v:  # NaN
            v = p.default
        if p.min is not None:
            v = max(p.min, v)
        if p.max is not None:
            v = min(p.max, v)
        return int(v) if p.type == "int" else v

    @staticmethod
    def as_choice(p, v):
        """One of the parameter's choices."""
        try:
            return p.coerce(v)
        except (TypeError, ValueError):
            return p.default

    @staticmethod
    def as_color(p, v):
        """A #rrggbb colour."""
        text = str(v).strip().lower()
        return text if COLOR_PATTERN.fullmatch(text) else p.default
