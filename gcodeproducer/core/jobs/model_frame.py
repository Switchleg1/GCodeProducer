"""ModelFrame — where a placement puts a model: the map from the model as drawn to the bed."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ModelFrame:
    """``world = model @ matrix.T + offset``: rotation and scale in ``matrix`` (3 x 3), position in ``offset``.

    Made by :meth:`Placement.frame` for one mesh. Things attached to a model
    (its support blocks) are kept where they are on the model by taking them
    back through the frame they were set in and out through the current one.
    """

    matrix: np.ndarray
    offset: np.ndarray

    def to_world(self, points) -> np.ndarray:
        """Points of the model as drawn, where they are on the bed."""
        return np.asarray(points, float) @ self.matrix.T + self.offset

    def to_model(self, points) -> np.ndarray:
        """Points on the bed, where they are on the model as drawn."""
        return (np.asarray(points, float) - self.offset) @ np.linalg.inv(self.matrix).T

    def numbers(self) -> list:
        """The frame as twelve numbers, for saving."""
        return [float(v) for v in (*self.matrix.ravel(), *self.offset)]

    @classmethod
    def from_numbers(cls, numbers) -> ModelFrame:
        values = np.asarray(numbers, float)
        if values.shape != (12,) or not np.isfinite(values).all():
            raise ValueError("A model frame is twelve finite numbers")
        return cls(values[:9].reshape(3, 3), values[9:])
