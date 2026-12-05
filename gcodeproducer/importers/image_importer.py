"""ImageImporter — an image as a height map (brightness = height), for every workflow."""

from __future__ import annotations

import os

import numpy as np
from PyQt6.QtGui import QImage

import gcodeproducer.core.geometry.kernel as geometry
from gcodeproducer.core.geometry.height_map import height_map_mesh
from gcodeproducer.core.geometry.height_map_options import HeightMapOptions
from gcodeproducer.core.workflows.workflows_constants import CAM, FDM
from gcodeproducer.importers.importer import Importer


class ImageImporter(Importer):
    """Reads an image (PNG, JPEG, BMP, GIF) as a solid whose top stands as high as the image is bright.

    ``load`` uses the default size (HeightMapOptions); ``convert`` writes the solid as an STL beside the image,
    with the size asked for, which is what the window opens.
    """

    id = "image"
    name = "Image as a height map"
    extensions = (".png", ".jpg", ".jpeg", ".bmp", ".gif")
    workflows = (FDM, CAM)

    @staticmethod
    def brightness(path: str):
        """The image's brightness, (rows, columns) from 0 (black) to 1 (white); transparent counts as black."""
        image = QImage(path)
        if image.isNull():
            raise ValueError(f"'{path}' could not be read as an image")
        image = image.convertToFormat(QImage.Format.Format_RGBA8888)
        rows, columns = image.height(), image.width()
        data = image.constBits()
        data.setsize(image.sizeInBytes())
        pixels = np.frombuffer(data, np.uint8).reshape(rows, image.bytesPerLine())[:, : columns * 4]
        pixels = pixels.reshape(rows, columns, 4).astype(float) / 255.0
        grey = pixels[:, :, 0] * 0.299 + pixels[:, :, 1] * 0.587 + pixels[:, :, 2] * 0.114
        return grey * pixels[:, :, 3]

    def load(self, path: str):
        return height_map_mesh(self.brightness(path), HeightMapOptions())

    def convert(self, path: str, options: HeightMapOptions, target: str | None = None) -> str:
        """Write the image's solid as an STL (beside the image unless ``target`` says where): its path."""
        mesh = height_map_mesh(self.brightness(path), options)
        target = target or os.path.splitext(path)[0] + ".heightmap.stl"
        geometry.save_stl(mesh, target, "GCodeProducer height map of " + os.path.basename(path))
        return target
