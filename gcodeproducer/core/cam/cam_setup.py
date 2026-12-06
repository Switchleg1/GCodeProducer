"""CAMSetup — cam subsystem."""

from __future__ import annotations
from dataclasses import asdict, dataclass, field, fields
from gcodeproducer.core.cam.stock import Stock
from gcodeproducer.core.cam.holding_tab import HoldingTab
from gcodeproducer.core.cam.reference import Reference
from gcodeproducer.core.cam.depth import Depth
from gcodeproducer.core.cam.operation import Operation
from gcodeproducer.core.cam.tool_group import ToolGroup
from .reference_shape import ReferenceShape
from .cam_constants import FLAT_OPERATION_KEYS, SIDES, SETUP_SCHEMA
from gcodeproducer.core.cam.four_axis.settings import FourAxisSettings
from gcodeproducer.core.laser.settings import LaserSettings
from .cam_constants import FLIP_AXES, ROTARY_AXES, WORK_MODES
from .work_offers import mode_of


@dataclass
class CAMSetup:
    """Everything CAM that belongs to a model: tool changes with their operations, stock, holding tabs, reference
    geometry and the two sides of two-sided work.
    """

    groups: list[ToolGroup] = field(default_factory=list)
    fingerprint: str = ""
    stock: Stock = field(default_factory=Stock)
    tabs: list[HoldingTab] = field(default_factory=list)
    reference_shapes: list[ReferenceShape] = field(default_factory=list)
    # Two-sided machining (see two_sided.py). ``groups`` are always the operations of the active
    # ``side``; ``other_groups`` those of the side not shown.
    two_sided: bool = False
    side: str = "a"
    flip_axis: str = "x"
    other_groups: list[ToolGroup] = field(default_factory=list)
    schema: int = SETUP_SCHEMA  # version of the saved form (see SETUP_SCHEMA)
    # 4-axis work: the stock turns about its middle, 'a' along X or 'b' along Y ('' = three axes). See RotaryAxis.
    rotary: str = ""
    # Laser work (core.laser): the operations are burnt by a laser machine's beam, not cut. Not two-sided.
    laser: bool = False
    # Names of saved operations from_dict could not read and left out (not a field: never saved).
    unread = ()
    # Names of saved operations left out because they were saved in the form before groups (not a field either).
    earlier = ()
    # The schema number of the setup this was read from, when that is newer than this version's.
    newer = None

    @property
    def mode(self):
        """The kind of work this setup is (cam_constants.WORK_MODES): CAM 3D, CAM 3D 2Sided, CAM 4D, Laser 3D or
        Laser 4D."""
        return mode_of(self.laser, self.rotary, self.two_sided)

    @property
    def work(self):
        """Whose operation kinds and strategies this setup has (KINDS_OF, STRATEGIES_OF): "cam" (three axes, one
        side or two), "cam4" (the stock turns), "laser" or "laser4"."""
        return self.mode.offers

    def set_mode(self, key, axis="a"):
        """Make this setup the kind of work ``key`` (WORK_MODES); work whose stock turns turns about ``axis``.
        Leaving two-sided work shows Side A (Side B's operations are kept)."""
        mode = WORK_MODES[key]
        if not mode.two_sided:
            self.switch_side("a")
        if mode.turning and axis not in ROTARY_AXES:
            raise ValueError(f"Unknown turning axis '{axis}'")
        self.two_sided, self.laser, self.rotary = mode.two_sided, mode.laser, axis if mode.turning else ""

    def left_out(self):
        """What reading the saved setup dropped, as sentences for the user; empty when it was read in full."""
        notes = []
        if self.newer is not None:
            notes.append(
                f"The saved CAM setup was written by a newer version (format {self.newer}; this version reads "
                f"{SETUP_SCHEMA}). Settings this version does not know were not read."
            )
        if self.unread:
            notes.append(
                "Operations this version does not have were left out of the saved CAM setup: " + ", ".join(self.unread)
            )
        if self.earlier:
            notes.append(
                "Operations saved by a version before 0.3.43 keep their laser and 4-axis settings in a form this "
                "version no longer reads; they were left out and need to be made again: " + ", ".join(self.earlier)
            )
        return notes

    def to_dict(self):
        return asdict(self)

    def switch_side(self, side):
        """Make ``side`` ('a' or 'b') the active one: its operations become ``groups``."""

        if side not in SIDES:
            raise ValueError(f"Unknown side '{side}'")
        if side != self.side:
            self.groups, self.other_groups = self.other_groups, self.groups
            self.side = side

    def set_rotary(self, axis):
        """Turn the stock of this turning work about ``axis`` instead ('a': along X, 'b': along Y)."""
        if not self.mode.turning:
            raise ValueError("Only work whose stock turns has a turning axis")
        self.set_mode(self.mode.key, axis)

    @classmethod
    def from_dict(cls, data):
        unread, earlier = [], []
        known = {f.name for f in fields(Operation)}

        def settings(kind, d):
            """A group of settings, without those this version does not have."""
            names = {f.name for f in fields(kind)}
            return kind(**{key: value for key, value in dict(d or {}).items() if key in names})

        def depth(d):
            d = dict(d)
            if d.get("reference"):
                d["reference"] = Reference(**d["reference"])
            return Depth(**d)

        def tool_groups(items):
            return [group(g) for g in items]

        def group(g):
            ops = []
            for item in g.get("operations", []):
                if any(key in item for key in FLAT_OPERATION_KEYS):
                    earlier.append(str(item.get("name") or item.get("kind") or "operation"))
                    continue
                # Settings this version does not have are not read.
                d = {key: value for key, value in item.items() if key in known}
                d["laser"] = settings(LaserSettings, d.get("laser"))
                d["four_axis"] = settings(FourAxisSettings, d.get("four_axis"))
                d["geometry"] = [Reference(**r) for r in d.get("geometry", [])]
                d["height_references"] = [Reference(**r) for r in d.get("height_references", [])]
                d["start"], d["end"] = depth(d["start"]), depth(d["end"])
                try:
                    ops.append(Operation(**d))
                except (ValueError, TypeError):
                    # An operation of a kind or strategy this version does not have is left out, not
                    # converted: the stock, tabs, reference geometry and the other operations
                    # are still read.
                    unread.append(str(item.get("name") or item.get("kind") or "operation"))
            return ToolGroup(g["tool_id"], ops)

        groups = tool_groups(data.get("groups", []))
        shapes = [ReferenceShape(**s) for s in data.get("reference_shapes", [])]
        if len({s.id for s in shapes}) != len(shapes):
            raise ValueError("Reference geometry IDs must be unique")

        side, axis = data.get("side", "a"), data.get("flip_axis", "x")
        if side not in SIDES or axis not in FLIP_AXES:
            raise ValueError("Unknown side or flip axis in the CAM setup")
        setup = cls(
            groups,
            data.get("fingerprint", ""),
            Stock.from_dict(data.get("stock", {})),
            [HoldingTab(**t) for t in data.get("tabs", [])],
            shapes,
            bool(data.get("two_sided", False)),
            side,
            axis,
            tool_groups(data.get("other_groups", [])),
        )
        setup.unread, setup.earlier = tuple(unread), tuple(earlier)
        rotary = str(data.get("rotary", "") or "")
        if rotary and rotary not in ROTARY_AXES:
            raise ValueError("Unknown turning axis in the CAM setup")
        setup.rotary = "" if setup.two_sided else rotary
        setup.laser = bool(data.get("laser", False)) and not setup.two_sided
        saved = int(data.get("schema", SETUP_SCHEMA))
        setup.newer = saved if saved > SETUP_SCHEMA else None
        return setup
