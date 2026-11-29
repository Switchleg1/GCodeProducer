[Documentation](../README.md) / [CAM](README.md) / [Clearing toolpaths](toolpaths.md)

# Wavefront clearing

> **Adaptive clearing in the application uses this planner** for Pocket and
> model-limited Pocket (see [Adaptive clearing](toolpaths.md#adaptive-clearing)).
> The command line tool `tools/hsm_wavefront.py` also writes XY previews and
> XYZ programs for a viewer; those are marked incomplete and are **never to
> be run on a machine**.

The wavefront replaces candidate-by-candidate peel picking with one rule:
grow the area the cutter has already cleared by one stepover, then cut the
new edge. The cuts form concentric fronts that spread from each start point
into every corner. The aim is a peel of even thickness, round motion that
lets the machine hold its feed rate, and as little travel as possible outside
the cut.

## How a pocket is planned

The planner keeps the stock on the left of every cut, spiral and helix. With
an M3 (clockwise) spindle that is conventional milling, so for **Climb** the
application plans the mirror image of each depth and mirrors the result
back: every cut then keeps the stock on its right, and the helix's orbit
turns the same way as the spiral after it. The operation's cutting direction
(or the machine's) is followed:

- **Climb**: every cut climb. A front is always cut from the same end, so
  after a long front the cutter travels back over cut ground to start the
  next (on the Mini Yoda about 70 % of the link feed).
- **Conventional**: every cut conventional (planned as is).
- **Meander**: each front is cut from whichever end is nearer the cutter
  (`clear_pocket(both_ways=True)`), climb one way and conventional the
  other. Link feed on the test shapes fell by 36–88 % and estimated time by
  7–28 %; the Mini Yoda session went from 3,374 to 2,339 s. Not for metals
  that gall when cut conventionally. Before 0.2.33 the application's adaptive
paths were conventional (Mini Yoda, Z-4: 17,791 mm conventional, 48 mm
climb; now 17,718 mm climb, 36 mm conventional), which also made the turns
at the end of each cut and back to the next run the wrong way round.

1. **Cutter-centre region.** The pocket is shrunk by the cutter radius. A
   cutter centre anywhere inside that region keeps the cutter inside the
   pocket.
2. **Start islands.** The region is split into lobes wherever a neck is at
   least twice as narrow as the areas it joins. Each lobe gets one start at its
   widest spot. Round a boss a milder narrowing counts (1.15 times): fronts from
   a single start would have to wrap round the boss both ways and fan out at its
   corners, so a square pocket with a boss gets a start in each corner. A pocket with a single lobe gets two starts a third of the way
   in from each end if it is at least twice as long as it is wide, otherwise
   one start. `--islands` and `--placement` override this choice.
3. **Entry.** Each start is entered with a helix. The helix is modelled
   (its floor sweep is removed from the stock), not written to the preview.
4. **Spiral.** From the helix floor, the cutter spirals out in one continuous,
   clockwise cut until the circle touches the nearest wall, then rolls off
   inward. The laps are close together round the helix and widen with the
   radius, so the cut stays near the limit; their widest spacing is three
   quarters of the limit's width (Stepover × cutter diameter, at least
   0.5 mm where the limit allows it). The distances a front may advance by
   are shares of the same width, down to 0.12 mm. Before 0.2.86 both were
   fixed in millimetres (spiral 0.5 mm, fronts up to 1 mm), so with a 4 mm
   cutter every setting from 12.5 % up cut the same spiral. The helix itself
   is a ramp at the cutter's full width whatever the Stepover; its load is
   set by Lead angle and the plunge feed.

   **Easing a stretch back (0.2.87).** A front usually meets the stock in
   several stretches: the band it advances into, and lumps earlier passes
   left near their ends. Where an earlier pass turned, the stock has a hollow
   that wraps the cutter, and for under a millimetre of travel the cut is
   wider than the stepover. Until 0.2.87 one such spot had the whole front
   refused and cut again at a smaller stepover, so most fronts ran at about
   half the limit. Now only the stretch that is over is changed: it is moved
   toward cleared ground in proportion to how far it is over
   (`relief.relieve`), quickly before the spot and slowly after it (a heading
   a few degrees into a wall widens the cut by a good share of the limit).
   A short stretch that still does not pass is left standing for a later
   front; a long one, or one eased back so far that the next stepover down
   would remove more per millimetre, sends the whole front to that stepover
   as before. Engagement still varies: every front starts and ends at
   nothing, and lumps are thin. On the Mini Yoda replay at 40 % the share of
   cutting feed above half the limit went from 52-62 % to 79-83 %.

   **Scraps against the wall (0.2.91).** In the application the fronts leave
   the wall alone: the band within a cutter radius of it is finished by a
   pass along the wall after the depth. As the fronts close on a wall they
   break into short arcs that cut only inside that band, each a few mm2 and
   each reached by a link or a lift and a new entry. A stretch of front
   shorter than 5 cutter radii whose cut lies wholly in the band is no longer
   made; its stock is left for the wall pass with the crescents (the log's
   "along the walls" figure includes it). Longer stretches along a wall are
   still cut by the fronts. On Mini Yoda at 20 % the first depth went from 25
   paths (12 of them under 3 mm) to 4, and the stock left along the walls
   from 57 to 156 mm2. The wall pass steps in to that stock in pieces of its
   own, so it grew from 2 paths to 10. Replayed, the wall pass removes stock
   wider than the limit along most of its length (as it did before, on less
   stock): it is not held to the limit the way a front is.
5. **Fronts.** The cleared region is grown by one stepover and clipped to the
   pocket; the new edge is the next cut. Each island grows as if it were alone,
   so its fronts stay concentric where two islands meet. Where two islands can
   reach the same ground, the island whose spiral edge is nearer takes it. The
   last island cuts through into space the earlier ones opened.
   **One way round a boss:** where a single spiral fills the channel between
   the outer wall and a boss, its two sides would each send a front round, to
   meet head-on on the far side in a narrowing pinch. Instead the half of the
   spiral behind is treated as still uncut and one front is followed all the
   way round; its last passes go straight through the spiral, cutting only
   the two corners beside it. Elsewhere the front nearest the cutter goes next.
   **Several starts round a boss** (the square with a boss has one in each
   corner): the channel is cut across at every start, from the boss to the
   start and on to the outer wall square to the way forward. Every spiral is
   cut first, in order round the channel. Then each start sends one front
   forward across its own stretch and straight on through the next spiral,
   as in the ring; the last spiral cut works first, and each front ends where
   the next begins, so no lift is added. An outer corner beside a start falls
   to the stretch arriving there, whose front runs straight on into it.
6. **Ends at the wall.** A front that reaches the wall does not stop square
   against it. Depending on where it is and the angle at which it arrives, it
   does one of four things:
   - **Crosses as one bow** in a narrow channel whose walls are within 8° of
     parallel and up to about 15 mm apart (for a 4 mm cutter): the cut comes
     in along one wall, curves out across the channel at right angles to the
     walls (square to both walls it spans, not along the slant of the front,
     so curved channels and boss corners do not drift), curves onto the other wall tangentially and runs back along it.
     Every pass is the last one moved on by a stepover. Two separate hooks
     would be tight corners on so short an arc. Behind a front still curved
     from the spiral the straight crossing is set back until it is nowhere
     further from cleared ground than the front: it takes the two flanks,
     passes through air in the middle, and the front is straight after a few
     passes. Where the bow is still too heavy, separate hooks are tried
     instead.
   - **Runs on along the wall** if it arrives at a shallow angle, as beside a
     spiral.
   - **Hooks round** onto the wall if it arrives steeply: it continues its own
     curve, meets the wall tangentially heading back toward cleared ground, runs
     along it, and turns off into the pocket. The hook radius is up to twice the
     cutter radius. Successive hooks nest one stepover apart.
   - **Rolls back** onto the previous front when neither shape is possible.

   Either way, the end follows the wall back until it reaches wall that earlier
   cuts already cleaned, plus 0.75 mm of overlap. Every stretch of wall is
   therefore passed along at least once and no wall pass is needed afterwards.
   The wall is not followed where the cleared area falls away from it, nor
   round a corner onto another wall (more than 40° of turn within 2 mm),
   which often leads into an arm still full of stock. The start of each cut
   mirrors its end.
7. **Stepover.** Each cut is replayed against the live stock and its contact
   angle is sampled every 0.1 mm. A cut over the contact limit (60° by default)
   is refused and retried at the next smaller stepover, near the failure only:
   1.0, 0.8, 0.65, 0.5, 0.45, 0.4, 0.35, 0.3, 0.25, 0.2, 0.15 and 0.12 mm.
   Nothing over the limit is kept. A refused front is retried lighter
   before any other front is tried: trying the others at the same heavier
   stepover first refused them too, and the lighter retry then cut one front
   in each arm in turn, crossing the pocket between arms on every pass. Below 0.5 mm the steps are 0.05 mm apart,
   so a cut that just misses at one step loses little at the next; with
   0.1 mm steps the slot and ring jumped between 0.4 and 0.2 mm passes.
   At 0.35 mm or below a cut may also roll off before the wall instead of
   sweeping it. Beside a spiral that only touches the wall there is no clean
   wall to run back onto, and without this the first fronts fell to 0.12 mm.
8. **Links.** Cuts are joined by stay-down feed moves through space already
   cleared, routed along the edge of the cleared region and pulled taut. Every
   link is checked to keep the whole cutter clear of the live stock. The
   route is then made into a chain of curves through its corners, leaving
   the cut before along its heading and arriving along the heading of the
   cut after, so the machine need not stop at either end or at a corner.
   The curves are checked the same way; shorter handles are tried before
   the straight route is kept as it was. Sharp turns (over 45° between
   0.5 mm steps) in links fell from 134 to 40 on the rectangle, 285 to 64
   on the L-shape, 302 to 149 on the cross and 461 to 18 on the ring; the
   links grew by 5–17 % (ring 2,323 → 2,728 mm), since curves are longer
   than corners. The
   preview shows a lift (G0) only where no such route exists: the first cut,
   and moving from one island to the next.
9. **Corners.** The fronts swallow a corner once it is within a stepover,
   so the cutter centre never reaches it, and 1–3 mm² were left in every
   square corner. After the fronts, the cutter creeps into each corner along
   one wall and then the other: each move runs in from clean wall to a point
   nearer the corner and backs out along its own track, and goes no deeper
   than 0.3 mm into stock. These moves are judged by depth, not contact
   angle: deep in a corner the stock left is a crescent hugging the cutter,
   which reads 90–115° of contact however thin it is. A corner is any place
   where the wall turns by more than 30° within 2 mm, so chamfered or
   polygon-rounded corners count. Corner moves that would need a lift are
   skipped.
10. **Finish on leftovers.** Last, the cutter follows the pocket wall only
   where stock thicker than 0.02 mm is still on it, first 0.3 mm off the wall
   and then on it, each stretch checked against the contact limit. This takes
   the skin the last front of a channel leaves because no later front sweeps
   back over it. Clean wall is not passed again. `--no-wall-finish` skips it.

## Offline stock comparison

`python tools/compare_yoda_stock.py Mini_Yoda.nc overlay.svg` compares layer 0
of the supplied linear NC against its saved rectangular blank, at Z−2 with a
4 mm flat cutter. The [overlay](../pictures/yoda-stock-overlay.svg) shows remaining stock:
grey in both models, blue in 0.2 mm grid cells only, red in the sweep section
only (0.005 mm arc tolerance). This compares stock before Preview decimation;
it is not an engagement or safety check. The tool also times hybrid stock queries:
0.5 mm blocks store lower/upper height bounds, with unresolved queries delegated
to local cutter sweeps. Whole-cutter checks at a fixed depth inspect every
potentially occupied block under the buffered move. NC planning across clearing strategies uses
this check as an additional veto on direct or dogleg travel at depth; it never
overrides an existing rejection. Material Preview for untabbed jobs with linear
flat-endmill cuts uses the same stock representation regardless of strategy.
Operation snapshots use up to 12 representative depths (prioritizing flat floors,
then sampling ramp depths; 0.005 mm XY section tolerance). Ramps
are terraced in Z. Preview preserves protected tab roofs and follows XY G2/G3
arcs (incremental I/J or signed R, including helical Z). Ball noses and pointed
V-bits/engravers with a specified included angle use 12 inscribed cutter bands:
this can show slightly more stock, not a flat-bottom groove. Unsupported profiles
and arc modes revert to grid Preview. Sampled height statistics, feed selection
and motion checks do not use these display approximations.

## The selected area is a wall

The selected area, grown by **Overcut**, is a boundary the cutter does not
cross, whether there is material beyond it or not: Adaptive's cutter centre
stays a cutter radius inside it and its edge comes right up to it,
everywhere along it. **Stock to leave** is kept from the part only (its
shadow at each depth and the holding tabs), not from that boundary. Before
0.2.40 the area was first pulled in by the stock to leave and then pushed
back out at the blank's edge by the material boundary, so the distance from
the paths to the edge changed along it. Measure clearance from the intended
edge: with zero Overcut a 4 mm cutter centre must stay 2 mm inside the
selection; with 3 mm Overcut it may travel 1 mm outside the selection.
An air move at cutting depth is subject to the same boundary. With allocated
stock the adaptive feed planner checks air classifications against a second
height grid: it credits a cell only when the cutter covers the whole cell,
and tests every cell the cutter could touch. A borderline cut gets a cutting
feed rather than an air feed. This does not check holders or cutting loads.
Contour and raster clearing keep their earlier rule.

## Walls: roll off short of them (the application)

A pocket's walls — the part's, and the edge of the zone (the blank edge
with its material boundary) — are walls the cutter does not cross. In the
application each front now **turns off short of the wall** instead of
hooking along it: a cutter radius before the wall it leaves its course on a
quarter circle of a cutter radius curving away from the stock, and stops
where that circle would leave the pocket. It finishes running beside the
wall, toward cleared ground, so the link carries straight on from it. The
crescent each front leaves against the wall stays; it is reported as
*mm² along the walls* in the log. At the blank edge **Overcut** removes it;
on the part, the finishing operation does.

So that the planner does not chase those crescents, stock within a cutter
radius of the pocket's edge no longer counts as left: there are no corner
creeps, no wall finish, and rest passes and fresh helix entries only go
after stock off that band. Only where stock off the band would still be left
— a channel too narrow for a helix or a front — do rest passes follow the
wall, as the only way in. `clear_pocket(wall_pull_back=False,
wall_profile=False, leave_wall_crescents=True)` plans this way; the
command-line tool and the earlier hook behaviour are unchanged.

| Test shape (60 × 30 class, 4 mm cutter) | Left along the walls | Link turns over 90° |
|---|---|---|
| Rectangle | 29.8 mm² | 0 |
| L-shape | 35.1 mm² | 0 |
| Cross | 30.0 mm² | 0 |
| Square with a boss | 56.0 mm² | 0 |
| Ring | 71.5 mm² | 0 |
| Slot | 37.3 mm² | 0 |
| Two-lobe fixture | 70.3 mm² | 0 |

None needed rest passes, so nothing went over the limit. On the Mini Yoda
(session now Z0 to Z-5, 10 %), the program's turns of more than 120° fell to
4, 3 and 24 at the three depths (from 776, 746 and 889 with hooks), with
14–20 mm² left along the walls per depth; complete, no safety findings,
151 s to compute, about 3,900 s estimated machining.

## Links: leaving and joining the cuts

A cut that ends against a wall finishes with a hook along the wall, heading
back toward cleared ground; the next cut often starts square off the wall.
Before 0.2.35 the stay-down link between them could rarely be made tangent
to either, so the cutter stopped and reversed — on the test shapes 1–10 % of
link ends turned back by more than 150°, on a Mini Yoda depth over 500. Now:

- **The link leaves along the hook.** A front's cut keeps 1.5 cutter radii
  of its own shape after it leaves the stock (it was 1 mm), so the hook's
  turn off the wall is part of the cut and the link carries on from it.
- **The route walks round the cleared area away from its edge** (half, then
  a quarter of a cutter radius in) where it can. Along the very edge it ran
  a cutter radius from the stock, where no curve can bend without touching it.
- **Arc, straight, arc.** If no curve through the route's corners fits, the
  link turns round on the widest circle that fits (a cutter radius, a half,
  a quarter): along the cuts' own headings if it can, otherwise off them by
  30°, 60° or 90° at most — a rounded corner instead of a reversal. It is
  checked against the pocket's centre region and the live stock, not the
  cleared region alone (a cut ends against the stock it has just left, so a
  tangent curve always started outside that).
- **A cut that starts square to a wall is joined along the wall.** The link
  arrives along up to 3 mm of clean wall and turns into the cut: a corner of
  90–125° instead of 180°. It also uses the cut's own run-in where the cut
  was trimmed to the stock it meets.
- A cut's heading at its ends is taken over 0.2 mm, not its first step
  (which can be a few points closer than a micron, with no direction).

On every test shape no link end now turns back by more than 150° (rectangle
from 9.5 %, cross from 7 %), and over 95 % leave and join within 30°. The
links are longer on some shapes (rectangle 1,643 to 1,722 mm, cross 1,957
to 2,382 mm) and shorter on others (square with a boss 3,407 to 3,333 mm). On the Mini Yoda the turns of more than 120° in
the program fell from 776 to 255 at Z-2, 746 to 88 at Z-4 and 889 to 548 at
Z-6; most left are along the material boundary in the overcut, where a cut
starts square to it. Estimated machining rose 3 % (9,404 to 9,726 s);
complete, no safety findings.

## Low limits and complex parts

At a low limit on a part with narrow necks (the Mini Yoda model-limited Pocket at 10 %)
some fronts cannot be cut at any stepover, typically a thin wedge where a
front meets the wall at a shallow angle. The planner then:

- **leaves a cutter-sized spot** round each such refusal and lets the later
  fronts go round it, instead of ending the pass;
- **enters again with a helix** in stock the fronts could not reach (up to
  12 times), wherever a helix fits, and grows from there as a new island;
- **creeps along the wall** at each spot afterwards, as into a corner;
- **spaces the spiral's laps by the radius**: tight round the helix, where a
  cutter widening a small hole is wrapped by more of it, and up to 0.5 mm
  further out, so its cut stays at the limit throughout (the Mini Yoda
  spiral fell from 9.6 to 5.8 m; the circle test shape is unchanged).

- **finishes what is still left with rest passes.** Stock the fronts,
  corner creeps and wall finish could not take within the limit — mostly a
  crescent deep in a corner between two walls that the cutter only just
  reaches, a strip beside an island, or a neck — is taken without refusing
  the cut: first by stepping the cleared area out into it a little at a time
  (at most 0.5 mm, less under a narrow width limit, up to 40 rounds), as the
  fronts do, then by following the wall over what is still left. The report
  (`rest`) gives the passes, their length, how much of it went over the limit
  and the highest engagement reached; in the application the engagement and
  feed rules then slow those moves as slots or high engagement. A fresh
  helix entry is tried first wherever one fits (the area it may use is now
  taken from the polygons of the overlay only; a stray line in it made the
  search find no place, and a 14 × 7 mm corner was left to rest passes).

With rest passes the Mini Yoda model-limited Pocket at 10 % (eight depths, follow the
surface on) is **complete**, with no safety findings: before them it left
6–270 mm² at every depth after the first and was marked DEBUG ONLY. Rest
passes were 0–8 % of each depth's cutting (52–930 mm, most of it over the
limit, up to full width). Computing it took 310 s in the application; the
estimated machining time at the soft-wood feeds is about 3 hours (see Known
gaps). The test shapes are unchanged except the slot (four rest pieces,
18 mm, its last 0.33 mm²) and the two-lobe fixture (one, 9 mm).

## Levels and Z

`clear_depths()` clears a pocket in equal levels from the top down to a
bottom Z, none deeper than the step-down. Each level starts from intact
stock at its own depth; its helices start from the floor of the level
above. Given one outline (a 2.5D pocket) the plan is the same at every
level, so it is worked out once and moved down, with only the helices
changed; given a function of Z (the slices of a model-limited Pocket) every level
is planned from its own outline.

`write_program()` writes all levels as one XYZ program for a viewer or
simulator, marked incomplete and never run on a machine: cuts and links at
the level's depth at their feeds, a helix into every start, and wherever a
cut does not start where the last ended, a rise to 2 mm above the top, a
rapid across and a rapid down to just above the level above before the
plunge feed. No tool change, spindle, coolant, tabs or allowance. The
program parses with the application's G-code reader; its time estimate
agrees with `machine_time` to within a few per cent (square with a boss,
three levels to Z-5: 964 s against 956 s).

```bash
python tools/hsm_wavefront.py --pocket-wkt examples/hsm-shapes/boss.wkt \
    --bottom -5 --step-down 2 --program boss-levels-INCOMPLETE-program.nc
```

| Pocket, three levels to Z-5 | Machine time | Compute |
|---|---|---|
| Two-lobe neck fixture | 1,377 s | 20 s |
| Square with a 16 mm boss | 956 s | 13 s |
| Ring | 685 s | 21 s |

## Machine time

The report's `machine_time` estimates one depth with a controller-like
motion planner: each move speeds up and slows down at the set acceleration,
corners are taken at the speed the junction deviation allows, and a forward
and a backward pass keep every speed reachable (the same model as the FDM
time estimate). Cuts, corner moves and links run as one chain without
stopping wherever each starts where the last ended; a lift stops the
machine, rises to 2 mm above the top, crosses at rapid and comes down
again. Helices run at the plunge feed. It is an estimate for comparing
paths, not a machine measurement.

Defaults (`MACHINE_DEFAULTS`): cutting 1,500 mm/min, links 3,000 mm/min,
plunge 500 mm/min, rapid 5,000 mm/min, 500 mm/s², junction deviation
0.02 mm. One depth with these:

| Pocket | Cutting | Links | Helices | Rapids | Total |
|---|---|---|---|---|---|
| Two-lobe neck fixture | 354 s | 89 s | 17 s | 2 s | 462 s |
| Circle, 44 mm | 106 s | 0 | 8 s | 0 | 114 s |
| Rectangle 60×30 | 150 s | 39 s | 17 s | 1 s | 206 s |
| L-shape | 157 s | 60 s | 8 s | 0 | 225 s |
| Cross | 160 s | 53 s | 8 s | 0 | 221 s |
| Slot 80×12 | 103 s | 38 s | 17 s | 1 s | 158 s |
| Square with a 16 mm boss | 207 s | 81 s | 33 s | 3 s | 324 s |
| Ring | 158 s | 64 s | 8 s | 0 | 230 s |

The curved links of 0.2.14 are 5–17 % longer than the straight routes but
save 1–4 % of the total: the cuts and links before and after them no longer
stop at the joins (ring 238.7 → 229.8 s, boss 329.0 → 322.7 s, L-shape
230.2 → 225.3 s).

## Speed

On the saved Stormtrooper setup (model-limited Pocket, two depths) Adaptive clearing
takes 58 s to compute in the application, from 151 s in 0.2.17; contours
take 5 s. Each depth plans in about 22 s of processor time (from 37 s), and
the depths are planned at the same time in worker processes. The rest is the
application's own work on the long paths: engagement and feed classes, the
material model and the motion planner. One depth of the test shapes takes
0.4–10.5 s (two-lobe fixture 10.5 s, ring 8.8 s). What made the difference:

- **model-limited Pocket depths are planned at once in worker processes.** A depth's plan
  needs only its own free region and the material there, and cutting one
  depth never changes the material below it, so the depths are independent.
  The plans are made before the depth loop; each is used only if the
  material at its depth is still the same when the loop reaches it. Without
  worker processes (`GCODEPRODUCER_WORKERS=0`) they are planned one by one.
- **Adaptive paths are not checked for air again.** They were planned
  against the same material and only cut where it is; the check buffered
  every long chain of cuts (10 s on the Stormtrooper).
- **Output points are thinned to 0.01 mm**, not 0.002 mm: 20 % fewer lines
  for the application to plan feeds and moves on.
- **Pieces of polylines are cut with arrays**, not shapely's `substring`,
  which builds the result point by point; a hook's run-up is built the same
  way and met against only the stretch of wall near it.
- **Distance tests that only ask "within this far?"** use prepared geometry
  (the wall once per pocket, the stock near a cut once per cut), and a cut's
  test is made against only the stock near it.
- **A front's ends are eased toward the old front in one step** for all
  points, not point by point.
- **The hooks behind a bow are built only if the bow is refused.**
- **Contact is measured without replaying the cut.** The cutter has swept
  everything behind it, so only the half of its edge facing forward can touch
  material. That half is measured against the stock from before the stretch,
  for all samples of a stretch at once. The earlier measure subtracted the
  sweep after every 0.1 mm sample. Both give the same angles to about 0.7°
  (the old one read that much high from its polygon sweeps); a test holds
  them together.
- **A refused cut stops being measured** at the first sample over the limit.
- **The cleared region is updated near each cut** instead of being recomputed
  for the whole pocket.
- **Films of stock under 2 µm thick are dropped.** They are leftovers of
  polygon arithmetic, and each one put a scallop in the cleared region's
  outline, which grew to many thousands of points.
- **A larger stepover is retried only now and then** once a front has settled
  at 0.4 mm or more, not on every pass.
- **The wall and the old front are measured near the point asked about.**
  Which way along a wall the cleared area lies, and where a front's end is
  eased to, were measured against the whole cleared area, which reaches tens
  of thousands of points on a large part; they are now measured against the
  part of it within 5 mm. Same results on every test shape.
- **Cutter-centre offsets use 128 sides a circle**, not 256, and **the
  cleared region's outline is thinned to 1 µm after each cut.** Every cut
  added the arcs of its sweep to the outline, which grew to 30,000–50,000
  points on a Mini Yoda depth, and the union that adds a cut to it took
  longer than the cut itself. One Mini Yoda depth now plans in 27 s instead
  of 204 s, and the test shapes in about half the time (ring 4.6 s from
  8.8 s, two-lobe fixture 4.6 s from 9.7 s), with a few arcs more or fewer.
- **The application's material model skips moves through cleared space**
  without measuring them cell by cell, and **a long adaptive path's swept
  area is built in stretches of 200 points**: one buffer of a whole chain
  that doubles back on itself took 7 s a depth, the stretches 0.4 s.

The Mini Yoda model-limited Pocket at 10 % (eight depths, follow the surface on) now
computes in 310 s in the application, from 473 s with the first rest passes:
the depths plan in 4–75 s each in worker processes, and most of the rest is
the motion planner measuring the paths that follow the surface move by move.

## Every cutter is planned at one size

The planner's lengths (how far a front may run on along a wall, the least
stepover worth cutting, how widely a link rounds a corner, and some eighty
more in `wavefront_constants.py`) were tuned with a 4 mm cutter. Until 0.2.97
they were used as millimetres for every cutter, so a larger cutter was planned
with relatively finer steps and shorter reaches: on the square with a boss an
8 mm cutter at a 20 % limit took 252 fronts and 17 lifts where the 4 mm
cutter, on the same shape at half the size, took 184 and 5.

