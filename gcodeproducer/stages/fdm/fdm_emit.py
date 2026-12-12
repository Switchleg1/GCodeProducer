"""FDM stage: write the G-code (the *Speed & travel* settings of the process).

Walks the layers in order, printing the paths with travels, retraction,
temperatures, fan and chamber control.

Who sets what:

* **process** (this stage): the *requested* speeds per feature, travel speed,
  acceleration, retraction behaviour and seams;
* **machine**: the *limits* - max print / travel speed, max acceleration, max
  volumetric flow, max nozzle / bed / chamber temperature, heated chamber;
* **material**: temperatures (nozzle, bed, chamber), flow, cooling, retraction
  length / speed;
* **nozzle**: line width and its volumetric flow limit.

Requested values above a limit are capped and the cap is reported in the log.
"""

from __future__ import annotations

from gcodeproducer.stages.fdm.fdm_constants import (
    FDMEMIT_PARAMS,
    FDMEMIT_REMOVED,
    FDMEMIT_SPEED_SHARES,
    _FEATURE_SPEED,
)
import math
import numpy as np
from gcodeproducer.core.fdm.emit_plan import make_router, orient_path, plan_layers, travel_to
from gcodeproducer.core.gcode.gcode_constants import MOTION_DEFAULTS
from gcodeproducer.core.gcode.time_estimate import motion_comment
from gcodeproducer.core.settings.preferences import pref
from gcodeproducer.core.gcode.builder import GCodeBuilder, extrusion_per_mm, extrusion_per_mm_array
from gcodeproducer.core.workflows.workflows_constants import FDM
from gcodeproducer.stages.base.slice_stage import SliceStage
from gcodeproducer.core.parameters.type_conversion import coerce_bool
from gcodeproducer.core.gcode.variables import render_box
from gcodeproducer.core.fdm.retraction import retraction
from gcodeproducer.stages.fdm.layer_writing import LayerWriting
from gcodeproducer.stages.fdm.print_limits import PrintLimits

#: feature -> process speed parameter


