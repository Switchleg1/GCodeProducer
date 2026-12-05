"""Wall-following contours must adapt to mixed walls without cutting islands."""

import numpy as np
import pytest
from shapely.geometry import LineString

from gcodeproducer.core.cam.paths import contour_pocket, pocket_region, direction_for, orient_contour
from gcodeproducer.core.geometry import area
from gcodeproducer.core.libraries.profile import Profile
from gcodeproducer.core.jobs.job import Job
from gcodeproducer.core.cam import Operation, CAMSetup, ToolGroup
from tests.helpers import circle


def line(points):
    return LineString(np.vstack((points, points[0])))


def test_annulus_produces_only_concentric_closed_contours():
    paths = contour_pocket([circle(20), circle(10)], 1.5, 0, 40, "climb")
    assert len(paths) > 4
    for points in paths:
        radii = np.linalg.norm(points, axis=1)
        assert np.ptp(radii) < 0.02
        assert radii.min() >= 11.49 and radii.max() <= 18.51
        assert len(points) > 20
    # The wall's rings first, from the wall inwards; then the island's, from the middle back to the island.
    assert area(paths[0]) > 0 and area(paths[-1]) < 0
    assert np.linalg.norm(paths[0], axis=1).max() > 18.4 and np.linalg.norm(paths[-1], axis=1).min() < 11.6


def test_where_the_fronts_from_wall_and_island_meet_no_ring_takes_two_stepovers():
    """The first ring of the island's family used to meet the whole band left between the families."""
    from shapely.geometry import LineString, Point

    from gcodeproducer.core.cam.cut_contact import path_contact
    from gcodeproducer.core.cam.paths import link_contours

    radius, stepover = 2.0, 40
    for offset in (0.0, 1.2):  # island in the middle, and off to one side
        region = Point(0, 0).buffer(45, quad_segs=32).difference(Point(offset, 0).buffer(21.8, quad_segs=32))
        loops = [np.asarray(region.exterior.coords)[:-1], np.asarray(region.interiors[0].coords)[:-1]]
        order = []
        contours = contour_pocket(loops, radius, 0, stepover, "climb", region=region, after=order)
        assert len(order) == len(contours) and order[0] == set()
        linked = link_contours(contours, loops, radius, 0, "climb", True, region=region, after=order)

        # Every contour is cut after the ones it needs.
        def around(points):
            return round(float(np.linalg.norm(np.diff(np.vstack((points, points[:1])), axis=0), axis=1).sum()), 6)

        by_length = {around(c): i for i, c in enumerate(contours)}
        assert len(by_length) == len(contours)
        done = []
        for points, _ in linked:
            index = by_length[around(points)]  # (the link may have moved or added the seam point)
            assert order[index] <= set(done)
            done.append(index)
        assert sorted(done) == list(range(len(contours)))
        stock, means = region, []
        for points, _ in linked:
            closed = np.vstack((points, points[:1]))
            _, _, width, lengths = path_contact(points, True, stock, radius)
            means.append(float((width * lengths).sum() / lengths.sum()))
            stock = stock.difference(LineString(closed).buffer(radius))
        assert means[0] > 0.95  # the first ring along the wall is the slot it has to be
        assert max(means[1:]) < 0.5, means  # it was 0.8 for the island family's first ring
        assert stock.area < 0.05  # and everything is cleared


def test_a_speck_of_a_front_the_ring_round_it_sweeps_is_left_out():
    from shapely.geometry import Point

    region = Point(0, 0).buffer(45, quad_segs=32).difference(Point(0, 0).buffer(21.8, quad_segs=9))
    loops = [np.asarray(region.exterior.coords)[:-1], np.asarray(region.interiors[0].coords)[:-1]]
    paths = contour_pocket(loops, 2.0, 0, 40, "climb", region=region)
    lengths = [float(np.linalg.norm(np.diff(np.vstack((p, p[:1])), axis=0), axis=1).sum()) for p in paths]
    assert min(lengths) > 100 and len(paths) == 13  # six from the wall, six from the island, one along the middle


