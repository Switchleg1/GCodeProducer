from gcodeproducer.core.cam.cutting_data import CuttingData

"""Machining materials, SFM/chip load, limits, and independent manual unlocks."""
import math
import pytest

from gcodeproducer.core.cam.value_overrides import operation_overrides

from gcodeproducer.core.cam.cam_constants import MATERIALS
from gcodeproducer.core.cam.cutting import resolve_cutting
from gcodeproducer.core.cam import Operation, CAMSetup, ToolGroup
from gcodeproducer.core.libraries.profile import Profile
from gcodeproducer.core.cam.stock import Stock
from gcodeproducer.core.cam.engagement_bands import engagement_band, feed_factor


def fixture():
    machine = Profile("machine", "mill", workflow="cam", values={"spindle_min": 100, "spindle_max": 16000})
    tool = Profile(
        "tool",
        "6mm",
        values={
            "diameter": 6,
            "flutes": 3,
            "auto_cutting_data": True,
            "max_spindle_rpm": 12000,
            "max_doc": 10,
            "steel_sfm": 200,
            "steel_chip_load": 0.02,
        },
    )
    stock = Stock(category="steel")
    return machine, tool, stock


def test_saved_axial_values_follow_active_material_and_operation_kind(tmp_path):
    from gcodeproducer.core.libraries.library_set import LibrarySet

    machine, tool, stock = fixture()
    tool.values.update(
        diameter=4,
        max_doc=2,
        soft_wood_pocket_axial=10,
        soft_wood_profile_axial=30,
        non_iron_metal_pocket_axial=17,
        non_iron_metal_profile_axial=35,
    )
    lib = LibrarySet(tmp_path)
    lib["tool"].add(tool)
    lib.save()
    saved = LibrarySet(tmp_path).load()["tool"].get(tool.id)
    for category, kind, percent in (
        ("soft_wood", "pocket", 10),
        ("soft_wood", "profile", 30),
        ("non_iron_metal", "pocket", 17),
        ("non_iron_metal", "profile", 35),
    ):
        stock.category = category
        data = resolve_cutting(machine, saved, stock, Operation(kind=kind, auto_stepdown=True))
        assert data.stepdown == pytest.approx(4 * percent / 100)
        assert data.depth_source == f"{kind.title()} {percent}% D"
        assert category == data.material
        assert f"{percent}% D" in data.summary()
    tool.values["max_doc"] = 0.5
    stock.category = "non_iron_metal"
    data = resolve_cutting(machine, tool, stock, Operation(kind="profile", auto_stepdown=True))
    assert "Profile 35% D" in data.summary() and "capped from 1.400" in data.summary()
    manual = resolve_cutting(machine, tool, stock, Operation(auto_stepdown=False, stepdown=0.3))
    assert "Operation depth override" in manual.summary() and manual.stepdown == 0.3


def test_sfm_chipload_and_tool_machine_caps():
    machine, tool, stock = fixture()
    op = Operation(kind="pocket", auto_stepdown=True)
    data = resolve_cutting(machine, tool, stock, op)
    assert data.rpm == math.floor(200 * 304.8 / (math.pi * 6))
    assert data.feed == pytest.approx(0.02 * 3 * data.rpm)
    assert data.stepdown == 1.5
    tool.values["steel_sfm"] = 5000
    assert resolve_cutting(machine, tool, stock, op).rpm == 12000
    machine.values["spindle_max"] = 10000
    assert resolve_cutting(machine, tool, stock, op).rpm == 10000


@pytest.mark.parametrize(
    "kind,side,axial,step",
    [
        ("profile", "middle", "profile", 2.4),
        ("pocket", "outside", "pocket", 1.5),
        ("profile", "outside", "profile", 2.4),
        ("profile", "inside", "profile", 2.4),
        ("contour", "outside", "contour", 0.9),
        ("drill", "outside", "pocket", 1.5),
    ],
)
def test_material_axial_defaults_and_explicit_override(kind, side, axial, step):
    # Profile takes its own depth on every side, Contour its own, Drill Pocket's.
    machine, tool, stock = fixture()
    op = Operation(kind=kind, side=side, auto_stepdown=True)
    assert resolve_cutting(machine, tool, stock, op).stepdown == pytest.approx(step)
    tool.values[f"steel_{axial}_axial"] = 10
    assert resolve_cutting(machine, tool, stock, op).stepdown == pytest.approx(0.6)
    op.auto_stepdown = False
    op.stepdown = 0.3
    assert resolve_cutting(machine, tool, stock, op).stepdown == 0.3


def test_unlocks_independent_rates_and_rpm_remains_capped():
    machine, tool, stock = fixture()
    op = Operation(unlock_feed=True, feed=1200, unlock_lead_feed=True, lead_feed=180, unlock_rpm=True, rpm=30000)
    data = resolve_cutting(machine, tool, stock, op)
    assert (data.rpm, data.feed, data.lead_feed) == (12000, 1200, 180)
    restored = CAMSetup.from_dict(CAMSetup([ToolGroup(tool.id, [op])]).to_dict()).groups[0].operations[0]
    assert restored.unlock_feed and restored.unlock_lead_feed and restored.rpm == 30000


