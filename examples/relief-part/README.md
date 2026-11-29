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

`expected.json` holds what version 0.2.97 gives. Planning is deterministic, so
a difference means the planner changed; whether the change is wanted is for
whoever made it to say, and then to run `--write`.

What the figures say, and do not:

- `complete`, `warnings`: nothing was left as debug-only output; the one
  warning is that some segments of the Pocket cut conventional where climb
  was asked (shown as Conflict in Preview).
- `air_or_rapid_moves_touching_stock: 2`: the replay
  (`tools/audit_linear_air.py`, 0.05 mm grid) finds two feed descents of the
  Contour, typed air, whose edge overlaps stock the Adaptive pass left along
  the blank edge by a few hundredths of a millimetre. The planner's coarser
  material grid does not see a sliver that thin. They are fed, not rapid.
  It is a known limit of the sampled material model, recorded here so that
  it is watched rather than hidden.
- `machine_s` is the Preview's estimate with the built-in profiles' feeds.

Geometry only. Nothing here is qualified for a machine.
