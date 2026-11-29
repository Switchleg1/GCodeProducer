import numpy as np
import pytest
from shapely.geometry import LineString, box

from gcodeproducer.core.cam.wavefront.entry import seed_entry


@pytest.mark.parametrize("angle", [3.0, 10.0, 18.0])
def test_entry_respects_slope_and_credits_only_the_flat_lap(angle):
    stock = box(0, 0, 20, 12)
    region = stock.buffer(-1).difference(box(11, 4, 16, 8))
    entry = seed_entry(region, stock, radius=1.0, top=0.0, depth=-1.5, lead_angle=angle, sense=-1)
    assert entry is not None
    p = entry.points
    assert region.covers(LineString(p[:, :2]))
    assert p[0, 2] == 0 and p[-1, 2] == -1.5
    dz = -np.diff(p[:, 2])
    assert np.all(dz >= 0) and np.all(
        dz <= np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1) * np.tan(np.deg2rad(angle)) + 1e-12
    )
    flat = p[p[:, 2] == -1.5, :2]
    np.testing.assert_array_equal(flat[0], flat[-2])
    assert len(flat) > 20
    assert stock.difference(LineString(flat[:-1]).buffer(1.0)).symmetric_difference(entry.remaining).area < 1e-8


def test_entry_declines_when_no_orbit_fits_or_depth_exceeds_budget():
    stock = box(0, 0, 20, 12)
    assert seed_entry(box(1, 1, 2, 1.01), stock, radius=1.0, top=0.0, depth=-1.0) is None
    assert seed_entry(stock.buffer(-1), stock, radius=1.0, top=0.0, depth=-1e6) is None
    assert seed_entry(stock.buffer(-1), stock.difference(stock), radius=1.0, top=0.0, depth=-1.0) is None
