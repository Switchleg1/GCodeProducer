"""The built-in tool catalogue, and profiles in and out of JSON files."""

import json
import math

import pytest

from gcodeproducer.core.cam import Operation
from gcodeproducer.core.cam.cutting import resolve_cutting
from gcodeproducer.core.cam.stock import Stock
from gcodeproducer.core.libraries import defaults
from gcodeproducer.core.libraries.exchange import export_profiles, merge, read_profiles
from gcodeproducer.core.libraries.catalog.catalog_constants import CATALOG_CUT_DATA
from gcodeproducer.core.libraries.library_set import LibrarySet
from gcodeproducer.core.libraries.profile import Profile

KINDS = ("machine", "material", "nozzle", "tool")


@pytest.fixture
def library(tmp_path):
    libset = LibrarySet(tmp_path / "lib").load()
    defaults.seed(libset)
    return libset


def test_the_catalogue_has_the_sizes_and_kinds_asked_for(library):
    tools = {t.name: t.resolved() for t in library["tool"].all()}
    assert len({t.id for t in library["tool"].all()}) == len(tools) > 50
    for size in ("1 mm", "1.5 mm", "2 mm", "2.5 mm", "3 mm", "4 mm", "5 mm", "6 mm", "8 mm", "10 mm"):
        assert f"End mill {size}" in tools and f"Ball nose {size}" in tools
    for size in ("2 mm", "3 mm", "4 mm", "6 mm", "8 mm", "1/8 in", "3/16 in", "1/4 in", "3/8 in", "1/2 in"):
        assert tools[f"O-flute {size}"]["flutes"] == 1 and tools[f"O-flute {size}"]["type"] == "endmill"
    for size, mm in (("1/16 in", 1.5875), ("1/8 in", 3.175), ("1/4 in", 6.35), ("3/8 in", 9.525), ("1/2 in", 12.7)):
        assert tools[f"End mill {size}"]["diameter"] == mm and tools[f"Ball nose {size}"]["type"] == "ballnose"
    v = tools["V-bit 60\u00b0 1/4 in"]
    assert (v["type"], v["vangle"], v["diameter"]) == ("vbit", 60.0, 6.35)
    assert v["length"] == pytest.approx(6.35 / 2 / math.tan(math.radians(30)), abs=0.06)  # the height of its cone
    e = tools["Engraver 30\u00b0 0.2 mm tip"]
    assert (e["type"], e["vangle"], e["diameter"]) == ("engraver", 30.0, 3.175)
    numbers = [t["tool_number"] for t in tools.values()]
    assert sorted(numbers) == list(range(1, len(numbers) + 1))  # T1 upwards, each its own
    # The two fixed-rate end mills that came before the catalogue are gone: the catalogue has their sizes.
    assert not {"3-mm-flat-endmill", "6-mm-flat-endmill"} & set(library["tool"].ids())
    assert tools["End mill 3 mm"]["diameter"] == 3.0 and tools["End mill 6 mm"]["diameter"] == 6.0


