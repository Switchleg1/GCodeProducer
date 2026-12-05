"""Images as height maps: the solid, its STL, and opening one in the window."""

import numpy as np
import pytest
from PyQt6.QtGui import QColor, QImage

from gcodeproducer.core.geometry.height_map import height_map_mesh, reduced
from gcodeproducer.core.geometry.height_map_options import HeightMapOptions
from gcodeproducer.core.geometry.kernel import load_stl, signed_volume
from gcodeproducer.core.jobs.session import find_importer, load_mesh
from gcodeproducer.gui.application import plate_models
from gcodeproducer.importers.image_importer import ImageImporter


def ramp_image(path, columns=40, rows=20):
    """A grey ramp from black on the left to white on the right, with a white top row, saved as a PNG."""
    image = QImage(columns, rows, QImage.Format.Format_RGB32)
    for x in range(columns):
        grey = round(255 * x / (columns - 1))
        for y in range(rows):
            image.setPixelColor(x, y, QColor(255, 255, 255) if y == 0 else QColor(grey, grey, grey))
    assert image.save(str(path))
    return str(path)


def test_the_solid_stands_as_high_as_the_image_is_bright_and_is_closed():
    brightness = np.tile(np.linspace(0.0, 1.0, 11), (6, 1))
    mesh = height_map_mesh(brightness, HeightMapOptions(width=50, relief=4, base=1))
    low, high = mesh.bounds
    assert np.allclose(low, [0, 0, 0]) and np.allclose(high, [50, 25, 5])  # 10 x 5 cells of 5 mm; base 1 + relief 4
    top = mesh.vertices[mesh.vertices[:, 2] > 0.5]
    assert np.allclose(top[:, 2], 1 + 4 * top[:, 0] / 50)  # black 1 mm (the base), white 5 mm
    # Closed, and facing outwards: every edge is shared by two triangles, the volume is that of the wedge.
    edges = np.sort(
        np.vstack([mesh.triangles[:, [0, 1]], mesh.triangles[:, [1, 2]], mesh.triangles[:, [2, 0]]]), axis=1
    )
    _, counts = np.unique(edges, axis=0, return_counts=True)
    assert np.all(counts == 2)
    assert signed_volume(mesh) == pytest.approx(50 * 25 * (1 + 2.0))
    darker = height_map_mesh(brightness, HeightMapOptions(width=50, relief=4, base=1, lighter_higher=False))
    top = darker.vertices[darker.vertices[:, 2] > 0.5]
    assert np.allclose(top[:, 2], 5 - 4 * top[:, 0] / 50)
    with pytest.raises(ValueError, match="too small"):
        height_map_mesh(np.zeros((1, 5)), HeightMapOptions())


def test_a_large_image_is_averaged_down_to_the_most_cells_asked_for():
    big = np.random.default_rng(1).random((300, 900))
    small = reduced(big, 100)
    assert small.shape == (33, 100) and small.mean() == pytest.approx(big[:297].mean(), abs=1e-9)
    assert reduced(big, 1000) is not None and reduced(big, 1000).shape == (300, 900)


def test_an_image_file_is_read_by_the_importer_with_its_top_row_at_the_far_side(tmp_path):
    path = ramp_image(tmp_path / "ramp.png")
    assert find_importer(path) is ImageImporter
    mesh = load_mesh(path)  # the default size: 100 mm wide, 5 mm relief on a 1 mm base
    low, high = mesh.bounds
    assert np.allclose(low, [0, 0, 0]) and high[0] == pytest.approx(100) and high[2] == pytest.approx(6)
    far = mesh.vertices[(mesh.vertices[:, 1] > high[1] - 1e-6) & (mesh.vertices[:, 2] > 0.5)]
    assert np.allclose(far[:, 2], 6.0)  # the white top row of the image, at +Y
    near = mesh.vertices[(mesh.vertices[:, 1] < 1e-6) & (mesh.vertices[:, 2] > 0.5)]
    assert near[:, 2].min() == pytest.approx(1.0) and near[:, 2].max() == pytest.approx(6.0)
    with pytest.raises(ValueError, match="could not be read"):
        ImageImporter.brightness(str(tmp_path / "missing.png"))


def test_converting_an_image_writes_an_stl_beside_it_that_reads_back_the_same(tmp_path):
    path = ramp_image(tmp_path / "ramp.png")
    options = HeightMapOptions(width=80, relief=3, base=0.5)
    written = ImageImporter().convert(path, options)
    assert written == str(tmp_path / "ramp.heightmap.stl")
    mesh, again = height_map_mesh(ImageImporter.brightness(path), options), load_stl(written)
    assert np.allclose(again.bounds, mesh.bounds, atol=1e-4)
    assert len(again.triangles) == len(mesh.triangles)
    assert signed_volume(again) == pytest.approx(signed_volume(mesh), rel=1e-5)


def test_opening_an_image_in_the_window_asks_for_its_size_and_opens_the_stl(win, tmp_path, monkeypatch):
    path = ramp_image(tmp_path / "ramp.png")

    class Asked:
        """Stands in for the dialog: accepted, 60 mm wide."""

        DialogCode = plate_models.HeightMapDialog.DialogCode

        def __init__(self, name, parent=None):
            assert name == "ramp.png"

        def exec(self):
            return self.DialogCode.Accepted

        def options(self):
            return HeightMapOptions(width=60, relief=2, base=1)

    monkeypatch.setattr(plate_models, "HeightMapDialog", Asked)
    before = len(win.plate_models)
    win.plate.open_model(path)
    assert len(win.plate_models) == before + 1
    assert win.plate_models[-1].path.endswith("ramp.heightmap.stl")
    low, high = win.plate_models[-1].mesh.bounds
    assert high[0] - low[0] == pytest.approx(60) and high[2] - low[2] == pytest.approx(3)
