"""Use the process's ordinary geometry stages once per model, then write the whole plate once."""

from __future__ import annotations

from dataclasses import replace

from gcodeproducer.core.fdm.fdm_constants import MODEL_TRANSFER_LIFT
from gcodeproducer.core.fdm.model_start import ModelStart
from gcodeproducer.core.fdm.print_order import PrintEnvelope, model_order, order_text


def object_jobs(job):
    """One job per placed instance, with its own support, adhesion, layer indices and independent stage state."""
    if len(job.placed_models) != len(job.plate_models):
        raise ValueError("Place all models before printing by model.")
    return [
        replace(
            job,
            mesh=mesh,
            model_path=model.path,
            placement=model.placement,
            support=model.support,
            support_blocks=model.blocks,
            infill_modifiers=model.modifiers,
            plate_models=[model],
            placed_models=[mesh],
            settings=dict(job.settings),
            warnings=[],
            layers=[],
            program=None,
        )
        for model, mesh in zip(job.plate_models, job.placed_models)
    ]


def assemble_plate(job, objects, log):
    """Check the generated footprints before emission and number layers in print order, not height order."""
    envelopes = [PrintEnvelope.of(part.mesh, part.layers, part.line_width) for part in objects]
    order = model_order(job.machine, envelopes)
    if log:
        log("Print by model: " + order_text([i + 1 for i in order]))
    # All instances ran the same process, including the first-layer height and infill ordering settings.
    job.settings.update(objects[0].settings)
    job.layers = []
    highest = 0.0
    for i in order:
        part = objects[i]
        if not part.layers:
            raise ValueError(f"Model {i + 1} has no layers to print.")
        travel_z = highest + MODEL_TRANSFER_LIFT if job.layers else None
        part.layers[0].model_start = ModelStart(i + 1, len(part.layers), travel_z)
        for layer in part.layers:
            layer.index = len(job.layers)
            job.layers.append(layer)
        highest = max(highest, envelopes[i].top)
        job.warnings.extend(f"Model {i + 1}: {warning}" for warning in part.warnings)


def check_placements(machine, meshes):
    """Check the placed models before slicing. Generated paths can only enlarge these envelopes."""
    model_order(machine, [PrintEnvelope.of(mesh) for mesh in meshes])
