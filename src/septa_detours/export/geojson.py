"""GeoJSON types and feature builders for the data contract.

Pure functions (no file I/O); writing lives in ``write.py``.

GeoJSON reminders:
    - Coordinates are ``[lon, lat]`` (``shape_coordinates`` already does this).
    - MapLibre styles from *feature* ``properties``; it ignores extra members
      on the FeatureCollection, so anything a style needs goes on every
      feature.
"""

import re
from typing import Literal, TypedDict

type Position = list[float]
"""One ``[lon, lat]`` pair."""

type Properties = dict[str, str | int | None]
"""Feature properties. JSON-friendly scalars only."""


class LineString(TypedDict):
    """GeoJSON LineString geometry."""

    type: Literal["LineString"]
    coordinates: list[Position]


class Point(TypedDict):
    """GeoJSON Point geometry."""

    type: Literal["Point"]
    coordinates: Position


class Feature(TypedDict):
    """GeoJSON Feature with a LineString or Point geometry."""

    type: Literal["Feature"]
    geometry: LineString | Point
    properties: Properties


class FeatureCollection(TypedDict):
    """GeoJSON FeatureCollection."""

    type: Literal["FeatureCollection"]
    features: list[Feature]


_GTFS_COLOR = re.compile(r"[0-9A-Fa-f]{6}")


def css_color(gtfs_color: str | None) -> str | None:
    """Turn a GTFS color (``"EF3340"``) into a CSS one (``"#EF3340"``).

    Null or malformed input gives ``None``: a missing color is better than
    a wrong one, and the frontend has a fallback.
    """
    if gtfs_color is None or not _GTFS_COLOR.fullmatch(gtfs_color):
        return None
    return f"#{gtfs_color}"


def line_feature(coordinates: list[Position], properties: Properties) -> Feature:
    """Wrap one coordinate list as a LineString Feature.

    Args:
        coordinates: ``[lon, lat]`` pairs in drawing order. The outer list
            is shallow-copied.
        properties: Shallow-copied onto the feature, so features never
            share (and later mutations never leak between) property dicts.

    Raises:
        ValueError: If there are fewer than two positions; a valid
            LineString needs at least two. The message includes
            ``properties`` so the bad shape can be identified.
    """
    if len(coordinates) < 2:
        raise ValueError(f"Received {len(coordinates)} pairs for feature: {properties}")
    geometry = LineString(type="LineString", coordinates=coordinates.copy())
    return Feature(type="Feature", geometry=geometry, properties=properties.copy())


def point_feature(position: Position, properties: Properties) -> Feature:
    """Wrap one ``[lon, lat]`` position as a Point Feature.

    Args:
        position: ``[lon, lat]``, copied. Bounds aren't checked here (the
            caller's model already validates them).
        properties: Shallow-copied onto the feature, as in ``line_feature``.

    Raises:
        ValueError: If ``position`` doesn't have exactly two numbers. GeoJSON
            allows a third (altitude), but nothing here produces one, so it
            would mean a bug. The message includes ``properties``.
    """
    if len(position) != 2:
        raise ValueError(f"Received {len(position)} numbers for point: {properties}")
    geometry = Point(type="Point", coordinates=position.copy())
    return Feature(type="Feature", geometry=geometry, properties=properties.copy())
