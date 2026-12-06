"""Three-axis work: the cutter moves in X, Y and Z over a fixed stock (CAM 3D, one side or two).

Its operations (``core.cam.operations``), its motion (``core.cam.planner``: MotionPlanner and its parts) and its
material (``core.cam.material_simulation`` and the height grids) are the base the other kinds of work build on:
the laser plans its Profile and Pocket with the same generators, and a 4-axis Pocket is three-axis work at a held
angle. They stay where they are, shared; what is three-axis work's alone is here: ``program`` (how a three-axis
move is written).
"""

__all__: list[str] = []
