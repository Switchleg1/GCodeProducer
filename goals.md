# Goals (operator request after 0.3.28)

Worked through in this order; deleted when all are done.

## 1. Second tool re-cuts air the first tool already cleared (current session)

- [x] Pin the current session; reproduce (rough 1 h, finishing 18 h).
- [x] Find why the second tool does not continue from the material left.
- [x] Fix, with a test that fails without it; re-measure the session.

## 2. Leads: 3D and 4D alike

- [x] Lead-in is a linear ramp in both (4-axis lead-in no longer an arc).
- [x] Lead-out may be an arc off the path in both, where there is room.
- [x] 4-axis uses a class (RotaryLeads): three-axis leads get one too, shared where it can be.

## 3. Images as height maps (all workflows)

- [x] Loading an image makes a mesh (brightness = height), placed like an STL.

## 4. Laser machines in the library

- [ ] Machine kind "laser": work area, feeds (XY, Z, max feed, rapids), rotary axis, air assist,
      laser (spot diameter at focus, focal angle), G-code.
- [ ] Built-in example machine(s); editor shows the right fields.

## 5. Laser workflows: Laser 3D, Laser 4D

- [ ] Workflow choices, reusing the Turning axis widgets for 4D.
- [ ] Operations profile (engrave edges / reference geometry), pocket (raster or wall contours, never
      adaptive), contour (relief / image by intensity).
- [ ] Options: depth per pass, distance between lines, number of passes, max power, feed, air assist,
      line direction X / Y (meander).
- [ ] Power from the material: full where the model is below the pass, 0 where it is already down to
      the model.
- [ ] Z follows the pass depth; with no Z axis (work area Z 0) Z never moves and the spot widens with
      depth by the focal angle.
- [ ] No collision checks; only the work area.
- [ ] Program output (laser on/off, power words, air assist), Preview, docs, tests.