Since 0.2.97 the application scales each pocket so that its cutter has the
tuned radius (`PLANNED_RADIUS`, 2 mm), plans it, and scales the paths, the
helices and the report back (`app_paths.clear_as_the_application_does`). Every
length therefore acts as a share of the cutter. A 4 mm cutter is planned
exactly as before; other sizes change. Twice the pocket with twice the cutter
now gives the same fronts and lifts and twice the feed, to the last point.

Sampling and tolerances scale with it: the 0.1 mm contact sampling is 0.2 mm
for an 8 mm cutter and 0.05 mm for a 2 mm one, and planning time depends on
the size of the pocket in cutter diameters, not in millimetres.

### The table a change is judged on

`tools/benchmark_shapes.py` runs the shapes of `examples/hsm-shapes/` exactly
as the application plans them and prints one row each. A change to a tuning
constant is judged on all of them, not on the part it was tuned for; with
`--scale 1 2` the rows of the two sizes must match. Version 0.2.97, 4 mm
cutter (machine s is the planner's own estimate; *over limit mm* is feed more
than 5 % over the limit, at the ends of fronts where `END_ALLOWANCE` permits
it; *wall mm2* is left for the wall pass by design):

| shape | cutter | limit % | fronts | lifts | feed mm | feed/size | mean w/limit | over limit mm | left mm2 | wall mm2 | machine s | plan s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| annulus | 4 | 20 | 216 | 1 | 3076 | 3076 | 0.58 | 46 | 0.00 | 92 | 194 | 8 |
| annulus | 4 | 40 | 98 | 1 | 1370 | 1370 | 0.62 | 22 | 0.00 | 192 | 88 | 4 |
| boss | 4 | 20 | 184 | 5 | 4083 | 4083 | 0.59 | 36 | 0.00 | 134 | 238 | 9 |
| boss | 4 | 40 | 92 | 5 | 2066 | 2066 | 0.58 | 13 | 0.00 | 170 | 128 | 4 |
| circle | 4 | 20 | 0 | 1 | 2306 | 2306 | 0.00 | 0 | 0.00 | 1 | 95 | 0 |
| circle | 4 | 40 | 0 | 1 | 1186 | 1186 | 0.00 | 0 | 0.00 | 1 | 51 | 0 |
| cross | 4 | 20 | 144 | 6 | 2777 | 2777 | 0.61 | 35 | 0.00 | 130 | 160 | 5 |
| cross | 4 | 40 | 74 | 2 | 1366 | 1366 | 0.62 | 16 | 0.00 | 167 | 81 | 2 |
| l-shape | 4 | 20 | 114 | 2 | 3192 | 3192 | 0.64 | 25 | 0.00 | 111 | 176 | 5 |
| l-shape | 4 | 40 | 61 | 2 | 1562 | 1562 | 0.65 | 11 | 0.00 | 158 | 90 | 2 |
| rectangle | 4 | 20 | 55 | 2 | 3126 | 3126 | 0.62 | 12 | 0.00 | 93 | 158 | 3 |
| rectangle | 4 | 40 | 31 | 2 | 1563 | 1563 | 0.64 | 8 | 0.00 | 113 | 84 | 1 |
| slot | 4 | 20 | 140 | 4 | 1843 | 1843 | 0.57 | 31 | 0.00 | 94 | 117 | 5 |
| slot | 4 | 40 | 68 | 2 | 875 | 875 | 0.59 | 20 | 0.00 | 145 | 60 | 2 |