def test_square_and_circle_fronts_merge_into_mixed_shape_contours():
    square = np.array([[-10, -10], [10, -10], [10, 10], [-10, 10]])
    loops = [square, circle(3)]
    paths = contour_pocket(loops, 1, 0, 40, "climb")
    centres = pocket_region(loops).buffer(-1)
    assert len(paths) > 10
    # Later fronts split at the wall: curved island arcs join straight wall segments.
    mixed = []
    for p in paths:
        assert centres.buffer(1e-6).covers(line(p))
        delta = np.roll(p, -1, axis=0) - p
        axis_aligned = (np.abs(delta[:, 0]) < 1e-7) | (np.abs(delta[:, 1]) < 1e-7)
        if axis_aligned.any() and (~axis_aligned).sum() > 8:
            mixed.append(p)
    assert len(mixed) >= 4


def test_direction_and_meander():
    loops = [circle(20), circle(10)]
    climb = contour_pocket(loops, 1, 0, 40, "climb")
    conventional = contour_pocket(loops, 1, 0, 40, "conventional")
    assert len(climb) == len(conventional)
    for a, b in zip(climb, conventional):
        assert area(a) * area(b) < 0
        assert np.allclose(np.sort(a, axis=0), np.sort(b, axis=0))
    meander = contour_pocket([circle(10)], 1, 0, 40, "meander")
    assert [area(p) > 0 for p in meander] == [i % 2 == 0 for i in range(len(meander))]
    # Clockwise M3 spindle: climb outside island/profile is CW, pocket wall is CCW.
    assert area(orient_contour(circle(5), "climb", material_inside=True)) < 0
    assert area(orient_contour(circle(5), "climb", material_inside=False)) > 0


def test_machine_default_and_operation_override_persist():
    machine = Profile("machine", "router", workflow="cam")
    job = Job("cam", machine)
    op = Operation(kind="pocket")
    assert direction_for(job, op) == "climb"
    machine.values["cut_direction"] = "conventional"
    assert direction_for(job, op) == "conventional"
    op.cut_direction = "meander"
    assert direction_for(job, op) == "meander"
    setup = CAMSetup([ToolGroup("tool", [op])])
    restored = CAMSetup.from_dict(setup.to_dict()).groups[0].operations[0]
    assert restored.cut_direction == "meander" and restored.strategy == "wall_parallel"
    assert Profile.from_dict(machine.to_dict()).get("cut_direction") == "conventional"


def test_operation_generator_inherits_machine_and_can_keep_raster(libset):
    from tests.helpers import stepped_part, floor_ref, job_for
    from gcodeproducer.core.cam.planning import generate
    from gcodeproducer.stages.base import StageContext

    mesh = stepped_part()
    job, op = job_for(mesh, [floor_ref(mesh)], libset)
    generate(job, StageContext())
    climb = [area(p.points) for p in job.layers[0].paths]
    assert all(p.closed for p in job.layers[0].paths)
    job.machine.values["cut_direction"] = "conventional"
    generate(job, StageContext())
    conventional = [area(p.points) for p in job.layers[0].paths]
    assert all(a * b < 0 for a, b in zip(climb, conventional))
    op.cut_direction = "climb"
    generate(job, StageContext())
    assert np.allclose(climb, [area(p.points) for p in job.layers[0].paths])
    op.strategy = "raster_y"
    generate(job, StageContext())
    assert any(not p.closed for p in job.layers[0].paths)


def test_large_stepover_is_capped_for_front_coverage():
    messages = []
    paths = contour_pocket([circle(10)], 1, 0, 100, "climb", messages.append)
    assert paths and any("50%" in m for m in messages)


@pytest.mark.parametrize(
    "loops,match",
    [
        ([np.array([[0, 0], [10, 10], [0, 10], [10, 0]])], "invalid"),
        ([circle(1)], "too small"),
    ],
)
def test_invalid_or_unreachable_regions_fail(loops, match):
    with pytest.raises(ValueError, match=match):
        contour_pocket(loops, 2, 0, 40, "climb")
