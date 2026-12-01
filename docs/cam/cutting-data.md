[Documentation](../README.md) / [CAM](README.md)

# Machining materials, SFM, chip load and axial depth

Machining-material data is **not the FDM filament library**. Select a category
in **Model → Material / stock → Machining material**:

- Soft wood
- Hard wood
- Soft plastic
- Hard plastic
- Non-iron metal
- Steel

The free-text material description and density remain available. The category
selects the relevant row of each tool's cutting-data table; density does not
calculate feeds or RPM.

## Per-tool, per-material table

In **Libraries → Tool**, each material category has its own:

| Setting | Unit | Purpose |
|---|---|---|
| SFM | feet/minute | Requested surface-speed ceiling |
| Chip load | mm/tooth | Nominal linear feed per flute revolution |
| Pocket axial depth | % of tool diameter | Default depth/pass for Pocket (flat or limited by the model surface) and, for now, Drill |
| Profile axial depth | % of tool diameter | Default depth/pass for Profile on every side: Outside, Inside and Middle |
| Contour axial depth | % of tool diameter | Default depth/pass for Contour |

Illustrative axial defaults are **25% D Pocket, 40% D Profile, 15% D
Contour**. They can vary for every tool/material pair. For a 6 mm tool, these
request 1.5, 2.4 and 0.9 mm respectively, before the tool's positive **Max
depth/pass** ceiling. Do not confuse these axial percentages with radial
engagement.

Since 0.2.104 Profile Middle takes the Profile depth like the other sides. It
cuts the cutter's whole width, so 40% D may be more than you want there:
lower the tool's Profile axial depth for that material, or unlock the
operation's depth of cut. Contour has its own setting, which replaced *Slot
axial depth*; a value saved in a tool's Slot axial depth is not carried over,
so Contour starts from 15% until you set it.

## The built-in tool catalogue

A new library starts with these 61 cutters, numbered from T1 (an existing
library gets them with **Libraries → Tools → Add built-ins**). Since 0.3.8
they replace the two fixed-rate end mills the library used to start with, *3
mm flat endmill* and *6 mm flat endmill*; a library that has those keeps them
until you delete them:

| Kind | Sizes |
|---|---|
| End mill, 2 flutes | 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10 mm; 1/16, 3/32, 1/8, 3/16, 1/4, 5/16, 3/8, 1/2 in |
| Ball nose, 2 flutes | the same eighteen sizes |
| O-flute, 1 flute | 2, 3, 4, 6, 8 mm; 1/8, 3/16, 1/4, 3/8, 1/2 in |
| V-bit | 30°, 60° and 90° at 1/4 in; 60° and 90° at 1/2 in and at 6 mm |
| Engraver, 1/8 in shank | 10°, 15°, 20°, 30° with a 0.1 mm tip; 20°, 30°, 45° with 0.2 mm; 60° with 0.1 mm |

Each has *Calculate from SFM / chip load* on, its own T number, a typical
flute length (for a V-bit or engraver, the height of its cone) and **no
stickout**: that is how far the tool stands out of your collet, so measure
and enter it. Max depth/pass is one diameter.

**O-flutes** are single-flute end mills for acrylic, other plastics and
aluminium: the one wide flute clears chips before they melt or weld to the
cutter. They take the same chip load per tooth as a two-flute cutter of
their size, so at the same spindle speed they feed at half the rate, which a
slow machine can reach.

**Where the cutting data come from.** They are for **solid carbide** cutters
(since 0.3.9; before, the chip loads were the lower, HSS-era figures), as
starting values generated from one table (`CATALOG_CUT_DATA` in
`core/libraries/libraries_constants.py`), not a manufacturer's
recommendation:

