"""Compatibility exports. Implementation: gcodeproducer.gui.messages.popup."""

from gcodeproducer.gui.messages.messages_constants import LEVEL_COLORS
from gcodeproducer.gui.messages.messages_panel import MessagesPanel
from gcodeproducer.gui.messages.popup import show_message

__all__ = [
    "LEVEL_COLORS",
    "MessagesPanel",
    "show_message",
]
