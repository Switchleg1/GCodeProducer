[Documentation](../README.md) / [CAM](README.md)

# Slot, High engagement, Cut and HSM

The current machining engagement types are:

| Type | Default estimated radial engagement | Default base-feed modifier |
|---|---|---:|
| **HSM** (low horizontal engagement) | Below 15% | Tool HSM factor, initially 100% |
| **Cut** | 15% through 80% | Tool Cut factor, initially 100% |
| **High engagement** | **Above 80%**, below Slot | Machine modifier, initially 75% |
| **Slot** | Approximately 95–100% | Machine modifier, initially 50% |

HSM here names low horizontal engagement (labels say only *HSM*; the tooltip
carries the explanation), not a new adaptive clearing path
strategy. Air is a separate no-contact result, not a fifth cutting type.
The old user-facing names Low/Standard have been replaced by HSM/Cut. Stored
keys `low_engagement_feed` / `standard_engagement_feed` remain compatibility
aliases; the reference tables show their current labels.

## Contour

Contour uses the same bands and feed modifiers, but measures current
**height-field** material at the moving tip height instead of a planar slice.
Short XYZ subdivisions are measured the same way as planar moves (see
*Estimation method* below), on grid cells instead of polygons; newly swept
area is added so that previous cutter-disc removal cannot turn a full slot
into HSM.
This estimate includes actual emitted leads and prior operation removal.

The engagement feed controls are enabled for Contour. Normal cuts receive
the selected band factor; contacting lead-in moves use the lead base with that
factor. Lead-out carries on forward through cleared space at the cutting feed. Air-only entries/exits
skip the corresponding leads. Slot remains hand-neutral; the selected Contour
motion strategy is not reversed to force a climb/conventional hand.

