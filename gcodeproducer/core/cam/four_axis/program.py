"""How a 4-axis move is written: the same two functions as each kind of work's program part.

``move_words`` gives the axes that move (every axis on a rapid), ``rate_text`` its F. Used by the CAM program
writer (CAMEmit) for every move that turns the stock; three-axis moves have their own (core.cam.three_axis.program).
"""

from __future__ import annotations

from gcodeproducer.core.gcode.number_text import format_number


def move_words(segment):
    """(words, a line of its own, the modal feed is then unknown) of a 4-axis move (a MotionSegment with ``turn``):
    G0 or G1, then X, Y, Z and the turning axis where they move; a rapid is a line of its own. A rapid states
    every axis, as a three-axis rapid states X and Y: after a tool change (or at the start of the file for the next
    tool) the machine may not be where the last move left it; and its rate when timed at one."""
    letter, before, after = segment.turn
    start, end = segment.start, segment.end
    rapid = segment.phase == "rapid"
    words = "G0" if rapid else "G1"
    for k, name in enumerate("XYZ"):
        if rapid or abs(end[k] - start[k]) > 1e-9:
            words += f" {name}{format_number(end[k], 3)}"
    if rapid or abs(after - before) > 1e-9:
        words += f" {letter}{format_number(after, 3)}"
    if rapid and segment.rate:
        words += f" F{format_number(segment.rate, 1)}"
    return words, rapid, rapid


def rate_text(rate):
    """The F of a turning move: not a speed along XYZ, and it may be a small number, so to three places."""
    return format_number(rate, 4 if rate < 1 else 3)