```bash
python tools/benchmark_shapes.py                       # all shapes, 20 % and 40 %
python tools/benchmark_shapes.py boss slot --limits 10 --scale 1 2
```

## Running it

```bash
python tools/hsm_wavefront.py --review-gcode C:/path/new-review.nc
python tools/hsm_wavefront.py --pocket-wkt examples/hsm-shapes/slot.wkt --review-gcode C:/path/slot.nc
```

| Option | Meaning |
|---|---|
| `--pocket-wkt FILE` | Pocket outline as a WKT polygon, in mm. Without it the two-lobe neck fixture (`examples/adaptive-neck-pocket.wkt`) is used. |
| `--review-gcode FILE` | Write a debug-only XY `.nc` and a matching `.svg` overlay. Existing files are never overwritten. |
| `--islands N` | Number of start islands, overriding the shape-based choice. |
| `--placement lobes\|thirds\|widest` | One start per lobe (default), spread along the long axis, or the widest remaining spots. |
| `--no-wall-pull-back` | Roll cuts off before the wall instead of following it back. Kept for comparison. |
| `--no-wall-finish` | Skip the finish along wall that still has stock on it. |
| `--time-budget SECONDS` | Stop adding fronts after this long; the report then says `time_budget`. |
| `--sample-step MM` | Contact sampling distance (default 0.1 mm). |

