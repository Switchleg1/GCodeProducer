"""High-level driver that ties libraries, importer, job and pipeline together."""

from __future__ import annotations


from collections.abc import Callable
import gcodeproducer.core.plugins.discovery as plugins
import gcodeproducer.core.workflows as wf
from gcodeproducer.core.jobs.job import Job
from gcodeproducer.core.pipeline.pipeline_result import PipelineResult
from gcodeproducer.core.pipeline.slice_pipeline import SlicePipeline
from gcodeproducer.core.libraries.profile import Profile
from gcodeproducer.core.cam.two_sided import side_mesh
from gcodeproducer.core.jobs.placement import Placement
from gcodeproducer.core.jobs.placement import bed_xy
from gcodeproducer.core.fdm.plate import combine_meshes
from gcodeproducer.core.cam.assembly import fingerprint
from gcodeproducer.core.cam.assembly import assembly_fingerprint
from gcodeproducer.core.cam.work_datum import apply_bed_datum


def find_importer(path: str):
    """The importer plug-in that reads this file; raises if none does."""
    for cls in plugins.importers.all():
        if cls.handles(path):
            return cls
    raise ValueError(f"no importer for '{path}'")


def load_mesh(path: str):
    """Read a model file with the importer that handles it."""
    return find_importer(path)().load(path)


def build_job(
    workflow: str,
    machine: Profile,
    *,
    material: Profile | None = None,
    nozzle: Profile | None = None,
    tools: list | None = None,
    mesh=None,
    model_path: str | None = None,
    settings: dict | None = None,
    placement=None,
    support_blocks=None,
    support=None,
    cam_setup=None,
    preferences: dict | None = None,
    plate_models=None,
) -> Job:
    """A Job from its parts; raises if the machine does not belong to the workflow."""
    workflow = wf.normalize(workflow)
    laser = machine.workflow == wf.LASER and workflow == wf.CAM  # laser work is CAM work on a laser machine
    if machine.workflow != workflow and not laser:
        raise ValueError(f"machine '{machine.name}' is a {machine.workflow} machine, not {workflow}")
    if cam_setup is not None and cam_setup.mode.machine_workflow != machine.workflow:  # its kind of work's machines
        kind = "a laser setup needs a laser machine" if cam_setup.mode.laser else "a laser machine needs a laser setup"
        raise ValueError(f"machine '{machine.name}': {kind}")
    return Job(
        workflow=workflow,
        machine=machine,
        material=material,
        nozzle=nozzle,
        tools=list(tools or []),
        mesh=mesh,
        model_path=model_path,
        settings=dict(settings or {}),
        placement=placement,
        support_blocks=list(support_blocks or []),
        support=support,
        cam_setup=cam_setup,
        preferences=dict(preferences or {}),
        plate_models=list(plate_models or []),
    )


def _side(job, mesh):
    """The placed mesh as it lies for the CAM setup's active side (turned over for Side B)."""
    if job.workflow != wf.CAM or job.cam_setup is None:
        return mesh

    return side_mesh(mesh, job.cam_setup)


def place_mesh(job: Job) -> None:
    """Apply the job's placement to its mesh (default: centred on the bed for FDM,
    original XY for CAM; FDM bottom at Z0, CAM top at Z0)."""

    if job.plate_models:
        auto = bed_xy(job.machine, job.workflow)
        job.placed_models = [model.placement.apply(model.mesh, auto_xy=auto) for model in job.plate_models]
        job.mesh = _side(job, combine_meshes(job.placed_models))
        if job.workflow == wf.FDM:
            job.infill_modifiers = [modifier for model in job.plate_models for modifier in model.modifiers]
        if job.workflow == wf.FDM and len(job.plate_models) == 1:
            job.support = job.plate_models[0].support
            job.support_blocks = job.plate_models[0].blocks
        return
    if job.mesh is None:
        return
    pl = job.placement or Placement(z_anchor="top" if job.workflow == wf.CAM else "bottom")
    auto = bed_xy(job.machine, job.workflow) if job.workflow == wf.FDM else None
    job.mesh = _side(job, pl.apply(job.mesh, auto_xy=auto))


def slice_job(
    job: Job,
    pipeline: SlicePipeline | None = None,
    log: Callable[[str], None] | None = None,
    progress: Callable[[float], None] | None = None,
) -> PipelineResult:
    """Run a job through a pipeline (the workflow's default if none): the PipelineResult."""
    pipeline = pipeline or SlicePipeline.default(job.workflow)
    if job.cam_setup is not None and job.cam_setup.fingerprint:
        current = (
            assembly_fingerprint(job.plate_models)
            if job.plate_models
            else fingerprint(job.mesh)
            if job.mesh is not None
            else ""
        )
        if current != job.cam_setup.fingerprint:
            raise ValueError("CAM model geometry changed; reselect operation geometry")
    place_mesh(job)
    if job.workflow == wf.CAM:
        apply_bed_datum(job)
    return pipeline.run(job, log=log, progress=progress)
