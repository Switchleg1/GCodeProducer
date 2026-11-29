# Relief part: a check anyone can repeat

`relief-part.stl` is a 40 x 30 mm relief on a 4 mm base, 11 mm high: a rounded
hill, a ridge that fades in along its length and a round boss, with a saddle
and a narrow channel between them. It is made by
`tools/check_example_part.py` (the formula is in the script), so it can be
shared freely.

```bash
python tools/check_example_part.py            # plan it and print the figures (about 45 s)
python tools/check_example_part.py --check    # compare with expected.json
python tools/check_example_part.py --verbose  # with the planning log, warnings and findings
```

The check uses the built-in *Generic 300 Router* and *3 mm flat endmill* in a
library of its own, a blank 3 mm larger than the part all round, and two
operations over the whole top of the blank down to 7 mm:

1. **Pocket**, limited by the model surface, Adaptive clearing at a 25 %
   limit, following the surface between depths, 0.3 mm left on the part;
2. **Contour**, wall-parallel contours at 20 % stepover.

`expected.json` holds what version 0.3.2 gives. Planning is deterministic, so
a difference means the planner changed; whether the change is wanted is for
whoever made it to say, and then to run `--write`.

Until 0.3.2 the model's side walls were wound inwards. The loader then took
the whole solid for inside-out and turned it over, top faces down, and the
Pocket "limited by the model surface" found no surface to stop at: the check
passed while cutting straight through the relief. The walls are now wound
outwards, and three figures were added so that it cannot pass that way again
(`highest_material_mm`, `model_faces_looking_up`,
`material_cut_below_the_model_mm`).

What the figures say, and do not:

- `complete`, `warnings`: nothing was left as debug-only output; the one
  warning is that some segments of the Pocket cut conventional where climb
  was asked (shown as Conflict in Preview).
- `material_cut_below_the_model_mm: 0.0`: nowhere does the final material
  stand below the model's own (faceted) surface, at the material grid's cells.
  `highest_material_mm: 0.0`: the top of the hill is left standing.
- `air_or_rapid_moves_touching_stock: 474`: the replay
  (`tools/audit_linear_air.py`, 0.05 mm grid, anything over 0.001 mm counts)
  finds feed moves typed air that touch stock. 5 are at the blank's edge; 469
  are Contour moves following the surface over what the Pocket left: half of
  them over less than 0.1 mm, a tenth over more than 0.4 mm, the worst 1 mm.
  They are fed, not rapid, but a move over 0.4 mm of stock should not be
  called air. **This is an open defect** (Contour air labels over slivers),
  recorded here so that it is watched and so that a fix shows as a number.
- `deepest_cut_mm: 3.75` against a 1 mm step: one step-in pass after the last
  depth crosses a sliver at the blank's edge that stands 3.75 mm tall, over
  1.5 mm of feed and 0.04 mm² of stock. Too small to matter to a cutter, but
  it is what the replay measures.
- `machine_s` is the Preview's estimate with the built-in profiles' feeds.

Geometry only. Nothing here is qualified for a machine.