The command line uses a 4 mm flat cutter and a 60° contact limit;
`clear_pocket()` takes others. In the `.svg`, blue lines are cuts, grey lines
are stay-down links and orange shows reachable stock left. The `.nc` marks
each cut, its stepover and its sampled peak contact in comments.

## Reading the report

| Field | Meaning |
|---|---|
| `stop` | `front_exhausted`: nothing left that a front can reach. `blocked`: some cuts were refused at every stepover. `time_budget`: stopped early. |
| `machine_time` | Estimated seconds for one depth: `cutting_s`, `links_s`, `helix_s`, `rapids_s`, `total_s`, and the `machine` settings used (see Machine time). |
| `corners`, `wall_profile` | Corner moves (count, feed, contact) and the finish along wall with stock left on it. |
| `reachable_residual_mm2`, `cleared_fraction` | Stock the cutter could reach but did not remove. Corners tighter than the cutter radius are not counted. |
| `peak_contact_deg` | Largest sampled contact angle on any kept cut. The refusal rule keeps it at or below the limit. |
| `mean_contact_deg`, `mean_contact_while_cutting_deg` | Distance-weighted average contact over all cutting moves, and over the moves touching stock. |
| `cut_feed_mm`, `link_feed_mm`, `spiral_feed_mm` | Planar distance cutting, linking through cleared space, and the spiral part of the cutting. |
| `stay_down_links`, `retract_rapids`, `retract_reasons` | How cuts were joined, and why each lift was needed. |
| `front_arcs`, `front_stepover_histogram`, `arcs_at_0.2_mm_or_less` | How many front cuts used each stepover. Many small stepovers mean an uneven peel. |

