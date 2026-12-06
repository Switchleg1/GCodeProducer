"""Laser work: engraving and cutting with a beam instead of a cutter.

Laser work is CAM work on a laser machine: the same setup (stock, picked
geometry, reference shapes, the turning axis), the same operation kinds
(Profile, Pocket, Contour) and the same pipeline stages. What differs is
here, in the same four parts as each kind of work: ``operations`` (how its
passes are planned: LaserPlanner, LaserContour, LaserRotary, LaserDepth),
``motion`` (LaserMotion: where the head goes), ``material`` (LaserMaterial,
the Preview replay) and ``program`` (LaserProgram writes it); beside them
the beam (LaserBeam) and an operation's laser settings (LaserSettings).
There are no collisions to check: only the work area.
"""