def test_plunge_from_machine_lead_in_from_tool_operation_percent_then_unlock_overrides():
    machine, tool, stock = fixture()
    data = resolve_cutting(machine, tool, stock)
    assert data.lead_feed == pytest.approx(data.feed * 0.35)  # tool lead-in default
    assert data.plunge == pytest.approx(data.feed * 0.30)  # machine plunge default
    machine.values["plunge_feed_modifier"] = 20
    assert resolve_cutting(machine, tool, stock).plunge == pytest.approx(data.feed * 0.2)
    tool.values["auto_cutting_data"] = False
    tool.values.update(feed=1000, plunge_feed=250, spindle_rpm=12000)
    data = resolve_cutting(machine, tool, stock)
    assert (data.feed, data.lead_feed, data.plunge) == (1000, 250, 200)  # fixed lead-in; machine plunge %
    # Operation engagement feeds: percentages of the tool feed, 0 = the defaults above.
    op = Operation(lead_in_feed_modifier=40, plunge_feed_modifier=15)
    data = resolve_cutting(machine, tool, stock, op)
    assert (data.lead_feed, data.plunge) == (400, 150)
    # Unlocked feeds override what was calculated.
    op.unlock_lead_feed, op.lead_feed, op.unlock_plunge_feed, op.plunge_feed = True, 321, True, 90
    assert (resolve_cutting(machine, tool, stock, op).lead_feed, resolve_cutting(machine, tool, stock, op).plunge) == (
        321,
        90,
    )
    restored = CAMSetup.from_dict(CAMSetup([ToolGroup(tool.id, [op])]).to_dict()).groups[0].operations[0]
    assert (restored.lead_in_feed_modifier, restored.plunge_feed_modifier, restored.plunge_feed) == (40, 15, 90)
    assert CuttingData(1, 2, 3, 4, "soft_wood").plunge == 3  # older saved data


def test_every_material_has_per_tool_data_and_can_be_tuned():
    machine, tool, stock = fixture()
    assert [m[1] for m in MATERIALS] == [
        "Soft wood",
        "Hard wood",
        "Soft plastic",
        "Hard plastic",
        "Non-iron metal",
        "Steel",
    ]
    for key, _, _, _ in MATERIALS:
        stock.category = key
        data = resolve_cutting(machine, tool, stock, Operation(auto_stepdown=True))
        assert data.feed > 0 and data.rpm > 0
    tool.values["hard_plastic_chip_load"] = 0.011
    stock.category = "hard_plastic"
    data = resolve_cutting(machine, tool, stock)
    assert data.feed == pytest.approx(data.rpm * 3 * 0.011)


def test_unattainably_low_sfm_is_not_silently_oversped():
    machine, tool, stock = fixture()
    machine.values["spindle_min"] = 10000
    with pytest.raises(ValueError, match="below machine minimum"):
        resolve_cutting(machine, tool, stock)


def test_emitter_uses_selected_material_rpm_and_requires_cli_category():
    from gcodeproducer.core.jobs.job import Job
    from gcodeproducer.core.jobs.layer import Layer
    from gcodeproducer.core.jobs.path import Path
    from gcodeproducer.stages.cam.cam_emit import CAMEmit
    from gcodeproducer.stages.base import StageContext
    import numpy as np

    machine, tool, stock = fixture()
    op = Operation()
    layer = Layer(0, -1, 1, paths=[Path("cut", np.array([[0.0, 0.0], [1.0, 0.0]]))])
    job = Job("cam", machine, tools=[tool], layers=[layer])
    with pytest.raises(ValueError, match="machining material"):
        CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    job.settings["machining_material"] = "steel"
    CAMEmit().run(job, CAMEmit.resolve({}), StageContext())
    expected = resolve_cutting(machine, tool, stock, op).rpm
    spindle = [ln.params["S"] for ln in job.program.lines if ln.cmd == "M3"]
    assert spindle[-1] == pytest.approx(round(expected), abs=1)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1])
def test_invalid_rpm_ceiling_rejected(bad):
    machine, tool, stock = fixture()
    tool.values["max_spindle_rpm"] = bad
    with pytest.raises(ValueError):
        resolve_cutting(machine, tool, stock)


def test_machine_engagement_thresholds_and_modifiers():
    machine, tool, _ = fixture()
    op = Operation()
    assert engagement_band(0.1, machine) == "hsm"
    assert engagement_band(0.15, machine) == "cut"  # default HSM / Cut boundary 15%
    assert engagement_band(0.4, machine) == "cut"
    assert engagement_band(0.8, machine) == "cut"
    assert engagement_band(0.8001, machine) == "high"
    assert engagement_band(0.9499, machine) == "high"
    assert engagement_band(0.95, machine) == "slot"
    machine.values.update(high_engagement_threshold=70, high_engagement_feed=60, slotting_feed=40)
    assert engagement_band(0.75, machine) == "high"
    assert feed_factor("high", op, tool, machine) == 0.6
    assert feed_factor("slot", op, tool, machine) == 0.4
    op.high_engagement_feed = 90
    assert feed_factor("high", op, tool, machine) == 0.9
    machine.values["high_engagement_threshold"] = 99
    with pytest.raises(ValueError, match="boundaries"):
        engagement_band(0.5, machine)


