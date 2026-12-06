"""4-axis work: the stock turns about an axis under the cutter (CAM 4D).

The same four parts as each kind of work: ``operations`` (Contour round the axis, Pocket held at one angle),
``motion`` (RotaryMotion, owned by the motion planner), ``material`` (RotaryMaterial, the Preview replay on the
turning stock) and ``program`` (how a turning move is written). Beside them the axis (RotaryAxis), the model's
surface round it (RotarySurface, RotaryDrop), the stock as operations leave it (RotaryStock), the held angle
(RotaryIndex) and an operation's 4-axis settings (FourAxisSettings).
"""

__all__: list[str] = []