class FDMEmit(SliceStage):
    """FDM output stage: orders each layer's paths, plans travel and retraction, and writes the program."""

    id = "fdm_emit"
    name = "Speed & travel"
    description = (
        "Requested print speeds, travel and retraction; writes the G-code. The machine's limits "
        "(max speed, acceleration, flow, temperatures) cap these values."
    )
    workflows = (FDM,)
    optional = False
    category = "Output"
    params = FDMEMIT_PARAMS
    removed = FDMEMIT_REMOVED

    @classmethod
    def resolve(cls, values, strict=False):

        values = dict(values or {})
        legacy = {
            key: values.pop(key) for key in ("retract", "retract_open_only", "force_travel_retract") if key in values
        }
        if legacy and values.get("retraction_mode") is None:

            def flag(key, default):
                value = legacy.get(key)
                return default if value is None else coerce_bool(value)

            if not flag("retract", True):
                values["retraction_mode"] = "off"
            elif not flag("retract_open_only", False):
                values["retraction_mode"] = "all"
            else:
                values["retraction_mode"] = "separate" if flag("force_travel_retract", True) else "open"
        if "avoid_open_spaces" in values:
            enabled = coerce_bool(values.pop("avoid_open_spaces"))
            if not enabled:
                values["travel_detour_time"] = 0.0
            elif values.get("travel_detour_time") is None:
                values["travel_detour_time"] = 0.1  # default budget before the controls were combined
        return super().resolve(values, strict=strict)

    def run(self, job, params, ctx):
        rel_e = bool(job.m("relative_e", True))
        limits = PrintLimits(job)
        travel = limits.travel(params["travel_speed"])
        job.settings["travel_z_feed"] = limits.z_feed(travel)
        b = GCodeBuilder(relative_e=rel_e, z_feed=job.settings["travel_z_feed"])
        detour = travel * params["travel_detour_time"]
        retract_len, retract_spd = retraction(job)
        temps = self._temperatures(job, ctx)
        motion = {
            "print_acceleration": job.m("print_acceleration", MOTION_DEFAULTS["print_acceleration"]),
            "travel_acceleration": job.m("travel_acceleration", 0.0),
            "junction_deviation": job.m("junction_deviation", MOTION_DEFAULTS["junction_deviation"]),
        }
        self._start_gcode(b, job, temps, params, log=ctx.log)
        b.comment(motion_comment(motion))  # read back by the time estimate
        b.relative_e = rel_e
        b.reset_e()
        bridge, bridge_speed, bridge_pwm = self._bridge(job, params)
        normal_pwm = 0
        for line in b.lines:
            if line.cmd == "M106":
                normal_pwm = line.params.get("S", 255)
            elif line.cmd == "M107":
                normal_pwm = 0
        plan_cfg = self._plan_config(job, params, b, detour, retract_len)
        lh = job.settings.get("layer_height", job.layer_height)
        writing = LayerWriting(
            params,
            limits,
            plan_cfg,
            bridge,
            bridge_speed,
            bridge_pwm,
            travel * 60.0,
            detour,
            (retract_len, retract_spd, job.mat("zhop", 0.0) or 0.0),
            (job.settings.get("first_layer_height", lh), lh),
            (job.mat("filament_diameter", 1.75) or 1.75, (job.mat("flow", 100.0) or 100.0) / 100.0),
        )
        n = max(1, len(job.layers))
        totals = [0, 0, 0, 0]  # same-island detours, unresolved crossings, other open transitions, shortened
        # plan every layer in parallel; only the first travel of each layer waits for the previous one
        plans = plan_layers(job.layers, plan_cfg, (params["seam_x"], params["seam_y"]))
        first_pwm, offset = normal_pwm, 0
        for li, (layer, plan) in enumerate(zip(job.layers, plans)):
            if layer.model_start is not None:
                offset = li
                self._begin_model(b, layer, plans, writing, temps, first_pwm)
                normal_pwm = first_pwm
            else:
                b.new_layer(layer.index, layer.z)
            normal_pwm, stats = self._write_layer(b, job, layer, plan, writing, temps, normal_pwm, layer.index - offset)
            totals = [a + c for a, c in zip(totals, stats)]
            ctx.progress((li + 1) / n)
        detours, fallbacks, outside, bridges = totals
        if detour > 0:
            ctx.log(
                f"  avoid open spaces: {detours} same-island detours, {bridges} shortened island crossings, "
                f"{fallbacks} unresolved same-island crossings, {outside} other open transitions"
            )
        self._end_gcode(b, job, temps, log=ctx.log)
        for msg in limits.caps.values():
            ctx.log(f"  speed capped: {msg}")
        job.program = b.program(path=None)
        job.program.machine = "fdm"
        job.program.motion = motion
        job.program.layer_z = [l.z for l in job.layers]
        moves = sum(1 for ln in job.program.lines if ln.cmd in ("G0", "G1"))
        extra = f", {len(limits.caps)} speed cap(s)" if limits.caps else ""
        return f"{len(job.program.lines)} lines, {moves} moves, {len(job.layers)} layers{extra}"

    @staticmethod
    def speed(params, feature):
        """The speed asked for a feature (mm/s): its percentage of the Print speed, or the Print speed itself for
        a feature without a setting of its own."""
        name = _FEATURE_SPEED.get(feature)
        return float(params["print_speed"]) if name is None else FDMEMIT_SPEED_SHARES[name].shared(params)

    @staticmethod
    def _bridge(job, params):
        """(the material's values, the bridge speed in mm/s, the fan PWM on bridges)."""
        bridge = job.material.resolved() if job.material is not None else {}
        bridge_speed = (
            bridge.get("bridge_speed", 25.0)
            if bridge.get("bridge_speed_mode") != "modifier"
            else FDMEmit.speed(params, "solid_infill") * bridge["bridge_speed_modifier"] / 100.0
        )
        configured_fan = job.mat("fan_speed", 100.0) or 0.0
        bridge_fan = (
            bridge.get("bridge_cooling", 100.0)
            if bridge.get("bridge_cooling_mode") != "modifier"
            else configured_fan * bridge["bridge_cooling_modifier"] / 100.0
        )
        return bridge, bridge_speed, round(255 * min(100.0, max(0.0, bridge_fan)) / 100.0)

    @staticmethod
    def _plan_config(job, params, b, detour, retract_len):
        """The travel planning settings of the print (core.fdm.emit_plan)."""
        route_or_classify = detour > 0 or (params["retraction_mode"] in ("open", "separate") and retract_len > 0)
        return {
            "travel_order": params["travel_order"],
            "mixed": job.settings.get("optimize_mixed_infill", True),
            "seam": params["seam"],
            "seam_x": params["seam_x"],
            "seam_y": params["seam_y"],
            "min_segment": pref(job, "fdm_min_segment_length"),
            "deviation": pref(job, "fdm_max_deviation"),
            "route_or_classify": route_or_classify,
            "simplification": pref(job, "fdm_travel_simplification"),
            "decimals": b.dx,
            "detour": detour,
            "retraction_mode": params["retraction_mode"],
            "retract_length": retract_len,
            "min_travel_retract": params["min_travel_retract"],
            "inside_travel_retract": params["inside_travel_retract"],
        }

    @staticmethod
    def _begin_model(b, layer, plans, writing, temps, first_pwm):
        """Lift clear of every finished model, go to the first printable point, then descend, never the reverse."""
        start = layer.model_start
        first = next(
            (plans[i]["start"] for i in range(layer.index, layer.index + start.count) if plans[i]["start"] is not None),
            None,
        )
        if first is None:
            raise ValueError(f"Model {start.number} has no printable paths.")
        b.layer = layer.index
        b.comment(f"MODEL:{start.number}")
        if start.travel_z is None:
            b.new_layer(layer.index, layer.z)
            return
        b.set_feature("travel", comment=False)
        length, speed, _ = writing.retraction
        _, retract = travel_to((b.x, b.y), first, None, 0, writing.plan_cfg)
        if retract:
            b.retract(length, speed)
        b.move_z(start.travel_z)
        b.travel(*first, feed=writing.travel_f, force_xy=True)
        if temps["nozzle_first"] != temps["nozzle"]:
            b.command(f"M104 S{_i(temps['nozzle_first'])}", "first layer nozzle temperature")
        if temps["bed_first"] != temps["bed"]:
            b.command(f"M140 S{_i(temps['bed_first'])}", "first layer bed temperature")
        b.command(f"M106 S{first_pwm:g}" if first_pwm else "M107", "first layer cooling")
        b.new_layer(layer.index, layer.z)
        if retract:
            b.unretract(length, speed)

    def _write_layer(self, b, job, layer, plan, writing, temps, normal_pwm, local_index):
        """Write one layer's paths in their planned order: (the fan PWM after it, its travel counts)."""
        params, plan_cfg = writing.params, writing.plan_cfg
        retract_len, retract_spd, zhop = writing.retraction
        fil, flow = writing.filament
        if local_index == 1:
            self._layer_temperatures(b, temps)
        cooling = self._cooling(b, job, local_index)
        if cooling is not None:
            normal_pwm = cooling
        active_pwm = normal_pwm
        first = local_index == 0
        h = writing.heights[0] if first else writing.heights[1]
        router = None
        for index, loop, widths, route, retract in plan["steps"]:
            path = layer.paths[index]
            if route is None and layer.model_start is not None and layer.model_start.travel_z is not None:
                # The transfer has already reached the start of this path.
                route, retract = (), False
            if route is None:
                # the layer's first travel starts where the previous layer really ended
                router = make_router(layer.outline, plan_cfg)
                route, retract = travel_to(np.array([b.x, b.y]), loop[0], router, writing.detour, plan_cfg)
            width = path.width or job.line_width
            epm = extrusion_per_mm(width, h, fil, flow)
            if widths is not None:
                # Per-segment flow relative to the nominal bead; feed caps use the widest bead.
                scale = extrusion_per_mm_array(widths, h, fil, flow) / epm
                epm *= float(scale.max())
                scale /= scale.max()
            else:
                scale = None
            b.set_feature(path.feature)
            is_bridge = path.feature == "bridge"
            target_pwm = writing.bridge_pwm if is_bridge else normal_pwm
            if target_pwm != active_pwm:
                self._fan(b, target_pwm)
                active_pwm = target_pwm
            if is_bridge:
                requested = writing.bridge_speed
                epm *= writing.bridge.get("bridge_flow", 100.0) / 100.0
            elif first:
                requested = FDMEMIT_SPEED_SHARES["first_layer_speed_percent"].shared(params)
            else:
                requested = path.speed or self.speed(params, path.feature)
            feed = writing.limits.print_feed("first layer" if first else path.feature, requested, epm)
            self._emit_path(
                b,
                path,
                loop,
                scale,
                epm,
                feed,
                writing.travel_f,
                params,
                route,
                retract,
                retract_len,
                retract_spd,
                zhop,
            )
        if active_pwm != normal_pwm:
            self._fan(b, normal_pwm)
        stats = plan["stats"]
        if router is not None:
            stats = [a + c for a, c in zip(stats, (router.detours, router.fallbacks, router.outside, router.bridges))]
        return normal_pwm, stats

    def _print_path(
        self, b, path, pts, epm, feed, travel_f, params, rlen, rspd, zhop, router=None, detour=0.0, scale=None
    ):
        """Print one path from the current head (orient, travel, extrude); ``scale`` optionally
        holds per-vertex flow factors (variable width)."""
        head = np.array([b.x, b.y])
        loop, scale = orient_path(
            np.asarray(pts, float),
            path.closed,
            path.feature,
            None if scale is None else np.asarray(scale, float),
            head,
            params.get("seam", "nearest"),
            (params.get("seam_x", 0.0), params.get("seam_y", 0.0)),
        )
        cfg = {
            "retraction_mode": params.get("retraction_mode", "all"),
            "retract_length": rlen,
            "min_travel_retract": params.get("min_travel_retract", 0.0),
            "inside_travel_retract": params.get("inside_travel_retract", 0.0),
        }
        route, retract = travel_to(head, loop[0], router, detour, cfg)
        self._emit_path(b, path, loop, scale, epm, feed, travel_f, params, route, retract, rlen, rspd, zhop)

    def _emit_path(self, b, path, loop, scale, epm, feed, travel_f, params, route, retract, rlen, rspd, zhop):
        """Travel along ``route`` (retracting if asked) and print the oriented ``loop``."""
        # flow of each segment (k -> k+1)
        seg_epm = [epm] * (len(loop) - 1) if scale is None else (epm * (scale[:-1] + scale[1:]) / 2).tolist()
        if retract:
            b.retract(rlen, rspd, zhop)
        for q in route:
            # Even a one-unit change in the last decimal can matter at a wall.
            b.travel(float(q[0]), float(q[1]), feed=travel_f, force_xy=len(route) > 1)
        if retract:
            b.unretract(rlen, rspd, zhop)
        coast = 0.0 if path.feature == "bridge" else params.get("coast_length", 0.0)
        if coast > 0:
            lengths = np.linalg.norm(np.diff(loop, axis=0), axis=1)
            tail = np.cumsum(lengths[::-1])
            # Leave at least one position increment of extrusion. Very short
            # paths keep their normal extrusion instead of coasting entirely.
            if tail[-1] - coast > 10**-b.dx and coast >= 10**-b.dx:
                reverse_index = int(tail.searchsorted(coast))
                i = len(lengths) - 1 - reverse_index
                remaining = coast - (tail[reverse_index - 1] if reverse_index else 0.0)
                split = loop[i + 1] + (remaining / lengths[i]) * (loop[i] - loop[i + 1])
                for k, q in enumerate(loop[1 : i + 1]):
                    b.extrude_to(float(q[0]), float(q[1]), seg_epm[k], feed=feed)
                if math.dist(split, loop[i]) > 1e-9:
                    b.extrude_to(float(split[0]), float(split[1]), seg_epm[i], feed=feed)
                for q in loop[i + 1 :]:
                    b.coast_to(float(q[0]), float(q[1]), feed=feed)
                return
        for k, q in enumerate(loop[1:]):
            b.extrude_to(float(q[0]), float(q[1]), seg_epm[k], feed=feed)

    # ------------------------------------------------------------------ temperatures
    @staticmethod
    def _temperatures(job, ctx) -> dict:
        """Material temperatures capped at the machine's limits (with log messages)."""

        def cap(name, value, limit_key, default_limit):
            limit = job.m(limit_key, default_limit)
            if limit and value > limit:
                ctx.log(f"  temperature capped: {name} {value:g} \u2192 {limit:g} \u00b0C (machine {limit_key})")
                return float(limit)
            return float(value)

        tn = job.mat("temp_nozzle", 200) or 0
        tnf = job.mat("temp_nozzle_first", tn) or tn
        tb = job.mat("temp_bed", 60) or 0
        tbf = job.mat("temp_bed_first", tb) or tb
        t = {
            "nozzle": cap("nozzle", tn, "max_nozzle_temp", 0),
            "nozzle_first": cap("first layer nozzle", tnf, "max_nozzle_temp", 0),
            "bed": cap("bed", tb, "max_bed_temp", 0),
            "bed_first": cap("first layer bed", tbf, "max_bed_temp", 0),
            "chamber": 0.0,
            "wait_chamber": False,
        }
        tc = job.mat("temp_chamber", 0) or 0
        if tc > 0:
            if job.m("heated_chamber", False):
                t["chamber"] = cap("chamber", tc, "max_chamber_temp", 0)
                t["wait_chamber"] = bool(job.m("wait_for_chamber", False))
            else:
                ctx.log(f"  material wants a {tc:g} \u00b0C chamber but the machine has no heated chamber - ignored")
        return t

    @staticmethod
    def _layer_temperatures(b, t):
        """After the first layer: switch to the normal temperatures (no waiting)."""
        if t["nozzle"] != t["nozzle_first"]:
            b.command(f"M104 S{_i(t['nozzle'])}", "nozzle temperature")
        if t["bed"] != t["bed_first"]:
            b.command(f"M140 S{_i(t['bed'])}", "bed temperature")

    def _cooling(self, b, job, local_index):
        fan_off = job.mat("fan_first_layers", 1) or 0
        fan = job.mat("fan_speed", 100.0) or 0.0
        if local_index == fan_off:
            pwm = round(255 * fan / 100.0)
            b.command(f"M106 S{pwm}", "fan on")
            return pwm
        return None

    @staticmethod
    def _fan(b, pwm):
        b.command(f"M106 S{pwm:g}" if pwm else "M107", "bridge cooling transition")

    def _start_gcode(self, b, job, t, params, log=None):
        """The machine's start G-code template (or the default), filled from the job's variables."""

        b.comment(f"GCodeProducer FDM - {job.machine.name}")
        text = render_box(job, "start_gcode", temps=t, log=log)
        if t["chamber"] > 0 and not any(k in text.upper() for k in ("M141", "M191")) and log:
            log(
                "  start G-code does not set the chamber (M141) although the material asks for "
                f"{t['chamber']:g} \u00b0C - use {{chamber_temp}} in the machine's start G-code"
            )
        b.raw(text.rstrip("\n"))
        accel = params.get("acceleration", 0) or 0
        if accel > 0:
            max_acc = job.m("max_acceleration", 0) or 0
            if max_acc and accel > max_acc:
                accel = max_acc
            if accel > 0:
                b.command(f"M204 S{_i(accel)}", "acceleration")
        b.command("M83" if job.m("relative_e", True) else "M82")

    def _end_gcode(self, b, job, t, log=None):

        b.set_feature("end", comment=False)
        last = job.layers[-1] if job.layers else None
        extra = (
            {"layer": len(job.layers), "layer_z": float(last.z), "current_layer_height": float(last.height)}
            if last is not None
            else None
        )
        b.raw(render_box(job, "end_gcode", temps=t, extra=extra, log=log).rstrip("\n"))


def _i(v) -> int:
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return 0