def test_a_feed_over_the_machines_limit_slows_the_spindle_and_everything_follows():
    """Calculated 12,000 rpm x 3 flutes x 0.1 mm = 3,600 mm/min on a 2,000 mm/min machine: the spindle comes down
    to 6,666 rpm so each tooth still takes 0.1 mm, and the lead-in and plunge feeds are worked out from 2,000."""
    machine, tool, stock = fixture()
    stock.category = "hard_wood"
    tool.values.update(hard_wood_sfm=10000, hard_wood_chip_load=0.1)
    machine.values["max_feed"] = 0  # no limit
    free = resolve_cutting(machine, tool, stock, Operation(kind="pocket"))
    assert (free.rpm, free.feed) == (12000, pytest.approx(3600)) and free.feed_limit_source == ""
    machine.values["max_feed"] = 2000
    data = resolve_cutting(machine, tool, stock, Operation(kind="pocket"))
    assert data.rpm == 6666 and data.feed == pytest.approx(6666 * 3 * 0.1) and data.feed <= 2000
    assert data.feed / (3 * data.rpm) == pytest.approx(0.1)  # the chip load is kept
    assert data.requested_feed == pytest.approx(3600) and "spindle slowed" in data.feed_limit_source
    assert data.lead_feed == pytest.approx(data.feed * 0.35) and data.plunge == pytest.approx(data.feed * 0.3)
    assert "limited from 3600" in data.summary()
    # Not below the spindle's minimum: there it stays, and the chip gets thinner.
    machine.values["spindle_min"] = 9000
    data = resolve_cutting(machine, tool, stock, Operation(kind="pocket"))
    assert data.rpm == 9000 and data.feed == 2000 and "spindle at its minimum" in data.feed_limit_source
    # An unlocked spindle speed is the user's: kept, the feed limited.
    op = Operation(kind="pocket", unlock_rpm=True, rpm=11000)
    data = resolve_cutting(machine, tool, stock, op)
    assert data.rpm == 11000 and data.feed == 2000
    # A fixed-rate tool: its feed goes with its speed. Capped at 12,000 of 18,000 rpm, the feed is two thirds.
    machine.values.update(spindle_min=100, max_feed=0)
    tool.values.update(auto_cutting_data=False, spindle_rpm=18000, feed=1200, plunge_feed=300)
    data = resolve_cutting(machine, tool, stock, Operation(kind="pocket"))
    assert (data.rpm, data.feed, data.lead_feed) == (12000, pytest.approx(800), pytest.approx(200))


def test_the_operation_pane_says_why_the_spindle_slowed():
    from gcodeproducer.core.cam.value_overrides import operation_overrides

    machine, tool, stock = fixture()
    stock.category = "hard_wood"
    tool.values.update(hard_wood_sfm=10000, hard_wood_chip_load=0.1)
    machine.values["max_feed"] = 2000
    messages = operation_overrides(machine, tool, stock, Operation(kind="pocket"))
    assert "3600 mm/min" in messages["feed"] and "slowed to 6666 rpm" in messages["feed"]
    assert messages["rpm"].startswith("Lowered to 6666 rpm")


@pytest.mark.parametrize("calculated", [True, False])
def test_a_capped_or_unlocked_spindle_speed_takes_the_feeds_with_it(calculated):
    """Whatever sets the spindle speed (the cutting data, the machine's cap, an unlocked speed), the feeds are
    those for that speed: the chip per tooth stays what the tool asks for."""
    machine = Profile("machine", "m", workflow="cam", values={"spindle_min": 100, "spindle_max": 12000, "max_feed": 0})
    values = {"diameter": 6.0, "flutes": 2, "auto_cutting_data": calculated, "plunge_feed": 300}
    if calculated:
        values.update(hard_wood_sfm=2000, hard_wood_chip_load=0.05)  # asks for 32,000 rpm, so 0.05 mm a tooth
    else:
        values.update(spindle_rpm=18000, feed=1800)  # 0.05 mm a tooth at 18,000 rpm
    tool = Profile("tool", "t", values=values)
    stock = Stock(category="hard_wood")
    for op, rpm in (
        (Operation(kind="pocket"), 12000),  # capped by the machine
        (Operation(kind="pocket", unlock_rpm=True, rpm=9000), 9000),  # slower, by the operation
        (Operation(kind="pocket", unlock_rpm=True, rpm=30000), 12000),  # asked for more: capped
    ):
        data = resolve_cutting(machine, tool, stock, op)
        assert data.rpm == rpm and data.feed == pytest.approx(rpm * 2 * 0.05)
        assert data.plunge == pytest.approx(data.feed * 0.3)
    message = operation_overrides(machine, tool, stock, Operation(kind="pocket"))["rpm"]
    assert "Capped" in message and "feeds are worked out for 12000 rpm" in message
