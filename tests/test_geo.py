import itertools
import math

import pytest

from septa_detours.geo import (
    EARTH_RADIUS_M,
    LocalProjection,
    NearLine,
    distance_to_line_m,
    metres_between,
    nearest_along,
    widened_box,
)

# Near 17th & Washington.
LON, LAT = -75.1716, 39.9385

# Worked out by hand from the mean Earth radius (1 deg = 111,195 m): at
# LAT, 0.001 deg of longitude is 85.27 m and 0.001 deg of latitude 111.20 m.
EAST_M = 85.27
NORTH_M = 111.20


def test_distance_on_a_vertex_is_zero() -> None:
    line = [[LON - 0.001, LAT], [LON, LAT], [LON + 0.001, LAT]]
    assert distance_to_line_m(LON, LAT, line) == 0


def test_distance_inside_a_segment_is_zero() -> None:
    line = [[LON - 0.001, LAT], [LON + 0.001, LAT]]
    assert distance_to_line_m(LON, LAT, line) == pytest.approx(0, abs=1e-6)


def test_distance_is_perpendicular_not_to_a_vertex() -> None:
    # A north-south line 0.001 deg east; its vertices are farther away
    # (~140 m) than the line itself.
    line = [[LON + 0.001, LAT - 0.001], [LON + 0.001, LAT + 0.001]]
    assert distance_to_line_m(LON, LAT, line) == pytest.approx(EAST_M, rel=1e-3)


@pytest.mark.parametrize(
    "line",
    [
        [[LON, LAT + 0.001], [LON, LAT + 0.002]],  # point is before the start
        [[LON, LAT + 0.002], [LON, LAT + 0.001]],  # ... or past the end
    ],
)
def test_distance_clamps_to_segment_end(line: list[list[float]]) -> None:
    assert distance_to_line_m(LON, LAT, line) == pytest.approx(NORTH_M, rel=1e-3)


def test_distance_uses_nearest_segment_anywhere_in_line() -> None:
    line = [
        [LON + 0.01, LAT + 0.01],
        [LON + 0.01, LAT + 0.005],
        [LON + 0.001, LAT - 0.001],  # nearest segment is the last one
        [LON + 0.001, LAT + 0.001],
    ]
    assert distance_to_line_m(LON, LAT, line) == pytest.approx(EAST_M, rel=1e-3)


def test_distance_to_single_point_line() -> None:
    line = [[LON + 0.001, LAT + 0.001]]
    expected = (EAST_M**2 + NORTH_M**2) ** 0.5
    assert distance_to_line_m(LON, LAT, line) == pytest.approx(expected, rel=1e-3)


def test_distance_with_repeated_vertex() -> None:
    # A zero-length segment (duplicate shape point) is just a point.
    line = [[LON, LAT + 0.001], [LON, LAT + 0.001], [LON, LAT + 0.002]]
    assert distance_to_line_m(LON, LAT, line) == pytest.approx(NORTH_M, rel=1e-3)


def test_distance_rejects_empty_line() -> None:
    with pytest.raises(ValueError, match="empty line"):
        distance_to_line_m(LON, LAT, [])


# nearest_along: flat metres, with 3-4-5 triangles so results are exact.
BENT = [(0.0, 0.0), (30.0, 0.0), (30.0, 40.0)]


@pytest.mark.parametrize(
    ("point", "expected"),
    [
        ((35.0, 25.0), (5.0, 55.0)),  # beside the second segment
        ((-3.0, -4.0), (5.0, 0.0)),  # before the start
        ((30.0, 48.0), (8.0, 70.0)),  # past the end
        ((12.0, 0.0), (0.0, 12.0)),  # on the line
    ],
)
def test_nearest_along(
    point: tuple[float, float], expected: tuple[float, float]
) -> None:
    assert nearest_along(point, BENT) == expected


def test_nearest_along_takes_the_first_of_equally_near_points() -> None:
    # A square's centre is 5 from three sides: along 5, 15 and 25.
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert nearest_along((5.0, 5.0), square) == (5.0, 5.0)


def test_nearest_along_skips_a_repeated_vertex() -> None:
    line = [(0.0, 0.0), (0.0, 0.0), (6.0, 0.0)]
    assert nearest_along((3.0, 4.0), line) == (4.0, 3.0)


def test_nearest_along_a_single_point_line() -> None:
    assert nearest_along((0.0, 0.0), [(3.0, 4.0)]) == (5.0, 0.0)