def test_catalogue_cutting_data_are_for_carbide_and_follow_the_cutters_size(library):
    def chip(name, material):
        return library["tool"].get(name).resolved()[f"{material}_chip_load"]

    for material, (sfm, chips, _) in CATALOG_CUT_DATA.items():
        # At the sizes the table gives, its values (in/tooth) exactly; in between, in between.
        assert chip("end-mill-1-8-in", material) == pytest.approx(25.4 * chips[0], abs=1e-4)
        assert chip("end-mill-1-4-in", material) == pytest.approx(25.4 * chips[1], abs=1e-4)
        assert chip("end-mill-1-2-in", material) == pytest.approx(25.4 * chips[3], abs=1e-4)
        assert chip("end-mill-1-8-in", material) <= chip("end-mill-4-mm", material) <= chip("end-mill-1-4-in", material)
        # Below 1/8 in, in proportion to the diameter; above 1/2 in there are no catalogue sizes.
        assert chip("end-mill-1-mm", material) == pytest.approx(25.4 * chips[0] / 3.175, abs=1e-4)
        assert chip("ball-nose-1-4-in", material) == pytest.approx(0.8 * chip("end-mill-1-4-in", material), abs=1e-4)
        assert chip("o-flute-1-4-in", material) == chip("end-mill-1-4-in", material)  # per tooth, the same
        assert library["tool"].get("end-mill-3-mm").resolved()[f"{material}_sfm"] == sfm
    # Carbide speeds: several times what HSS would run at.
    assert CATALOG_CUT_DATA["non_iron_metal"][0] >= 600 and CATALOG_CUT_DATA["steel"][0] >= 300
    assert chip("end-mill-6-mm", "soft_wood") > chip("end-mill-6-mm", "hard_wood") > chip("end-mill-6-mm", "steel")
    # A pointed cutter is fed for the width it cuts at, far below an end mill of its shank.
    assert chip("v-bit-90-1-2-in", "hard_wood") < 0.3 * chip("end-mill-1-2-in", "hard_wood")
    # O-flutes: one flute, so half the feed of the two-flute end mill of their size.
    machine = library.machines.get("generic-300-router")
    acrylic = Stock(category="hard_plastic")
    one = resolve_cutting(machine, library["tool"].get("o-flute-1-4-in"), acrylic, Operation(kind="pocket"))
    two = resolve_cutting(machine, library["tool"].get("end-mill-1-4-in"), acrylic, Operation(kind="pocket"))
    assert library["tool"].get("o-flute-1-4-in").resolved()["flutes"] == 1
    # Both ask for more than the router's 2000 mm/min. Each spindle slows until it fits, keeping the chip load:
    # the one-flute cutter keeps twice the speed of the two-flute one.
    assert one.feed == pytest.approx(2000, abs=1) and two.feed == pytest.approx(2000, abs=1)
    assert one.requested_feed == pytest.approx(two.requested_feed / 2)
    assert one.rpm == pytest.approx(2 * two.rpm, abs=2) and two.rpm < 15278
    # They are calculated tools: the planner works their rates out for the stock's material.
    tool = library["tool"].get("end-mill-3-mm")
    wood = resolve_cutting(machine, tool, Stock(category="hard_wood"), Operation(kind="pocket", auto_stepdown=True))
    steel = resolve_cutting(machine, tool, Stock(category="steel"), Operation(kind="pocket", auto_stepdown=True))
    assert wood.rpm > steel.rpm and wood.feed > 5 * steel.feed and wood.stepdown > steel.stepdown
    assert steel.rpm == math.floor(CATALOG_CUT_DATA["steel"][0] * 304.8 / (math.pi * 3))
    # A large cutter in steel wants a slower spindle than a router has: refused, not run too fast.
    with pytest.raises(ValueError, match="below machine minimum"):
        resolve_cutting(
            machine, library["tool"].get("end-mill-6-mm"), Stock(category="steel"), Operation(kind="pocket")
        )


def test_built_ins_missing_from_an_older_library_can_be_added(tmp_path):
    libset = LibrarySet(tmp_path / "lib").load()
    libset["tool"].add(Profile("tool", "My cutter", values={"diameter": 3.0}))
    libset["tool"].add(Profile("tool", "End mill 6 mm", values={"diameter": 6.0, "flutes": 3}))  # the user's own
    added = defaults.add_missing(libset, "tool")
    assert "End mill 3 mm" in added and "End mill 6 mm" not in added and "My cutter" not in added
    assert libset["tool"].get("end-mill-6-mm").resolved()["flutes"] == 3  # not overwritten
    assert defaults.add_missing(libset, "tool") == []  # nothing more the second time
    assert defaults.add_missing(libset, "nozzle") and len(libset["material"]) == 0  # one kind at a time


