"""SlicePipeline — pipeline subsystem."""

from __future__ import annotations
import json
import time
import gcodeproducer.core.plugins.discovery as plugins
import gcodeproducer.core.workflows as wf
from collections.abc import Callable
from gcodeproducer.core.jobs.job import Job
from gcodeproducer.core.fdm.sequential import assemble_plate, object_jobs
from gcodeproducer.core.pipeline.step import Step
from gcodeproducer.core.pipeline.step_result import StepResult
from gcodeproducer.core.pipeline.pipeline_result import PipelineResult
from gcodeproducer.core.pipeline.pipeline_constants import DEFAULT_PIPELINES, DEFAULT_DISABLED, STAGE_OFF_PARAMS
from gcodeproducer.stages.base.stage_context import StageContext


def _optional(stage_id: str) -> bool:
    try:
        return plugins.stages.get(stage_id).optional
    except KeyError:
        return True


class SlicePipeline:
    """The ordered stages of a workflow with their settings; ``run`` slices a job through them."""

    def __init__(self, workflow: str, steps: list | None = None):
        self.workflow = wf.normalize(workflow)
        self.steps: list[Step] = steps if steps is not None else []

    @classmethod
    def default(cls, workflow: str) -> SlicePipeline:
        workflow = wf.normalize(workflow)
        steps = [Step(sid, enabled=sid not in DEFAULT_DISABLED) for sid in DEFAULT_PIPELINES.get(workflow, [])]
        return cls(workflow, steps)

    # ------------------------------------------------------------- persist
    def to_dict(self) -> dict:
        return {"workflow": self.workflow, "steps": [s.to_dict() for s in self.steps]}

    @classmethod
    def from_dict(cls, d: dict) -> SlicePipeline:
        steps = [Step(s["stage"], dict(s.get("params", {})), bool(s.get("enabled", True))) for s in d.get("steps", [])]
        pipeline = cls(d.get("workflow", wf.FDM), steps)
        pipeline._move_fdm_infill_option()
        pipeline._off_switch_to_params()
        return pipeline

    def _off_switch_to_params(self):
        """A disabled stage that now turns itself off by a parameter becomes enabled with that value."""
        for step in self.steps:
            off = STAGE_OFF_PARAMS.get(step.stage)
            if off is not None and not step.enabled:
                step.params.update(off)
                step.enabled = True

    def _move_fdm_infill_option(self):
        if self.workflow == wf.FDM:
            emit, infill = self.step("fdm_emit"), self.step("fdm_infill")
            key = "optimize_mixed_infill"
            if emit is not None and infill is not None and key in emit.params:
                infill.params.setdefault(key, emit.params.pop(key))

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)

    @classmethod
    def load(cls, path: str) -> SlicePipeline:
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def ensure_defaults(self) -> SlicePipeline:
        """Insert default stages missing from an older saved pipeline.

        Optional stages are added *disabled* so an old process keeps producing the
        same output; core stages are added enabled.  Positions follow the default order.
        """
        order = DEFAULT_PIPELINES.get(self.workflow, [])
        have = {s.stage for s in self.steps}
        for k, sid in enumerate(order):
            if sid in have:
                continue
            try:
                optional = plugins.stages.get(sid).optional
            except KeyError:
                continue
            # insert after the closest preceding default stage that is present
            pos = 0
            for prev in reversed(order[:k]):
                idx = next((i for i, s in enumerate(self.steps) if s.stage == prev), None)
                if idx is not None:
                    pos = idx + 1
                    break
            off = STAGE_OFF_PARAMS.get(sid)
            if off is not None:  # added "off": the old process had none of it
                self.steps.insert(pos, Step(sid, dict(off), enabled=True))
            else:
                self.steps.insert(pos, Step(sid, enabled=not optional))
            have.add(sid)
        self._move_fdm_infill_option()
        self._off_switch_to_params()
        return self

    def left_out(self) -> list:
        """Settings saved in this process that its stages no longer read (``SliceStage.removed``), as sentences
        for the user; empty when there are none."""
        notes = []
        for step in self.steps:
            try:
                stage = plugins.stages.get(step.stage)
            except KeyError:
                continue
            found = [name for name in stage.removed if name in step.params]
            if found:
                notes.append(
                    f"{stage.name}: {', '.join(found)} are no longer settings and were not read; what replaced "
                    "them starts at its defaults. Set them again and save the process."
                )
        return notes

    def step(self, stage_id: str):
        """First step running ``stage_id`` (or None)."""
        return next((s for s in self.steps if s.stage == stage_id), None)

    def validate(self) -> None:
        for s in self.steps:
            plugins.stages.get(s.stage).resolve(s.params)

    # ----------------------------------------------------------------- run
    @staticmethod
    def run_order(steps: list) -> list:
        """``steps`` in the order they run: as listed, but a stage that says it runs after others
        (``SliceStage.after``) is moved to just after the last of those that is listed later than it."""
        order = list(steps)
        for step in steps:
            wanted = plugins.stages.get(step.stage).after
            at = order.index(step)
            last = max((i for i, other in enumerate(order) if other.stage in wanted), default=-1)
            if last > at:
                order.insert(last, order.pop(at))
        return order

    @property
    def print_by_model(self) -> bool:
        """Whether Layers asks to finish each FDM model before starting the next one."""
        step = self.step("fdm_slice") if self.workflow == wf.FDM else None
        return step is not None and plugins.stages.get(step.stage).resolve(step.params)["print_order"] == "model"

    def run(
        self, job: Job, log: Callable[[str], None] | None = None, progress: Callable[[float], None] | None = None
    ) -> PipelineResult:
        # Core stages always run, even if an older saved process has them switched off.
        active = self.run_order([s for s in self.steps if s.enabled or not _optional(s.stage)])
        results = []
        count = len(active)
        if job.workflow == wf.FDM and len(job.plate_models) > 1 and self.print_by_model:
            job.program = None
            split = next((i for i, step in enumerate(active) if step.stage == "fdm_emit"), count)
            geometry, active = active[:split], active[split:]
            if not any(step.stage == "fdm_slice" for step in geometry):
                raise ValueError("Print by model needs Layers before Speed & travel.")
            objects = object_jobs(job)
            count = len(objects) * len(geometry) + len(active)
            for index, part in enumerate(objects):
                if log:
                    log(f"Slicing model {index + 1} of {len(objects)}")
                results.extend(self._run_steps(part, geometry, log, progress, len(results), count))
            assemble_plate(job, objects, log)
        results.extend(self._run_steps(job, active, log, progress, len(results), count))
        if progress:
            progress(1.0)
        return PipelineResult(job, results)

    @staticmethod
    def _run_steps(job, steps, log, progress, offset, count):
        results = []
        for k, step in enumerate(steps, start=offset):
            cls = plugins.stages.get(step.stage)
            params = cls.resolve(step.params)
            if not cls.applies_to(job.workflow):
                msg = f"{cls.name}: skipped - {cls.target_tag()} stage, job is {wf.short(job.workflow)}"
                if log:
                    log(msg)
                results.append(StepResult(step.stage, msg, 0.0, True))
                continue

            def prog_cb(f, k=k):
                if progress:
                    progress((k + f) / count)

            ctx = StageContext(log, prog_cb)
            t0 = time.perf_counter()
            summary = cls().execute(job, params, ctx) or "done"
            dt = time.perf_counter() - t0
            if log:
                log(f"{cls.name}: {summary} ({dt:.2f}s)")
            results.append(StepResult(step.stage, summary, dt))
        return results