| Material | SFM | Chip load at 1/8 in | 1/4 in | 3/8 in | 1/2 in | Pocket / Profile / Contour depth |
|---|---|---|---|---|---|---|
| Soft wood | 2,000 | 0.004 in (0.10 mm) | 0.009 (0.23) | 0.015 (0.38) | 0.019 (0.48) | 25 / 40 / 15 % D |
| Hard wood | 1,600 | 0.003 (0.08) | 0.008 (0.20) | 0.014 (0.36) | 0.018 (0.46) | 25 / 40 / 15 |
| Soft plastic | 1,200 | 0.003 (0.08) | 0.007 (0.18) | 0.010 (0.25) | 0.012 (0.30) | 25 / 40 / 15 |
| Hard plastic | 1,000 | 0.002 (0.05) | 0.006 (0.15) | 0.008 (0.20) | 0.010 (0.25) | 25 / 40 / 15 |
| Non-iron metal | 1,000 | 0.002 (0.05) | 0.003 (0.08) | 0.004 (0.10) | 0.004 (0.10) | 10 / 20 / 10 |
| Steel | 350 | 0.0005 (0.013) | 0.001 (0.025) | 0.0015 (0.038) | 0.002 (0.05) | 5 / 10 / 5 |

- Chip loads for wood and plastic are the low ends of the ranges published
  for solid-carbide spiral router bits (CNC Router Store's chip-load chart,
  from its makers' data); aluminium is that chart's figure, which assumes
  lubrication; mild steel uses typical values for two-flute carbide end
  mills, steel not being on router charts. Between the four sizes the chip
  load is interpolated; below 1/8 in it shrinks in proportion to the
  diameter (a 1 mm cutter takes a third of a 1/8 in one).
- Surface speeds are carbide speeds: 1,000 SFM for aluminium (900 to 1,200
  is common for uncoated carbide; since 0.3.10, before 800) and 350 for mild
  steel, about three times what HSS runs at. In wood and plastic the
  spindle's maximum usually sets the speed anyway.
- A ball nose takes 80 % of the end mill's chip load. A V-bit is fed as half
  of a 3 mm end mill and an engraver as half of a 1 mm one: a pointed cutter
  is fed for the small width it cuts at, not for its shank.
- **These are production carbide figures, and much higher than before.** A
  1/4 in two-flute cutter in hard wood at 24,000 rpm asks for about 9,750
  mm/min. On a light router the machine's Max feed limits it, and the
  spindle is slowed with it so the chip stays as thick as asked (see below).
  A single-flute cutter then keeps twice the spindle speed. Lower the tool's
  chip loads if it chatters; hobby charts give a third to a half of these
  values.

**They were not taken from FSWizard** or any other commercial calculator:
its figures are a paid product's data and are not published as tables. If
you have a licence, enter its values for your cutters (or keep them in a
JSON file and import it, see
[profiles](../profiles-and-state.md#import-export-and-built-ins)); the tool's
own table always wins over these defaults.

Things the defaults will run into, by design:

- **Spindle limits.** The surface speed asks for a spindle speed; the machine
  caps it (shown in orange). A large cutter in steel wants fewer rpm than a
  router's minimum (a 6 mm end mill at 350 SFM is 5,660 rpm): the operation
  is then refused rather than run too fast. Lower the machine's minimum only
  if the spindle really goes there.
- **Machine feed limit** (since 0.3.12). When the calculated cut feed is above
  the machine's **Max feed**, the spindle speed is lowered in the same
  proportion, so each tooth still takes the chip load asked for, and the feed
  is the Max feed. Everything that follows from the cut feed is then worked
  out from the limited one: the lead-in and plunge feeds and the engagement
  feeds (Slot, High, Cut, HSM, as percentages of it). The Operation pane shows
  the spindle speed and the feed in orange, saying why. The spindle is not
  taken below the machine's **Spindle min**: there it stays, and the chip is
  thinner than asked (said so). An unlocked spindle speed is yours and is
  kept; an unlocked feed above the Max feed is still capped move by move.
- **Spindle limit, the other way round.** Whatever sets the spindle speed
  (the cutting data, the machine's or the tool's cap, an unlocked speed on
  the operation), the feeds are those for that speed: the cut feed is
  chip load × flutes × the speed in use, and the lead-in, plunge and
  engagement feeds follow from it. A tool with the calculation off has a
  fixed feed for its fixed speed; at any other speed its feeds change in the
  same proportion (since 0.3.13 also for an unlocked speed). The spindle
  speed shows in orange when capped, saying the feeds follow.
- **V-bits and engravers are planned as flat cutters of their diameter.**
  The angle shapes the Preview and the material display only; carving depth
  and width are not worked out from it.

The initial SFM/chip-load values are **demonstration data**, not manufacturer
recommendations for arbitrary endmills or material grades. Review them against
actual tool geometry, coating, material, workholding and machine capability.

![Per-tool machining-material table](../pictures/cam-tool-material-table.png)

The actual editor capture shows one category's fields. Each of the six
categories has its own values on each tool. The numbers shown are illustrative.

## Automatic calculation

Enable **Calculate from SFM / chip load** on a tool after calibrating its table.
New tools created through Libraries start with this mode enabled. Existing
and starter tools retain fixed-rate mode by default so updating the program
does not silently replace previously configured speeds.

![Tool calculation mode and ceilings](../pictures/cam-tool-calculation.png)

For automatic tools:

```text
SFM RPM ceiling = SFM × 304.8 / (π × diameter_mm)
selected RPM    = floor(min(SFM RPM ceiling, machine spindle_max, tool max_spindle_rpm))
normal feed    = chip_load_mm_per_tooth × flute_count × selected_RPM
lead base feed = calculated normal feed × tool lead_feed_percent / 100
plunge feed    = calculated normal feed × machine Plunge feed modifier / 100
```

With calculation off the tool's **Fixed lead-in feed** is the lead base, and
the plunge feed is the fixed tool feed × the machine's **Plunge feed modifier**
(default 30 %, in the machine's Engagement settings below the Slot feed
modifier).

Order: these defaults are calculated first; the operation's **Engagement
feeds** *Lead-in* (blank = tool default) and *Plunge* (blank = machine
default) then replace them with a percentage of the tool feed; finally the
**Unlock Lead-in base feed** / **Unlock Plunge feed** values above override
whatever was calculated.

This chooses the fastest RPM **within all those ceilings** (whole RPM, never rounding above SFM), not the machine's
maximum regardless of the material SFM. The conversion constant accounts for
feet-to-millimetres. Default tool RPM ceiling is 24,000 and automatic lead-feed
percentage is 35%; both need hardware-specific review.

If the chosen RPM is below the machine's minimum, generation fails instead of
silently overspeeding the material to reach that minimum. Configure a compatible
machine/tool/material combination. Nonpositive/invalid feeds and RPM are errors.

Example: 200 SFM and 6 mm diameter give about 3,234 RPM. With three flutes and
0.02 mm/tooth, nominal feed is about 194 mm/min. A tool ceiling below that RPM
reduces both RPM and calculated feed. A router whose minimum is 6,000 RPM
cannot safely satisfy this SFM ceiling merely by clamping upward.

## Manual unlocks and effective output

Each operation has independent checkboxes:

- **Unlock Spindle RPM:** request your own RPM, still bounded by tool/machine
  maximum and checked against machine minimum.
- **Unlock Normal cut base feed:** replace the calculated/fixed base cutting
  feed with your own mm/min value.
- **Unlock Lead-in base feed:** replace the calculated lead-in/ramp feed.
- **Unlock Plunge feed:** replace the calculated feed for moves straight down
  into material.

The calculated summary names the **stock machining category**, the actual
process percentage (for example **Non-iron metal • Pocket 25% D**), effective
RPM, requested base feeds and resolved depth/pass. A capped depth also shows
the original request (for example `0.500 mm (capped from 1.400)`). Positive machine `max_feed` caps emitted G1 rates.
Normal cuts and stay-down links additionally use their engagement modifiers.
Contacting lead-in segments use the machine Slot modifier on the lead base
feed; lead-outs carry on at the cutting feed so the speed does not change
where the cutter leaves the wall. **A move down into material
is fed by its angle**: from the rate it would have level (cut, link, lead-in …
with its engagement modifier) at 0°, blending to the lead-in rate at the
operation's lead-in angle, then on to the plunge feed straight down (in 5 %
steps of each span, so it never gets faster as it gets steeper). A descent
steeper than the lead-in angle (a straight plunge entry, or a 3D path dropping
down a slope) is shown as *Plunge* in Preview; its feed is never above the
cut base. A descent through verified air is an approach at the lead base.

```text
0° … lead-in angle:   level rate  →  lead base × modifier
lead-in angle … 90°:  lead base × modifier  →  plunge feed
``` Drill uses its
plunge feed, not an XY band.

Unlocking one feed does not implicitly unlock/change the other. An automatic
lead base is derived from the calculated chip-load feed, not from a manual
normal-feed override. Inspect actual output F values and speed colouring.

Spindle selection is applied at startup, tool changes and operation RPM changes.
The emitter establishes the selected clockwise M3 RPM before cutting even if
custom start text left another spindle setting. Start/end template variables
see the selected base cutting values. Custom posts must still be controller-
qualified; this is not automatic work-offset/tool-length setup.

## Automatic versus explicit stepdown

**Unlock depth of cut** sits immediately below **Unlock Normal cut base
feed** on each operation, with a **mm/pass** field. It is unchecked for new
operations: the disabled field shows the tool/material axial default,
capped at tool Max depth/pass. Check it to request an independent operation
stepdown. It does not unlock or change cut feed, plunge/lead feed or RPM.

![Operation depth-of-cut override beside feed overrides](../pictures/cam-depth-of-cut-override.png)

The capture requests 0.4 mm/pass (and unlocks Climb as the cutting direction)
while keeping the normal feed, RPM and lead feed inherited; the summary line
reads *Operation depth override*. Values are illustrative, not a qualified cutting recipe.
A checked override is still capped by tool Max depth/pass; the requested
value stays editable while the summary shows the resolved depth. The old
*Tool/material axial depth default* checkbox and separate Stepdown row have
been replaced by this inverse checkbox, using the same saved operation
fields. Existing manual stepdowns reopen with the override checked; existing
automatic depths reopen unchecked.

### Which saved table is used?

Auto depth selects **tool + machining material + operation kind**, not a
single tool-wide percentage. For a 4 mm tool with Soft wood Pocket = 10%
and Non-iron metal Pocket = 25%, a Non-iron metal setup requests **1 mm**,
not 0.4 mm. A Profile operation uses that material's Profile percentage, not
its Pocket percentage. Nothing copies wood data into a metal table.

![Automatic depth names its material and percentage](../pictures/cam-auto-depth-material-source.png)

Libraries → Tools always keeps cutting tables in this order: **Soft wood,
Hard wood, Soft plastic, Hard plastic, Non-iron metal, Steel**. Non-iron metal
is second from the bottom. When opened from CAM, the active table is marked
**active CAM material** and named in the hint, but is not moved to the top.
Every material remains separately editable.

![Wood tables begin the fixed material order](../pictures/cam-material-table-order.png)

![Active non-iron table remains above Steel](../pictures/cam-active-material-cutting-table.png)

These captures use illustrative 4 mm tool values, not qualified cutting data.

Model-limited Pocket and Contour have no axial column of their own: Model-limited Pocket uses
the material's **Pocket** percentage and Contour uses **Slot**. Both generate
successive depth-limited passes. Unlock *depth of cut* to choose the increment
directly; the tool's positive Max depth/pass still caps it.

If a saved Pocket axial percentage appears not to affect the cut, check:

- **Unlock depth of cut** is unchecked; a checked, saved explicit stepdown
  is intentionally independent of the tool table.
- You edited the table for the **machining material category selected in
  Material / stock** (each category has a separate Pocket axial value).
- Tool **Max depth/pass** may cap the result. For example, 35% of a 3 mm
  diameter requests 1.05 mm, but a 1 mm cap still yields 1 mm passes.

Library Save explicitly commits pending numeric input; you do not need to
press Enter or click another field before saving.

The selected process type controls this default. A Pocket operation can begin
with a full-width slot at the Pocket depth; radial Slot feed classification
does not silently replace that operation's axial request. Reduce depth or
choose a Profile with side Middle if the entry requires a smaller axial load.

## Engagement settings and compatibility

The user-visible types are **Slot**, **High engagement**, **Cut**, and
**HSM** (the label is short; its tooltip explains low horizontal engagement). Machine settings own High/Slot thresholds
and feed modifiers. Tool profiles own the reusable HSM/Cut factors; operations
can override any factor. See [engagement and feeds](engagement-and-feeds.md).

Stored keys `low_engagement_feed` and `standard_engagement_feed` remain readable
for compatibility, but their current labels are HSM and Cut. Old tool-level
High/Slot fields remain readable but hidden in the tool editor (legacy in the
reference); move those choices to the machine or
explicit operation overrides. Do not assume legacy percentages override the
new machine defaults. Review rates when migrating calibrated projects.

[Exact tool fields](../reference/profile-settings.md#cam-tool) ·
[Material state and leads](material-state-and-leads.md)
