"""WorkMode — one kind of work of the CAM workflow, as the Workflow box offers it.

CAM 3D, CAM 3D 2Sided, CAM 4D, Laser 3D and Laser 4D (cam_constants.WORK_MODES). A setup is one of them
(``CAMSetup.mode``); the window, the sequencer and the program writer ask the mode instead of testing a setup's
``laser``, ``rotary`` and ``two_sided`` one by one.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkMode:
    """A kind of work: its name, whether a beam or a cutter does it, whether the stock turns or is turned over,
    the operations it offers and the machines it runs on."""

    key: str  # the Workflow box's choice: "cam", "cam2", "cam4", "laser", "laser4"
    label: str  # as the Workflow box shows it
    offers: str  # whose operation kinds and strategies it has (KINDS_OF, STRATEGIES_OF): two-sided has CAM 3D's
    laser: bool  # the beam is the tool
    turning: bool  # the stock turns about an axis (CAMSetup.rotary says which)
    two_sided: bool  # the stock is turned over for a second side
    machine_workflow: str  # the workflow of the machines it is offered (core.workflows)

    def flags(self):
        """(laser, turning, two-sided): what a setup of this kind of work holds."""
        return self.laser, self.turning, self.two_sided
