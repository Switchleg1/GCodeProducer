"""How a three-axis move is written: the same two functions as each kind of work's program part.

``move_words`` gives a move's words and whether it is written as a line of its own (a rapid, or a travel across
at the rapid rate), ``rate_text`` its F. Used by the CAM program writer (CAMEmit); 4-axis moves have their own
(core.cam.four_axis.program).
"""

from __future__ import annotations

import numpy as np

from gcodeproducer.core.gcode.number_text import format_number


def move_words(segment):
    """(words, a line of its own, the modal feed is then unknown) of a three-axis move (a MotionSegment): a rapid
    across states X, Y and the rate it is timed at, one up or down only Z; a travel across is a G1 at its rate;
    any other move is G1 with the axes that move (its F is the writer's, modal)."""
    start, end = segment.start, segment.end
    across = float(np.linalg.norm(end[:2] - start[:2])) > 1e-9
    xy = f"X{format_number(end[0], 3)} Y{format_number(end[1], 3)}"
    if segment.phase == "rapid":
        if across:
            return f"G0 {xy} F{format_number(segment.rate, 1)}", True, True
        return f"G0 Z{format_number(end[2], 3)}", True, False
    if segment.phase == "travel":
        return f"G1 {xy} F{format_number(segment.rate, 1)}", True, True
    words = "G1" + (f" {xy}" if across else "")
    if abs(end[2] - start[2]) > 1e-9:
        words += f" Z{format_number(end[2], 3)}"
    return words, False, False


def rate_text(rate):
    """The F of a three-axis move: to 0.1 mm/min, finer below 1."""
    return format_number(rate, 4 if rate < 1 else 1)