def test_nearest_along_rejects_empty_line() -> None:
    with pytest.raises(ValueError, match="empty line"):
        nearest_along((0.0, 0.0), [])


# metres_between: [lon, lat] points near 17th & Washington.
LON, LAT = -75.1716, 39.9385
DEGREE_M = EARTH_RADIUS_M * math.radians(1)


def test_metres_between_same_point_is_zero() -> None:
    assert metres_between([LON, LAT], [LON, LAT]) == 0


def test_metres_between_north_south() -> None:
    assert metres_between([LON, LAT], [LON, LAT + 0.001]) == pytest.approx(
        0.001 * DEGREE_M, rel=1e-9
    )


def test_metres_between_east_west_shrinks_with_latitude() -> None:
    assert metres_between([LON, LAT], [LON + 0.001, LAT]) == pytest.approx(
        0.001 * DEGREE_M * math.cos(math.radians(LAT)), rel=1e-9
    )


def test_metres_between_diagonal_uses_the_mean_latitude() -> None:
    # 0.1 deg each way: one end's latitude would be ~0.3% off.
    east_west = 0.1 * DEGREE_M * math.cos(math.radians(LAT + 0.05))
    assert metres_between([LON, LAT], [LON + 0.1, LAT + 0.1]) == pytest.approx(
        math.hypot(east_west, 0.1 * DEGREE_M), rel=1e-9
    )


def test_metres_between_is_symmetric_and_takes_tuples() -> None:
    a, b = (LON, LAT), (LON + 0.003, LAT - 0.002)
    assert metres_between(a, b) == metres_between(b, a)


# LocalProjection: x east, y north, metres from the origin.


def test_projection_puts_the_origin_at_zero() -> None:
    projection = LocalProjection((LON, LAT), LAT + 0.01)
    assert projection.to_metres([[LON, LAT]]) == [(0.0, 0.0)]
    assert projection.to_lon_lat([(0.0, 0.0)]) == [[LON, LAT]]


def test_projection_x_is_east_y_is_north() -> None:
    projection = LocalProjection((LON, LAT), LAT)
    [(x, y)] = projection.to_metres([(LON - 0.001, LAT + 0.002)])
    assert x == pytest.approx(-0.001 * DEGREE_M * math.cos(math.radians(LAT)), rel=1e-9)
    assert y == pytest.approx(0.002 * DEGREE_M, rel=1e-9)


def test_projection_scales_longitude_at_scale_lat_not_the_origin() -> None:
    # At 60 N a degree of longitude is half the equator's.
    projection = LocalProjection((LON, LAT), 60.0)
    [(x, y)] = projection.to_metres([(LON + 0.001, LAT)])
    assert x == pytest.approx(0.001 * DEGREE_M * 0.5, rel=1e-9)
    assert y == 0


def test_projection_round_trips() -> None:
    projection = LocalProjection((LON, LAT), LAT + 0.01)
    points = [[LON + 0.003, LAT - 0.002], [LON - 0.0105, LAT + 0.0071]]
    back = projection.to_lon_lat(projection.to_metres(points))
    assert back == [pytest.approx(point, abs=1e-12) for point in points]


def test_projection_around_starts_at_the_first_point_scaled_at_the_mean() -> None:
    points = [(LON, LAT), (LON + 0.01, LAT + 0.01), (LON + 0.02, LAT + 0.05)]
    projection = LocalProjection.around(points)
    assert projection.origin == (LON, LAT)
    assert projection.scale_lat == pytest.approx(LAT + 0.02, abs=1e-12)


# NearLine: a zigzag of five ~100 m segments near 17th & Washington, so
# with ``chunk_points=2`` its chunks are segments 0-1, 2-3 and 4.
ZIGZAG = [
    [LON, LAT],
    [LON + 0.001, LAT + 0.0005],
    [LON + 0.002, LAT],
    [LON + 0.003, LAT + 0.0005],
    [LON + 0.004, LAT],
    [LON + 0.005, LAT + 0.0005],
]
RADIUS_M = 30.0


def around(line: list[list[float]]) -> list[tuple[float, float]]:
    """Points beside every vertex and segment middle, from well inside
    ``RADIUS_M`` to just outside it, in eight directions."""
    anchors = [
        *line,
        *([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] for a, b in itertools.pairwise(line)),
    ]
    points = []
    for lon, lat in anchors:
        for fraction in (0.5, 0.9, 0.99, 1.01, 1.5):
            metres = RADIUS_M * fraction
            for angle in range(0, 360, 45):
                east = metres * math.cos(math.radians(angle))
                north = metres * math.sin(math.radians(angle))
                points.append(
                    (
                        lon + east / (DEGREE_M * math.cos(math.radians(lat))),
                        lat + north / DEGREE_M,
                    )
                )
    return points


