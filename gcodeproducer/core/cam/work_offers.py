"""What each kind of work offers: its operation kinds and their cutting strategies, read from one set of tables,
and which kind of work (WorkMode) a setup's flags make.

A setup is one kind of work (``CAMSetup.work``): "cam" (three axes, one side
or two), "cam4" (the stock turns), "laser" or "laser4". The tables in
``cam_constants`` say what each has (KINDS_OF, STRATEGIES_OF) and what it is
called (WORK_MODES, STRATEGY_LABELS). The editor fills its lists from here
and the planners refuse from here, so a list and a refusal cannot disagree.
"""

from __future__ import annotations

from .cam_constants import (
    KIND_LABELS,
    KINDS_OF,
    ROTARY_AXES,
    STRATEGIES_OF,
    STRATEGY_LABELS,
    WORK_MODES,
)


def mode_of(laser, turning, two_sided):
    """The kind of work (WORK_MODES) whose setup is laser work or not, turning or not, two-sided or not."""
    flags = (bool(laser), bool(turning), bool(two_sided))
    return next(mode for mode in WORK_MODES.values() if mode.flags() == flags)


def kinds(work):
    """The operation kinds ``work`` has, in the order they are listed."""
    return KINDS_OF[work]


def strategies(work, kind):
    """The cutting strategies ``work`` cuts an operation of ``kind`` with, in the order they are listed (none for
    a kind without any)."""
    return STRATEGIES_OF.get((work, kind), ())


def strategy_label(strategy, rotary=""):
    """A strategy's name as shown: the turning axis ('a' or 'b') names the ones round and along it."""
    letter, along = ROTARY_AXES.get(rotary, ("A", 0))
    return STRATEGY_LABELS[strategy].format(axis=letter, along="XY"[along])


def strategy_choices(work, kind, rotary=""):
    """(label, strategy) of each strategy ``work`` offers an operation of ``kind``, for a list to choose from."""
    return [(strategy_label(strategy, rotary), strategy) for strategy in strategies(work, kind)]


def check_offered(op, work, rotary=""):
    """Raise unless ``work`` has operations of ``op``'s kind and cuts them with its strategy."""
    if op.kind not in KINDS_OF[work]:
        has = ", ".join(KIND_LABELS[kind] for kind in KINDS_OF[work])
        raise ValueError(
            f"{op.name}: {WORK_MODES[work].label} work has {has}; switch the {KIND_LABELS[op.kind]} operation off or "
            "delete it"
        )
    offered = strategies(work, op.kind)
    if offered and op.strategy not in offered:
        names = ", ".join(strategy_label(strategy, rotary) for strategy in offered)
        raise ValueError(
            f"{op.name}: {WORK_MODES[work].label} work cuts a {KIND_LABELS[op.kind]} by one of: {names}; choose one of "
            "those as its cutting strategy"
        )
