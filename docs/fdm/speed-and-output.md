[Documentation](../README.md) / [FDM](README.md)

# Speed, travel, extrusion and output

**Where:** Process → Speed & travel. **Stage:** `fdm_emit` (core).
This stage converts geometric paths to G-code. Its speed requests are not
machine capabilities; effective output is limited as described below.

## Requested speeds

**Speeds** holds the three values in mm/s (and mm/s² for acceleration);
emitted G-code F values are **mm/min**.

| Setting | Default |
|---|---:|
| Print speed | 50 mm/s |
| Travel speed | 150 mm/s |
| Acceleration | 0 (leave the firmware's) |

**Speed by feature (% of Print speed)** gives every feature its speed as a
percentage of the Print speed (since 0.3.55; before, each had a speed of its
own in mm/s). Beside each box the form shows what the percentage comes to.
Change the Print speed and every feature follows; a feature without a
setting of its own (bridges take theirs from the material) prints at the
Print speed.

| Feature | Default | At 50 mm/s |
|---|---:|---:|
| Outer wall | 60 % | 30 |
| Inner walls | 90 % | 45 |
| Sparse infill | 120 % | 60 |
| Solid infill (bottom/internal) | 80 % | 40 |
| Top solid infill | 60 % | 30 |
| Support body | 100 % | 50 |
| Support interface | 70 % | 35 |
| Skirt / brim | 60 % | 30 |
| Gap fill | 60 % | 30 |
| First layer | 40 % | 20 |

A percentage whose speed the machine caps (its Max print speed) is shown in
orange, as a speed was. **A process saved before 0.3.55** holds the old
speeds in mm/s: they are not read as percentages. Opening such a process
puts a warning in Messages naming them, and those features start at the
default percentages: set them again and save the process.

Variable-width walls and gap fill change the extrusion per segment with the
bead width; the feed cap for volumetric flow uses the widest bead of the path.
Before writing, every path is simplified with the global **FDM paths**
settings ([Settings](../settings.md)): segments shorter than the minimum line
segment length are merged while the path stays within the maximum deviation.

First-layer speed overrides normal feature requests for printing moves on
the first layer (of each model in **Print by model**). It is not necessarily the first model-bearing layer of a
lifted part. A stage-supplied per-path speed can replace a normal mapped
request on later layers, but machine/flow caps still apply.

Acceleration defaults to **0**, meaning leave firmware acceleration unchanged.
A positive request emits `M204 S…`, capped at a positive machine maximum.
The print-time estimate follows it; with 0 it uses the machine's **Motion →
Firmware print acceleration** (see [GUI statistics](../gui.md)).

## Print order within a layer

**Order paths to shorten travel** (Travel group, on by default) prints each
part island in turn, nearest first. Inside an island every outer wall is
grouped with the inner walls next to it. Inner walls print nearest first, and
each outer wall prints right after the last inner wall of its group (inner
before outer, as before). Most groups have one inner wall, so a fan or blade
opening is finished before the head moves on; a large outer wall whose inner
walls are split at narrow necks picks them up as the head passes instead of
crossing the part for them. Then the island's bridges print together
(one fan change), then all its other fill (sparse, solid and gap fill
together) nearest first, each line entered
at its nearer end and each loop where it will start (respecting the seam
setting). Dense solid lines are grouped into *runs* — the lines on
consecutive scan lines that print as one zig-zag. Where a run splits into
several (a fork in the road, e.g. on both sides of a hole) the shortest
branch is printed first, so the way back to the longer side is short. A final
pass moves any path the nearest-first walk left behind to the place in the
sequence where it costs the least travel. Skirt, brim and support print
first, as before. Turn it off to get
the generated order: all inner walls, all outer walls, then each fill
feature across the whole layer.

## Effective speed and volumetric flow

Print moves are capped by machine maximum print speed. Travel is capped by
machine maximum travel speed. Every Z move that is not a retraction (layer
changes, Z-hop up and down, the lift between models in a print by model,
and the end lift of the default end G-code via `{travel_z_feed}`) is also
capped by the machine's **Max travel speed Z** (default 10 mm/s). A speed above them is shown in orange in the
process settings, with the cap in its tooltip. The lowest positive machine/nozzle volumetric
limit additionally restricts print speed according to actual extrusion volume
per path length, including width, height and material flow multiplier.

For an illustrative rectangular bead 0.45 × 0.2 mm, 60 mm/s requires roughly
5.4 mm³/s before bead-shape details and flow multiplier. The implementation
uses its extrusion-area calculation rather than assuming every bead is that
rectangle. Wider/thicker beads often hit a flow cap earlier.

Read Log messages for each cap. Increasing the requested speed above a cap
will not increase effective speed. A disabled/zero flow limit means that cap
is not applied; it does not mean unlimited flow is physically possible.

## Travel, retraction and seams

**Retraction mode** (under **Speed & travel → Travel**) shows only the
thresholds used by the selected mode:

| Mode | When a travel retracts |
|---|---|
| Off | Never. |
| All travels (default) | Any travel at or above **Minimum travel to retract** (default 1.5 mm). |
| Open spaces only | An open-space crossing at or above the minimum. |
| Open spaces + long inside travels | An open-space crossing at or above the minimum, or an inside travel at or above **Inside travel retraction distance** (default 10 mm). |

Thresholds use the full length of the individual XY travel, not cumulative
distance. A detour that stays inside the outline counts as an inside travel.
Retraction amount, speed and Z-hop come from the **material**. Existing presets
keep their prior behavior when loaded.

**Coast length** defaults to 0 mm (off). Set a distance to stop feeding
filament over the last part of each extrusion path while still following the
path at print speed. This can relieve nozzle pressure before travel. Short
paths that cannot fit the coast keep their normal extrusion. Coasting works
independently of retraction; too much can leave gaps.

**Max time to avoid open spaces** defaults to **0 s** (off). A positive value
lets the router detour around holes and concave edges or shorten the open-air
portion of a jump between islands. If no candidate improves the crossing within
the budget, it uses the direct route. The extra-distance budget is this value
times the capped XY travel speed (15 mm for 0.100 s at 150 mm/s).
This is a per-travel estimate, not a print time cap:
it does not model acceleration, corner slowdown or retraction. The Messages
log separates same-island detours, shortened island crossings, unresolved
same-island crossings, and other open transitions. The search retries
dense outlines with more waypoints, but remains bounded. **Settings → FDM
travel → Travel waypoint simplification** controls the candidate outline
(default 0.1 mm; 0 uses detailed waypoints only). The search still checks
against the original outline and retries with detailed waypoints if needed. An island crossing
still passes over open space even when shortened.

Under **Seam → Perimeter start / stop**, **Fastest (nearest start)** puts the
seam at the closest point on the loop to the current head, minimizing the
local approach distance. **Toward XY point** snaps it to the point on the
loop closest to **Target X / Y**, in bed coordinates. A target outside the
part can put seams on a consistent side across layers. A cyan target marks the
point on the Prepare bed. Use **Pick on bed**, then click the bed to update
both coordinates; **Esc** cancels without moving the target. **Fixed (loop start)**
keeps the generated start; it does not mean the physical machine origin.

Open paths may reverse to begin at the nearer end. Detours use the slice
outline, not an exact map of already printed beads. Z-hop is applied through
retraction behaviour; neither feature is a general collision check.
Avoid excessive retraction lengths/speeds, especially on tools/materials
that have not been calibrated for them.

### Where retraction length and speed come from

Since 0.3.7 the **machine** holds the retraction (Libraries → Machines →
Retraction): how far and how fast it retracts is a property of the extruder.
The **material** and the **nozzle** each scale it:

| Where | Setting | Default |
|---|---|---|
| Machine | Retraction length (mm), Retraction speed (mm/s) | 1 mm, 35 mm/s |
| Material | Retraction length modifier (%), Retraction speed modifier (%) | 100 %, 100 % |
| Nozzle | Retraction length modifier (%) | 100 % |

length = machine × material % × nozzle %; speed = machine × material %. A
length of 0 anywhere (the machine's, or a 0 % modifier) switches retraction
off. Z-hop stays with the material.

There is no direct-drive / Bowden switch; the two built-in machines are the
two starting points:

| Built-in machine | Length | Speed |
|---|---|---|
| Generic 220 FDM direct drive | 0.3 mm | 20 mm/s |
| Generic 220 FDM Bowden | 1.5 mm | 45 mm/s |

With the built-in profiles: TPU 95A is 200 % of the length at 60 % of the
speed and TPE 85A 250 % at 50 % (soft filament stretches, and buckles when
driven fast); PETG, Nylon and PVA 125 %; nozzles run from 60 % at 0.2 mm to
160 % at 1.0 mm. So TPU through a 1.0 mm nozzle on the Bowden machine
retracts 1.5 × 2.0 × 1.6 = 4.8 mm at 27 mm/s. The `{retract_length}` and
`{retract_speed}` template variables give the values in use.

**Profiles saved before 0.3.7:** a material's own retraction length and speed
are no longer read, and a machine without the new settings retracts 1 mm at
35 mm/s (what materials used to default to). If your materials carried tuned
lengths, enter that length on the machine and use the material percentages
for the differences between filaments. All of these are starting values to
tune by a retraction test on your printer, not calibrated figures.

## Temperatures and cooling

Requested normal/first-layer nozzle and bed temperatures and chamber temperature
live on the material. The emitter caps them to machine limits. A chamber
request is ignored with a log message if the machine does not have a heated
chamber. `wait_for_chamber` controls the default template's optional `M191`.

The start template uses **first-layer** temperature variables. At layer index
one, the emitter changes to normal nozzle/bed temperatures without waiting
when they differ. Chamber startup/shutdown commands come from the template;
a custom template must include its own desired chamber handling. The emitter
warns if chamber heating was requested but neither `M141` nor `M191` appears
in the rendered start text.

Material fan percentage is converted to PWM and emitted at the configured
fan-start layer (`fan_first_layers`). Review custom start code to ensure the
fan's initial state is what you intend. Stored `min_layer_time` currently does
**not** implement automatic slowdown or dwell.

With [Print by model](layers.md#print-order), the slicer writes one start
and one end template for the whole plate. Each `;MODEL:n` comment identifies
the next model by its position in the list, starting at 1. The first-layer
height, speed and fan schedule restart for each object. Where the first-layer
temperature targets differ, the emitter requests them again without waiting.
The lift between models is independent of ordinary travel Z-hop.

## Output sequence and templates

The emitter writes a header, rendered machine start template, optional
acceleration command, extrusion mode (`M83`/`M82`) and an E reset. It then
writes layer/path motion and finally the rendered end template. Extrusion is
computed using bead dimensions, filament cross-sectional area and material
flow multiplier. Invalid filament diameter/flow calibration affects all paths.

Start/end templates and their defaults are described in
[G-code templates](../gcode-templates.md). Blank templates mean “use default,”
not “emit nothing.” Defaults home/heat/shut down generically; they are not
validated for every printer. Review the complete output, especially before
using machine-specific macros or replacing the default sequence.

[Exact parameter reference](../reference/stage-settings.md#fdm_emit)