def test_profiles_go_out_to_a_json_file_and_come_back(library, tmp_path):
    path = tmp_path / "everything.json"
    everything = [p for kind in KINDS for p in library[kind].all()]
    assert export_profiles(everything, path) == len(everything)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["format"] == "gcodeproducer-profiles" and len(data["profiles"]) == len(everything)
    back = read_profiles(path)
    assert [p.to_dict() for p in back] == [p.to_dict() for p in everything]
    # Into an empty library: all four kinds arrive where they belong.
    empty = LibrarySet(tmp_path / "other").load()
    result = merge(empty, back)
    assert len(result.added) == len(everything) and not result.skipped
    assert {k: len(empty[k]) for k in KINDS} == {k: len(library[k]) for k in KINDS}
    assert empty.machines.get("generic-300-router").workflow == "cam"
    # One profile on its own, as it lies in the library folder, reads too.
    single = tmp_path / "one.json"
    single.write_text(json.dumps(library["tool"].get("end-mill-3-mm").to_dict()), encoding="utf-8")
    assert [p.id for p in read_profiles(single)] == ["end-mill-3-mm"]


def test_importing_a_profile_that_is_already_there(library):
    mine = Profile.from_dict(library["tool"].get("end-mill-3-mm").to_dict())  # as it stood before
    theirs = Profile.from_dict(mine.to_dict())
    theirs.values["hard_wood_chip_load"] = 0.09
    same = Profile.from_dict(library["tool"].get("end-mill-4-mm").to_dict())
    new = Profile("tool", "Compression 6 mm", values={"diameter": 6.0})
    result = merge(library, [theirs, same, new])  # by default the library's own is kept
    assert result.added == ["Compression 6 mm"] and result.skipped == ["End mill 3 mm", "End mill 4 mm"]
    assert (
        library["tool"].get("end-mill-3-mm").resolved()["hard_wood_chip_load"] == mine.resolved()["hard_wood_chip_load"]
    )
    result = merge(library, [theirs, same], "both")
    assert result.kept_both == ["End mill 3 mm (imported)"] and result.skipped == ["End mill 4 mm"]
    assert library["tool"].get("end-mill-3-mm-2").resolved()["hard_wood_chip_load"] == 0.09
    result = merge(library, [theirs], "replace")
    assert result.replaced == ["End mill 3 mm"] and "replaced" in result.summary()
    assert library["tool"].get("end-mill-3-mm").resolved()["hard_wood_chip_load"] == 0.09


@pytest.mark.parametrize(
    "content, message",
    [
        ("{ not json", "could not be read as JSON"),
        ('[{"kind": "widget", "name": "x"}]', "entry 1 is not a machine"),
        ('{"format": "something-else", "profiles": []}', "not a profile file"),
        ('{"format": "gcodeproducer-profiles", "version": 99, "profiles": []}', "newer version"),
        ('[{"kind": "tool"}]', "has no name"),
    ],
)
def test_a_file_that_is_not_profiles_is_refused_with_the_reason(tmp_path, content, message):
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_profiles(path)


def test_command_line_export_and_import(tmp_path, capsys):
    from gcodeproducer import cli

    first, second = tmp_path / "a", tmp_path / "b"
    out = tmp_path / "tools.json"
    assert cli.main(["libraries", "--library", str(first), "--kind", "tool", "--export", str(out)]) == 0
    assert {p["kind"] for p in json.loads(out.read_text(encoding="utf-8"))["profiles"]} == {"tool"}
    data = json.loads(out.read_text(encoding="utf-8"))
    data["profiles"] = [p for p in data["profiles"] if p["id"] == "end-mill-3-mm"]
    data["profiles"][0]["values"]["flutes"] = 3
    data["profiles"].append({"kind": "tool", "name": "Compression 6 mm", "values": {"diameter": 6.0}})
    out.write_text(json.dumps(data), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["libraries", "--library", str(second), "--import", str(out), "--existing", "replace"]) == 0
    assert "1 added, 1 replaced" in capsys.readouterr().out
    saved = LibrarySet(second).load()["tool"]
    assert saved.get("end-mill-3-mm").resolved()["flutes"] == 3 and "compression-6-mm" in saved.ids()
