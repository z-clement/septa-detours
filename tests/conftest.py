"""Shared test helpers, as pytest fixtures.

``tests/`` has no ``__init__.py``, so test modules can't import from each
other; anything shared lives here as a fixture (a callable, if it needs
arguments).

- Saved real alerts in ``fixtures/alerts/``.
- Real street excerpts in ``fixtures/streets/``, as a ``MatchReference``.
- Hand-built GTFS ``routes``, ``trips`` and ``directions`` frames (real
  GTFS is not committed), on the loaders' own schemas.
"""

import json
from collections.abc import Callable
from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import (
    DIRECTIONS_SCHEMA,
    ROUTES_SCHEMA,
    SHAPES_SCHEMA,
    TRIPS_SCHEMA,
)
from septa_detours.match.notice import MatchReference, build_match_reference
from septa_detours.streets.load import STREET_WAYS_SCHEMA

ALERT_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "alerts"
STREETS_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "streets"


@pytest.fixture
def routes_from_ids() -> Callable[[list[tuple[str, str]]], pl.DataFrame]:
    """Return a builder: ``(feed, route_id)`` pairs -> a ``routes`` frame.

    For code that reads only ``feed`` and ``route_id`` (``match/``). Other
    columns get placeholders: short name = ``route_id``, type 3 (bus),
    colors ``EF3340``/``FFFFFF``. Rows keep the given order.
    """

    def build(rows: list[tuple[str, str]]) -> pl.DataFrame:
        full_rows = [
            (route_id, route_id, "Somewhere", 3, "EF3340", "FFFFFF", feed)
            for feed, route_id in rows
        ]
        return pl.DataFrame(full_rows, schema=ROUTES_SCHEMA, orient="row")

    return build


@pytest.fixture
def trips_from_rows() -> Callable[[list[tuple[str, str, int, str]]], pl.DataFrame]:
    """Return a builder: ``(feed, route_id, direction_id, shape_id)`` -> trips.

    One trip per row; ``trip_id`` is unique per row (as in real data),
    ``service_id``/``trip_headsign`` are placeholders.
    """

    def build(rows: list[tuple[str, str, int, str]]) -> pl.DataFrame:
        full_rows = [
            (route_id, "WKDY", f"trip{i}", "Somewhere", direction_id, shape_id, feed)
            for i, (feed, route_id, direction_id, shape_id) in enumerate(rows)
        ]
        return pl.DataFrame(full_rows, schema=TRIPS_SCHEMA, orient="row")

    return build


@pytest.fixture
def directions_from_rows() -> Callable[
    [list[tuple[str, str, int, str | None]]], pl.DataFrame
]:
    """Return a builder: ``(feed, route_id, direction_id, direction)`` -> frame.

    ``direction_destination`` is a placeholder (``match/`` doesn't read it).
    """

    def build(rows: list[tuple[str, str, int, str | None]]) -> pl.DataFrame:
        full_rows = [
            (route_id, direction_id, direction, "Somewhere", feed)
            for feed, route_id, direction_id, direction in rows
        ]
        return pl.DataFrame(full_rows, schema=DIRECTIONS_SCHEMA, orient="row")

    return build


@pytest.fixture
def read_alert_fixture() -> Callable[[str], bytes]:
    """Return a loader: fixture file name -> its raw bytes.

    Takes the full name, e.g. ``"2026-11-25T025344Z__bus_route_55.json"``,
    so a typo fails loudly with ``FileNotFoundError``.
    """

    def read(name: str) -> bytes:
        return (ALERT_FIXTURE_DIR / name).read_bytes()

    return read


@pytest.fixture
def alert_fixture_names() -> list[str]:
    """Every alert fixture file name, sorted (README.md excluded)."""
    return sorted(path.name for path in ALERT_FIXTURE_DIR.glob("*.json"))


@pytest.fixture
def street_excerpt(
    routes_from_ids, trips_from_rows, directions_from_rows
) -> Callable[[str], MatchReference]:
    """Return a loader: excerpt name (``"tinicum"``) -> its ``MatchReference``.

    Real streets and real (clipped) bus shapes in one box, from
    ``fixtures/streets/<name>.json`` (see ``extract.py`` there): matching
    a real notice against it runs on real geometry.
    """

    def load(name: str) -> MatchReference:
        excerpt = json.loads((STREETS_FIXTURE_DIR / f"{name}.json").read_text())
        trips = [("bus", *row) for row in excerpt["trips"]]
        shapes = [
            (shape_id, lat, lon, sequence, "bus")
            for shape_id, line in excerpt["shapes"].items()
            for sequence, (lon, lat) in enumerate(line, start=1)
        ]
        return build_match_reference(
            routes=routes_from_ids(
                [("bus", r) for r in dict.fromkeys(r for _, r, _, _ in trips)]
            ),
            trips=trips_from_rows(trips),
            directions=directions_from_rows(
                [("bus", *row) for row in excerpt["directions"]]
            ),
            shapes=pl.DataFrame(shapes, schema=SHAPES_SCHEMA, orient="row"),
            ways=pl.DataFrame(excerpt["ways"], schema=STREET_WAYS_SCHEMA, orient="row"),
        )

    return load
