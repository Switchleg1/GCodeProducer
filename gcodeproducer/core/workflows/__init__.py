"""Workflows: the two kinds of job (FDM printing, CAM machining), their names and their checks.

``import gcodeproducer.core.workflows as wf`` gives the constants and the
checks under one name.
"""

from .incompatible_workflow_error import IncompatibleWorkflowError
from .validation import IncompatibleMachineError, label, normalize, normalize_all, short, tag
from .workflows_constants import ALL, CAM, FDM, LABELS, LIBRARIES, SHORT

__all__ = [
    "ALL",
    "CAM",
    "FDM",
    "LABELS",
    "LIBRARIES",
    "SHORT",
    "IncompatibleMachineError",
    "IncompatibleWorkflowError",
    "label",
    "normalize",
    "normalize_all",
    "short",
    "tag",
]
