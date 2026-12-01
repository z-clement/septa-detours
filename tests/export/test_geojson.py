"""Tests for ``export.geojson``: the feature builders and colors."""

import json

import pytest

from septa_detours.export.geojson import (
    Properties,
    css_color,
    line_feature,
    point_feature,
)

# Realistic Philly coordinates in [lon, lat] order (lon ~ -75, lat ~ 40),
# so a lat/lon swap can't go unnoticed. Each line is distinct.
LINE_A = [[-75.25878, 39.961991], [-75.2101, 39.9588], [-75.1652, 39.9526]]
LINE_C = [[-75.1803, 39.9496], [-75.1711, 39.9509]]


# --- css_color ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("gtfs_color", "expected"),
    [
        ("EF3340", "#EF3340"),
        ("ef3340", "#ef3340"),
        (None, None),
        ("F00", None),
        ("#EF3340", None),
        ("GGGGGG", None),
        ("EF33401", None),
        (" EF3340", None),
    ],
)
def test_css_color(gtfs_color, expected):
    """Valid 6-digit hex gets a ``#``; null or malformed becomes ``None``."""
    assert css_color(gtfs_color) == expected


# --- line_feature -------------------------------------------------------------


def test_line_feature_structure():
    """The whole Feature, so any wrong key or ``type`` value fails."""
    output = line_feature(LINE_A, {"shape_id": "317337", "direction_id": 0})
    expected = {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": LINE_A},
        "properties": {"shape_id": "317337", "direction_id": 0},
    }
    assert expected == output


def test_line_feature_accepts_two_points():
    """Two positions is the minimum valid LineString."""
    output = line_feature(LINE_C, {})
    assert output["geometry"]["coordinates"] == LINE_C


@pytest.mark.parametrize("coordinates", [[], [[-75.1652, 39.9526]]])
def test_line_feature_too_few_points_raises_with_properties(coordinates):
    """Under two positions raises, and the message identifies the shape."""
    with pytest.raises(ValueError, match="317337"):
        line_feature(coordinates, {"shape_id": "317337"})


def test_line_feature_does_not_share_properties():
    """Mutating the caller's dict afterwards doesn't change the feature."""
    properties = {"shape_id": "317337"}
    output = line_feature(LINE_A, properties)
    properties["shape_id"] = "changed"
    assert output["properties"] == {"shape_id": "317337"}


def test_line_feature_does_not_share_coordinate_list():
    """Appending to the caller's list afterwards doesn't change the feature."""
    coordinates = [list(pair) for pair in LINE_A]
    output = line_feature(coordinates, {})
    coordinates.append([-75.0, 40.0])
    assert output["geometry"]["coordinates"] == LINE_A


# --- point_feature ------------------------------------------------------------

# Near 17th & Washington; lon ~ -75 so a lat/lon swap would show.
POINT = [-75.1716, 39.9385]


def test_point_feature_structure():
    """The whole Feature, so any wrong key or ``type`` value fails."""
    output = point_feature(POINT, {"source_key": "661b7024a25d2bbd", "node_id": 11})
    expected = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [-75.1716, 39.9385]},
        "properties": {"source_key": "661b7024a25d2bbd", "node_id": 11},
    }
    assert expected == output


def test_point_feature_serializes_as_geojson():
    """Round-trips through JSON unchanged: plain dicts, lists and floats."""
    output = point_feature(POINT, {"status": None})
    assert json.loads(json.dumps(output)) == output


@pytest.mark.parametrize(
    "position",
    [[], [-75.1716], [-75.1716, 39.9385, 12.0]],
    ids=["empty", "one", "three"],
)
def test_point_feature_wrong_length_raises_with_properties(position):
    with pytest.raises(ValueError, match="661b7024a25d2bbd"):
        point_feature(position, {"source_key": "661b7024a25d2bbd"})


def test_point_feature_does_not_share_properties():
    properties: Properties = {"source_key": "661b7024a25d2bbd"}
    output = point_feature(POINT, properties)
    properties["source_key"] = "changed"
    assert output["properties"] == {"source_key": "661b7024a25d2bbd"}


def test_point_feature_does_not_share_position():
    position = list(POINT)
    output = point_feature(position, {})
    position[0] = 0.0
    assert output["geometry"]["coordinates"] == POINT
