"""Laser work: engraving and cutting with a beam instead of a cutter.

Laser work is CAM work on a laser machine: the same setup (stock, picked
geometry, reference shapes, the turning axis), the same operation kinds
(Profile, Pocket, Contour) and the same pipeline stages. What differs is
here: the beam (LaserBeam), how its passes are planned (LaserPlanner,
LaserContour) and how the program is written (LaserProgram). There are no
collisions to check: only the work area.
"""