@pytest.mark.parametrize("chunk_points", [1, 2, 3, 32])
@pytest.mark.parametrize("line", [ZIGZAG, ZIGZAG[:2], ZIGZAG[:1]])
def test_near_line_agrees_with_distance_to_line(
    line: list[list[float]], chunk_points: int
) -> None:
    prepared = NearLine(line, RADIUS_M, chunk_points)
    points = around(line)
    expected = [distance_to_line_m(lon, lat, line) <= RADIUS_M for lon, lat in points]
    assert [prepared.is_near(lon, lat) for lon, lat in points] == expected
    assert True in expected
    assert False in expected


def test_near_line_beside_the_segment_where_two_chunks_meet() -> None:
    # Six points due east, ~85 m apart; with chunk_points=2 the chunks are
    # points 0-2, 2-4 and 4-5. North of the middle of segment 1-2 (the
    # first chunk's last), ~43 m from any vertex.
    line = [[LON + 0.001 * index, LAT] for index in range(6)]
    prepared = NearLine(line, 20.0, chunk_points=2)
    lon = LON + 0.0015
    inside, outside = (LAT + metres / DEGREE_M for metres in (19.0, 21.0))
    assert distance_to_line_m(lon, inside, line) < 20.0
    assert distance_to_line_m(lon, outside, line) > 20.0
    assert prepared.is_near(lon, inside)
    assert not prepared.is_near(lon, outside)


def test_near_line_counts_a_point_exactly_at_the_radius() -> None:
    lon, lat = LON + 0.0015, LAT + 0.00025 + 25.0 / DEGREE_M
    radius = distance_to_line_m(lon, lat, ZIGZAG)
    assert NearLine(ZIGZAG, radius, chunk_points=2).is_near(lon, lat)
    assert not NearLine(ZIGZAG, math.nextafter(radius, 0), 2).is_near(lon, lat)


def test_near_line_keeps_its_line_and_radius() -> None:
    prepared = NearLine(ZIGZAG, RADIUS_M)
    assert prepared.line is ZIGZAG
    assert prepared.radius_m == RADIUS_M


@pytest.mark.parametrize(
    ("line", "radius", "chunk_points", "message"),
    [
        ([], RADIUS_M, 32, "empty line"),
        (ZIGZAG, -1.0, 32, "radius_m must be >= 0, got -1.0"),
        (ZIGZAG, math.nan, 32, "radius_m must be >= 0, got nan"),
        (ZIGZAG, RADIUS_M, 0, "chunk_points must be >= 1, got 0"),
    ],
)
def test_near_line_rejects(
    line: list[list[float]], radius: float, chunk_points: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        NearLine(line, radius, chunk_points)


def test_widened_box_edges_are_at_least_the_margin_away() -> None:
    west, south, east, north = widened_box(ZIGZAG, RADIUS_M)
    edges = [
        (west, LAT),
        (east, LAT + 0.0005),
        (LON + 0.001, north),
        (LON + 0.002, south),
        (west, south),
        (west, north),
        (east, south),
        (east, north),
    ]
    distances = [distance_to_line_m(lon, lat, ZIGZAG) for lon, lat in edges]
    assert [d >= RADIUS_M for d in distances] == [True] * len(edges)
    # Snug: the edge facing each extreme vertex is the margin away.
    assert distances[:4] == pytest.approx([RADIUS_M] * 4, abs=1e-3)


def test_widened_box_sizes_longitude_at_the_highest_latitude() -> None:
    # Far north a degree of longitude shrinks fast with latitude: the
    # east-west margin must hold at the box's northern edge, not just at
    # the line's northernmost point.
    line = [[10.0, 69.99], [10.0, 70.0]]
    west, south, east, north = widened_box(line, 1000.0)
    lat_margin = north - 70.0
    assert lat_margin == pytest.approx(1000.0 / DEGREE_M, rel=1e-6)
    assert 69.99 - south == pytest.approx(lat_margin, rel=1e-9)
    at_north_edge = lat_margin / math.cos(math.radians(north))
    assert east - 10.0 == pytest.approx(at_north_edge, rel=1e-9)
    assert 10.0 - west == pytest.approx(at_north_edge, rel=1e-9)
