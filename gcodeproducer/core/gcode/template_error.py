"""TemplateError — gcode subsystem."""

from __future__ import annotations


class TemplateError(ValueError):
    """A start or end G-code template that cannot be rendered: unknown variable, bad expression or syntax."""

    pass
