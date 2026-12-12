"""Heavy work that runs outside the GUI process.

The slicer is mostly Python, and Python threads share one interpreter lock
(the GIL): a slicing *thread* keeps taking the interpreter from the GUI thread and
the window stutters.  So the GUI runs this work in a separate **process**
(:mod:`gcodeproducer.gui.runtime.compute_service`).  This module is Qt-free: it holds the
task functions and the loop of that process.

Tasks
-----
``slice``   (job, pipeline) -> SliceResult
``blocks``  kwargs for :func:`support.generate_blocks` -> [SupportBlock]
``ping``    anything -> the same (used by tests / warm-up)

Messages sent back on the result queue: ``(task_id, kind, payload)`` with kind
``log`` (str), ``progress`` (0..1, throttled), ``chunk`` (a slice of the program's lines),
``done`` (result) or ``error`` (traceback text).

A big program (hundreds of thousands of line objects) is sent as ``chunk``
messages before ``done``: unpickling it in one piece would hold the GUI
process's interpreter lock for about a second; in chunks the GUI keeps running
in between.
"""

from __future__ import annotations


import time
import traceback
from gcodeproducer.core.jobs.session import slice_job
from gcodeproducer.core.gcode.simulation import simulate
from gcodeproducer.core.gcode.toolpath import build_toolpath
from gcodeproducer.core.cam.preview_tool import preview_tools
from gcodeproducer.core.cam.tabs import resolve_tabs
from gcodeproducer.core.fdm.support import generate_blocks
from gcodeproducer.core.fdm.plate_clearance_error import PlateClearanceError
from gcodeproducer.core.cam.planning import pick_geometry
from gcodeproducer.core.geometry.kernel import ray_triangles
from gcodeproducer.core.jobs.placement import face_normals
from gcodeproducer.core.cam.tabs import tab_pick
from gcodeproducer.core.cam.planning import highlight_geometry
from gcodeproducer.core.fdm.layer_threads import watch_parent
from gcodeproducer.core.runtime.runtime_constants import CHUNK
from gcodeproducer.core.runtime.slice_result import SliceResult


def run_slice(job, pipeline, log=None, progress=None) -> SliceResult:
    """Slice and prepare everything the GUI shows, so the GUI only has to display it."""

    try:
        res = slice_job(job, pipeline, log=log, progress=progress)
    except PlateClearanceError as exc:
        return SliceResult(program=None, clearance_error=str(exc))
    prog = res.program
    out = SliceResult(
        program=prog,
        steps=res.steps,
        warnings=list(job.warnings),
        material_results=job.material_results,
        material_live=job.material_live,
        model_order=tuple(layer.model_start.number for layer in job.layers if layer.model_start is not None),
    )
    if job.cam_setup is not None:
        out.preview_tools = preview_tools(job)
        out.tab_bounds = resolve_tabs(job.mesh, job.cam_setup)
    if prog is not None:
        s = simulate(prog)
        out.toolpath = build_toolpath(prog, sim=s)
        out.filament_mm = float(s.de[(s.de > 0) & s.moved].sum())
    return out


def run_blocks(kwargs: dict) -> list:
    """Compute-process task: generate support blocks."""

    return generate_blocks(**kwargs)


def run_cam_pick(payload):
    """Compute-process task: resolve a click to CAM geometry."""

    return pick_geometry(payload)


def run_placement_face(payload):
    """Return the hit triangle's world normal without doing mesh picking on the GUI thread."""

    mesh, origin, direction = payload
    _, index = ray_triangles(origin, direction, mesh.vertices[mesh.triangles])
    if index < 0:
        return None
    normals, _ = face_normals(mesh.vertices, mesh.triangles[index : index + 1])
    return normals[0]


def run_tab_pick(payload):
    """Compute-process task: resolve a click to a holding-tab position."""

    return tab_pick(*payload)


def run_cam_highlight(payload):
    """Compute-process task: what to draw for an operation's selection."""

    return highlight_geometry(payload)


def run_task(kind, payload, log, progress):
    """Run one task of the compute process by its name."""
    if kind == "slice":
        return run_slice(*payload, log=log, progress=progress)
    simple = {
        "placement_face": run_placement_face,
        "cam_pick": run_cam_pick,
        "cam_tab_pick": run_tab_pick,
        "cam_highlight": run_cam_highlight,
        "blocks": run_blocks,
        "ping": lambda value: value,
    }
    return simple[kind](payload)


def worker_main(task_q, out_q) -> None:
    """Loop of the compute process: run tasks until ``None`` arrives."""

    watch_parent()  # not a daemon (it runs a worker pool): leave with the GUI
    while True:
        task = task_q.get()
        if task is None:
            break
        tid, kind, payload = task
        last = [-1.0, 0.0]  # last fraction sent, time sent

        def log(msg, tid=tid):
            out_q.put((tid, "log", str(msg)))

        def progress(f, tid=tid):
            now = time.monotonic()
            # at most ~20 updates per second and only when it moved by >= 1 %
            if f >= 1.0 or (f - last[0] >= 0.01 and now - last[1] >= 0.05):
                last[0], last[1] = f, now
                out_q.put((tid, "progress", float(f)))

        try:
            result = run_task(kind, payload, log, progress)
        except Exception:  # whatever a task raises goes back to the window as its error
            out_q.put((tid, "error", traceback.format_exc()))
            continue
        prog = result.program if isinstance(result, SliceResult) else None
        if prog is not None and len(prog.lines) > CHUNK:
            lines, prog.lines = prog.lines, []
            for i in range(0, len(lines), CHUNK):
                out_q.put((tid, "chunk", lines[i : i + CHUNK]))
        out_q.put((tid, "done", result))


#: program lines per ``chunk`` message