Feature colours show the XYZ cutting band; lead moves keep Lead-in/Lead-out
colours and carry the engagement value/type in metadata. The engagement colour
mode uses that value. See [surface operations](surface-operations.md#contour).

## Machine thresholds and modifiers

**Libraries → CAM machine → Engagement** sets:

- `hsm_engagement_threshold` (default 15%; 40% before 0.1.11).
- `high_engagement_threshold` (default 80%; High is strictly above it).
- `slot_engagement_threshold` (default 95%; Slot starts at it).
- `high_engagement_feed` (default 75% of normal base feed).
- `slotting_feed` (default 50% of normal base feed).

Boundaries must satisfy `0 < HSM < High < Slot <= 100`.

**Keep the HSM boundary away from your usual stepover.** A side-by-side pass
with stepover *S* % of the diameter measures about *S* % radial engagement.
If *S* equals the HSM boundary, height-grid sampling noise of a fraction of a
percent flips the band between HSM and Cut every few millimetres (for
example a 40 % stepover with the old 40 % default). The bands, Preview colours
and — when the HSM and Cut factors differ — the feed then alternate along one
line. Machines saved before 0.1.11 keep their stored 40 %; change it under
**Libraries → CAM machine → Engagement → HSM / Cut boundary**. High is strictly
above its configured percentage (80.01% is High at the default), while Slot
starts at its configured threshold. Only floating-point roundoff is suppressed;
estimates near a boundary can vary along the path. Changing a boundary changes
classification, not physical engagement. Modifiers accept 1–300%, subject to machine maximum feed.

Tool profiles retain HSM/Cut modifiers. High/Slot defaults now belong to the
machine; old tool-level High/Slot fields are labelled legacy and do not override
the new machine default; they are hidden from the tool editor. Move calibrated legacy values to machine settings or
explicit operation overrides when migrating.

## Cutting hand follows uncut material

A full-width first slot cuts on both sides and has **no unique climb/conventional
hand**. It must not choose the direction of later clearing passes.

For the clockwise M3 convention, uncut material on the **right of travel** is
climb; on the left it is conventional. In an outside-to-inside annulus, after
the first neutral slot the uncut material lies inward, so subsequent climb
loops are **CW**, not the CCW winding used to finish against an outer wall.
A different remaining-material side can require the opposite winding.

The planner subtracts completed tool sweeps at their depths. Earlier operations
and tool changes do not reset this removal history. At a previously cleared
level, later operations see the removed material; deeper cuts see stock that
still exists below it. See [current material](material-state-and-leads.md).

Slot-dominated paths (at least 75% of their length near full engagement) are
neutral as a whole. Short closing/entry portions cannot establish their hand.
Meander alternates successive **one-sided** passes; neutral slots do not
advance it. Profile Middle estimates engagement/feed but has no requested-hand control;
Drill uses its lead/plunge feed instead of an XY engagement multiplier.

If uncut material switches sides inside one contour, reversing the whole loop
may not make every local segment climb. Significant mismatches produce an
**ENGAGEMENT WARNING** rather than silently claiming pure climb. There is no
general local curve-splitting/re-routing guarantee.

## Per-operation feed overrides and calculation

An operation's **Engagement feeds (% of tool feed)** can override each band:

- HSM, Cut and Lead-in at 0 inherit the tool.
- High engagement, Slot and Plunge at 0 inherit the machine.
- Explicit values 1–300% override only that one.

Lead-in and Plunge set the lead-in and plunge feeds as a percentage of the
tool feed. They are calculated before the operation's **Unlock Lead-in base
feed** / **Unlock Plunge feed** above, which override them.

The base feed comes from tool SFM/chip-load calculation or an unlocked manual
request. [Cutting data](cutting-data.md) explains units, material tables, RPM
ceilings, axial defaults and independent feed unlocks.

Example with base cut feed 800 mm/min: HSM 100%=800, Cut 150%=1,200,
High 75%=600, Slot 50%=400. Increasing Cut does not increase Slot. Contacting
every lead-in (planar or 3D) uses the independent lead base times its measured
band factor — normally Slot, so the operation's Slot override or the machine
Slot modifier. Normal cutting/link moves use their estimated band. A move down
into material is fed by its angle: level rate at 0°, lead-in rate at the
lead-in angle, plunge feed straight down, blended in between; steeper than
the lead-in angle it is shown as *Plunge*.

The rule is one function for every operation (`FeedPolicy` in
`core/cam/planner/`): *rate = base(motion phase) × factor(engagement band)*,
capped by the machine `max_feed`. Phase (rapid, approach, plunge, lead-in,
link, cut, lead-out) and engagement band are kept separately on every move;
see [CAM pipeline architecture](architecture.md). Positive `max_feed` caps cutting,
link and plunge rates. Air remains at capped base feed, not G0.

These percentages are **not calibrated chip loads or safety limits**. There is
no automatic chip-thinning feed increase. Use manufacturer/material guidance
and controlled tests when increasing any band above 100%.

## Estimation method and links

There is **one measurement** of how a move cuts, in
`core/cam/cut_contact.py`, and everything uses it: the Adaptive fronts (which
are held to a limit), the passes along the walls after them, the feed planner
(band and cutting hand of every move) and `tools/audit_linear_air.py` (the
replay of a finished program).

The cutter is a circle moving along a heading. It has already swept everything
behind it, so only the half of its edge that faces forward can touch material.
On that half:

- the **width** is how far across the cutter, square to its travel, the
  touched edge reaches, as a share of the diameter. A straight cut of radial
  depth *a* has width *a* / diameter; a slot has 100 %. The bands (Slot, High,
  Cut, HSM) and the Adaptive limit (its Stepover) are both stated in this
  width, so a move the Adaptive planner held to 20 % is not labelled wider by
  the feed planner;
- **left** and **right** are the parts of that width either side of the
  travel; they decide the cutting hand;
- the **contact angle** is how much of the edge is in material.

Material kept as polygons at one depth is measured exactly, from where the
cutter circle crosses its outline, every quarter of a cutter radius along the
move. Material kept as a height field (Contour, the audit tool) is measured by
testing 64 points along the same half of the edge. `tests/test_cut_contact.py`
holds the two to the same answers on the same cuts (within the grid's cell
size). Leading-edge contact catches heavy entry even when a connector's
centreline is in previously cleared space, and a move that only grazes
material reads 1 %, never Air.

Until 0.2.97 the feed planner used a different estimate (occupied chords
across the cutter at a few stations) from the one the Adaptive planner limits.
On the Mini Yoda check (4 mm cutter, 20 % limit) the replay found 274 mm of
feed labelled HSM that cut wider than 0.9 mm, up to 3.7 mm; with the one
measurement it finds 0.2 mm. About 2,000 of 38,000 moves changed from HSM to
Cut, and the estimated machine time from 2,354.8 to 2,356.2 s.

After a model-limited Adaptive Pocket the log states what the fronts and the
passes along the walls came to on this measure, for example *passes along the
walls (not held to the limit): widest cut 100% of the cutter, 484 of 707 mm
over the 20% limit*. The wall passes are measured, not yet limited.

Peak sampled contact is used conservatively. Balanced frontal entry is neutral
even when classified High rather than Slot. One-sided feed links opposing the
requested hand are replaced by retract/position/plunge; geometrically admissible
neutral entries remain eligible for stay-down, at the heavier-cut rate.

The planar planner uses depth-tagged sweeps. The emitted-motion pass separately
updates a height field for display and movement checking; Contour uses that
current height field for its XYZ engagement estimate as described above. These are **2.5D
estimates**, not tooth-level telemetry or a full 3D stock/fixture simulation.
Within-path overlap/re-tracing can be conservative; actual axial engagement,
V-bit/ballnose contact width, deflection and chatter are not predicted. M4
posts do not automatically invert the M3 hand convention.

## Inspecting output

- Feature colours distinguish Slot (orange), High engagement (red/orange),
  Cut (green), HSM (blue) and Air (grey). Leads have separate features.
- **Colour by Tool engagement (CAM)** shows normalized estimated contact.
- **Colour by speed** shows actual F after factors/caps.
- G-code comments/metadata identify conditions such as `slot 100% engagement;
  neutral` or `cut 40% engagement; climb`. Stay-down comments remain identifiable.
- Logs summarize estimated bands, neutral paths, reversals, rates and warnings.
- **Show → Material** and the operation-output selector show calculated stock
  after each operation; the path slider is not a per-move removal animation.

### Illustrated annular example

![Feature-coloured engagement example](../pictures/cam-pocket-engagement-features.png)

![Estimated radial engagement example](../pictures/cam-pocket-engagement-estimate.png)

These earlier captures illustrate the classifier before the current HSM colour
and material-surface display; the outer first slot is neutral, not conventional.
They are generated-view examples, not measurements or calibrated recipes.
New material/lead examples are indexed in [pictures](../pictures/README.md).

## Existing projects

Review regenerated output: classification names, default High threshold and
machine ownership of High/Slot modifiers have changed. Existing tools retain
fixed-rate mode until their SFM/chip-load calculation is explicitly enabled;
newly created tools start in calculated mode. Existing operations retain their
saved explicit stepdown unless automatic axial depth is selected.

Legacy CLI silhouette generation does not have operation-level removal history
and therefore retains uniform machine-capped tool feed rather than pretending
to have measured engagement. Use operation-driven CAM for these classifications.

[Cutting data](cutting-data.md) · [Material state and leads](material-state-and-leads.md) ·
[Strategies/linking](toolpaths.md)
