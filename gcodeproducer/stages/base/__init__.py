"""The slice stage API for built-in stages and plugins (see :mod:`gcodeproducer.stages.base.api`)."""

from gcodeproducer.core.workflows.validation import IncompatibleMachineError
from gcodeproducer.stages.base.api import (
    ALL,
    AUTO,
    CAM,
    FDM,
    IncompatibleWorkflowError,
    Job,
    Param,
    SliceStage,
    StageContext,
)

__all__ = [
    "ALL",
    "AUTO",
    "CAM",
    "FDM",
    "IncompatibleMachineError",
    "IncompatibleWorkflowError",
    "Job",
    "Param",
    "SliceStage",
    "StageContext",
]
