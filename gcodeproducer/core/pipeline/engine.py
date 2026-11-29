"""The slice pipeline: an ordered list of stages that turns a Job into G-code.

The pipeline drives geometry-to-G-code production for one *workflow*. A default
pipeline per workflow is provided; the operator can enable / disable / reorder
optional stages and tune their parameters.
"""

from __future__ import annotations

from gcodeproducer.core.pipeline.step import Step


def parse_stage_spec(spec: str) -> Step:
    """A Step from command-line text ``stage:key=value,key=value``."""
    if ":" in spec:
        sid, rest = spec.split(":", 1)
    else:
        sid, rest = spec, ""
    params = {}
    for part in filter(None, (p.strip() for p in rest.split(","))):
        if "=" not in part:
            raise ValueError(f"bad parameter '{part}' in '{spec}' (expected key=value)")
        k, v = part.split("=", 1)
        params[k.strip()] = v.strip()
    return Step(sid.strip(), params)
