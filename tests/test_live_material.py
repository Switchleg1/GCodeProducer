"""Material at the playback position (LiveMaterial) and the tool drawn there (preview_tool)."""

import pickle

import numpy as np
import pytest

from gcodeproducer.core.cam.planning import generate
from gcodeproducer.core.cam.live_material import LiveMaterial
from gcodeproducer.core.cam.preview_tool import preview_tools, revolve, tool_solids
from gcodeproducer.stages.base import StageContext
from gcodeproducer.stages.cam.cam_emit import CAMEmit
from tests.helpers import add_fixed_tools, surface_job


@pytest.fixture(scope="module")
def sliced():
    from gcodeproducer.core.libraries.library_set import LibrarySet
    import tempfile
    from pathlib import Path

    libset = LibrarySet(Path(tempfile.mkdtemp()) / "lib").load()
    import gcodeproducer.core.libraries.defaults as defaults

    defaults.seed(libset)
    add_fixed_tools(libset)
    job, op = surface_job(libset)
    generate(job, StageContext())
    CAMEmit().run(job, CAMEmit.defaults(), StageContext())
    return job


def replay(live, rows):
    state = live._fresh()
    live._apply(state, 0, rows)
    return state.heights


def test_the_material_at_a_line_is_every_cut_up_to_it(sliced):
    live = sliced.material_live
    assert isinstance(live, LiveMaterial) and len(live.cuts) > 50
    assert live.checkpoints == []  # none until the replay passes them, here in the window
    assert np.all(np.diff(live.lines) >= 0)
    last = len(sliced.program.lines) - 1
    assert live.seek(last) and not live.pending
    assert np.array_equal(live.heights, replay(live, len(live.cuts)))
    assert len(live.checkpoints) > 1 and [m for m, _ in live.checkpoints] == sorted(m for m, _ in live.checkpoints)
    assert live.heights.min() < sliced.cam_setup.stock.top - 1.0
    assert not live.seek(last)  # nothing new: nothing to redraw
    # Before the first cut the blank is whole.
    assert live.seek(int(live.lines[0]) - 1) and np.all(live.heights == sliced.cam_setup.stock.top)
    # Forward a line at a time gives what one jump gives; material only ever goes.
    middle = int(live.lines[len(live.lines) // 2])
    before = live.heights.copy()
    for line in range(int(live.lines[0]), middle + 1):
        live.seek(line)
        assert np.all(live.heights <= before + 1e-9)
        before = live.heights.copy()
    stepped = live.heights.copy()
    assert np.array_equal(stepped, replay(live, live.rows_through(middle)))
    # Back from the end: restarted from a saved state, the same again.
    live.seek(last)
    assert live.seek(middle) and np.array_equal(live.heights, stepped)
    triangles = live.surface()
    assert triangles.ndim == 2 and triangles.shape[1] == 3 and len(triangles) % 3 == 0 and len(triangles) > 100


def test_the_move_in_progress_is_cut_as_far_as_the_tool_has_come(sliced):
    live = sliced.material_live
    # A long straight cutting move.
    lengths = np.linalg.norm(live.cuts[:, 3:5] - live.cuts[:, :2], axis=1)
    row = int(np.argmax(lengths))
    line = int(live.lines[row])
    start = live.rows_through(line - 1)
    a, b = live.cuts[start, :3], live.cuts[start, 3:6]
    live.seek(line - 1)
    none = live.heights.copy()
    assert live.seek(line - 1, a + (b - a) * 0.5)
    half = live.heights.copy()
    assert np.all(half <= none) and (half < none).any()
    assert not live.seek(line - 1, a + (b - a) * 0.25)  # the tool does not put material back
    live.seek(line)
    whole = live.heights.copy()
    assert np.all(whole <= half) and (whole < half).any()
    assert np.array_equal(whole, replay(live, live.rows_through(line)))
    # Taking the cursor back off a half-cut move starts again from a saved state.
    live.seek(line - 1, a + (b - a) * 0.5)
    assert live.seek(line - 1) and np.array_equal(live.heights, none)


def test_live_material_travels_to_the_window_without_its_working_state(sliced):
    live = sliced.material_live
    live.seek(len(sliced.program.lines) - 1)
    assert live.checkpoints
    packed = pickle.dumps(live)
    copy = pickle.loads(packed)
    assert copy.heights is None and copy.checkpoints == []  # no height field crosses the process boundary
    assert len(packed) < live.cuts.nbytes + live.lines.nbytes + 20_000
    copy.seek(len(sliced.program.lines) - 1)
    assert np.array_equal(copy.heights, live.heights)


def test_a_long_seek_is_spread_over_several_calls(sliced):
    live = pickle.loads(pickle.dumps(sliced.material_live))
    last = len(sliced.program.lines) - 1
    calls = 0
    while True:
        calls += 1
        assert live.seek(last, budget=0.0) or not live.pending  # no time at all: one batch of rows a call
        if not live.pending:
            break
        assert calls < 10_000
    assert calls > 1
    whole = pickle.loads(pickle.dumps(sliced.material_live))
    whole.seek(last)
    assert np.array_equal(live.heights, whole.heights)
    assert [m for m, _ in live.checkpoints] == [m for m, _ in whole.checkpoints]


def test_tool_solids_use_only_dimensions_that_are_entered():
    endmill = {"type": "endmill", "diameter": 4.0, "length": 17.0}
    parts = tool_solids(endmill, (25.0, 20.0))
    assert set(parts) == {"flute"}  # no stickout: no shank, and no chuck to place
    flute = parts["flute"]
    assert flute[..., 2].min() == 0 and flute[..., 2].max() == pytest.approx(17.0)
    assert np.hypot(flute[..., 0], flute[..., 1]).max() == pytest.approx(2.0)
    parts = tool_solids({**endmill, "stickout": 30.0}, (25.0, 20.0))
    assert set(parts) == {"flute", "stickout", "chuck"}
    assert parts["stickout"][..., 2].min() == pytest.approx(17.0) and parts["stickout"][..., 2].max() == pytest.approx(
        30.0
    )
    chuck = parts["chuck"]
    assert chuck[..., 2].min() == pytest.approx(30.0) and chuck[..., 2].max() == pytest.approx(50.0)
    assert np.hypot(chuck[..., 0], chuck[..., 1]).max() == pytest.approx(12.5)
    assert tool_solids({**endmill, "stickout": 30.0}, (25.0, 0.0))["chuck"][..., 2].max() == pytest.approx(55.0)
    assert set(tool_solids({**endmill, "stickout": 30.0}, None)) == {"flute", "stickout"}
    assert tool_solids({"type": "endmill", "diameter": 0.0}) == {}
    # The shaped ends: a ball reaches its radius a radius up, a V at its cone's height.
    ball = tool_solids({"type": "ballnose", "diameter": 6.0, "length": 20.0})["flute"]
    low = ball[ball[..., 2] < 0.5]
    assert np.hypot(low[..., 0], low[..., 1]).max() < 2.0
    vee = tool_solids({"type": "vbit", "diameter": 6.0, "length": 2.0, "vangle": 90.0})["flute"]
    assert vee[..., 2].max() == pytest.approx(3.0)  # the cone itself, taller than the flute length
    assert np.hypot(vee[..., 0], vee[..., 1])[vee[..., 2] < 1e-6].max() == pytest.approx(0.0)
    # A closed solid: every edge shared by two triangles.
    solid = np.round(revolve([(2.0, 0.0), (2.0, 5.0)], 12), 6)
    edges = {}
    for triangle in solid:
        for k in range(3):
            key = tuple(sorted((tuple(triangle[k]), tuple(triangle[(k + 1) % 3]))))
            edges[key] = edges.get(key, 0) + 1
    assert set(edges.values()) == {2}


def test_preview_tools_give_each_layer_its_tool_and_the_machines_chuck(sliced):
    info = preview_tools(sliced)
    assert info["fallback"]["diameter"] == 3.0 and info["chuck"] is None
    assert set(info["layers"]) == {layer.index for layer in sliced.layers}
    assert all(tool["diameter"] == 3.0 for tool in info["layers"].values())
    sliced.machine.values["chuck_diameter"], sliced.machine.values["chuck_stickout"] = 30.0, 12.0
    try:
        assert preview_tools(sliced)["chuck"] == (30.0, 12.0)
    finally:
        sliced.machine.values.pop("chuck_diameter"), sliced.machine.values.pop("chuck_stickout")