**Contact angle** is the arc of the cutter's circumference that touches stock,
measured on a flat 2D model. As a straight side cut, 37.5° is about 10% of the
cutter diameter and 60° is 25%. These are geometry figures: they say nothing
about cutting force, chip load, deflection, the helix entries, or the
cutter's flutes. Distance stands in for time here; acceleration and real feed
rates are not modelled.

## Current results

4 mm cutter, 60° limit, no wall pass. Each row is one run of version 0.2.14; the last column is the compute time for one depth
(measured while another slicing job shared the machine, so about half again slower than 0.2.9's).

| Pocket | Front arcs | Of which ≤ 0.2 mm | Stock left | Cutting | Corner moves | Links | Lifts | Time |
|---|---|---|---|---|---|---|---|---|
| Two-lobe neck fixture | 184 | 0 | 0.0 mm² | 8,766 mm | 12, 44 mm | 4,040 mm | 2 | 19.0 s |
| Circle, 44 mm | 0 (spiral only) | 0 | 0.7 mm² (a film under 0.01 mm) | 2,640 mm | 0 | 0 | 1 | 0.6 s |
| Rectangle 60×30 | 86 | 0 | 0.0 mm² | 3,598 mm | 25, 86 mm | 1,685 mm | 2 | 4.8 s |
| L-shape | 143 | 10 | 0.0 mm² | 3,783 mm | 25, 84 mm | 2,607 mm | 1 | 7.7 s |
| Cross | 208 | 23 | 0.0 mm² | 3,786 mm | 32, 106 mm | 2,049 mm | 1 | 12.3 s |
| Slot 80×12 | 173 | 4 | 0.3 mm² | 2,474 mm | 18, 49 mm | 1,577 mm | 2 | 5.4 s |
| Square with a 16 mm boss (4 starts, one way round) | 283 | 7 | 0.0 mm² | 5,059 mm | 17, 55 mm | 3,313 mm | 4 | 13.7 s |
| Ring, 48 mm across with a 20 mm boss (one way round) | 243 | 0 | 0.0 mm² | 3,919 mm | 0 | 2,728 mm | 1 | 21.6 s |

The shapes are in `examples/hsm-shapes/`. On the two-lobe fixture the average
contact is 41.1° and almost every front uses a 0.45–0.65 mm stepover. In the
slot 125 of 178 bows run at 0.45 mm; in the ring 223 of 243 run at 0.5 mm.
Figures moved a little against 0.2.8 because the contact measure reads about
0.7° lower: the cross has more small arcs (11 → 25), the rectangle and the
square with a boss none. The finer steps cut every shape's cutting
distance by 3–11 % against 0.2.4, and halved the ring's small arcs (194 → 102);
the two-lobe fixture now takes 103 s a depth instead of 221 s. The square
with a boss went from one start (162 of 351 arcs at 0.2 mm or less, 7,433 mm
cutting, 10,908 mm links) to four; crossing square to the walls then took
its last small arcs away (14 → 0) and cut links to 2,551 mm. In the ring,
going one way round took the arcs at 0.2 mm or less from 102 of 411 to none:
213 of 243 fronts run at 0.5 mm, cutting fell from 5,308 to 3,982 mm and links
from 9,663 to 2,272 mm. The set-back bows and roll-offs of 0.2.8 cost the
square with a boss 38 more arcs and about 300 mm more cutting. The L-shape and
cross still spend most of their cutting distance again on links.

## Known gaps

- **Arriving back at the spiral** in a ring: the fronts inside the spiral's
  space are shaped by stock that is only assumed there, and the two corners
  beside the spiral are finished by the wall finish (29 mm of cutting, nothing
  left) rather than by the fronts themselves.
- **Rest passes go over the limit.** Narrow channels and corners the fronts
  cannot turn into at a low limit are now finished by rest passes, which do
  not refuse a cut (up to full width on the Mini Yoda). The feed rules slow
  them, but the limit is not held there.
- **Machining time at a low limit.** The Mini Yoda model-limited Pocket at 10 % takes
  about 3 hours estimated (Wall-parallel contours: about 10 minutes). Cutting
  feed in air (links and fronts crossing cleared space) is about as long as
  cutting in contact, and with Follow the surface the fronts ride up and down
  the slopes, about 8 m of it as plunges at the plunge feed.
- **Several starts one way round** cost the square with a boss 7 arcs at
  0.2 mm or less (0 before), at the turns from a side into a corner. Only one
  channel round one boss is handled; pockets with several bosses still let
  fronts meet.
- **Small arcs in corners** (the cross has 25) are fronts squeezing into a
  corner, where contact rises. Leaving such arcs to the corner creep took
  them to none but left the creep with 2.5 times the moves and up to 150°
  of contact; not adopted.
- **Channels**: the first few bows after a spiral, the end of a channel, and
  the join between two islands still drop to small stepovers.
- **Hooks on wide straight walls** swing between about 47° and 66° from pass to
  pass instead of holding steady; the contact check refuses the heavy passes.
- **Link travel** is now mostly the way back across a channel after each
  bow: a bow always starts on the same wall to keep climb milling, so the
  L-shape's 16 mm-wide arm costs a 16 mm link per pass, now a loop rather
  than a reversal. Corner moves still reverse at the tip. The machine time
  uses one cutting feed everywhere; it does not yet slow for heavier
  contact or speed up for light peels.
- **Corner moves** back out along their own track: a full reversal at the
  tip, tiny but abrupt. They are judged by depth only, and their contact
  angle (up to 115°) is reported separately in `corners`, not in
  `peak_contact_deg`. Links grew by 100–300 mm on the square-cornered shapes
  to reach them.
- **Not built:** tabs, the conventional direction and replay of rounded
  output coordinates. In the application, stock to leave is kept from every
  wall and each model-limited Pocket depth starts from the stock earlier passes left.
- **Slower than wall-parallel contours at the same feed.** On the saved
  Stormtrooper setup (model-limited Pocket, 4 mm endmill, two depths to Z-2.5, soft
  wood, cutting at 2,000 mm/min) the application estimates 1,553 s against
  236 s for wall-parallel contours at 40 % stepover and 495 s for raster
  lines; all three complete with no safety findings. Per depth the wavefront
  cuts about 15.5 m (10.3 m of it spirals at three starts) and links about
  9.4 m, against 3.4 m of contours: at the 18 % limit (about 50°) its
  average stepover is 0.35–0.4 mm against 1.6 mm. Adaptive clearing pays
  off with a deeper cut and a feed raised for the thin chip; neither is
  applied yet. Compute: 58 s against 5 s (see Speed).
- The 60° limit and the shape constants (hook radius, overlap, neck ratio) are
  trial values tuned on these shapes only.

The regression cases behind each rule are in `tests/test_hsm_wavefront.py`.
How the approach was reached is summarised in the
[research notes](adaptive-research-notes.md#wavefront-trial).
