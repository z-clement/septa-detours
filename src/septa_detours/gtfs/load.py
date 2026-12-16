"""Read SEPTA GTFS tables from disk into Polars DataFrames.

Every table is read with all columns as strings, then only known-numeric
columns are cast (each loader's ``*_SCHEMA``). This protects IDs such as
``route_id`` ("124" vs "L1") and ``shape_id`` ("001005") from type
inference.

Every returned frame has a ``feed`` column ("bus" or "rail"), because IDs
are only unique within a single feed.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

import polars as pl
from polars.exceptions import ColumnNotFoundError

# Re-exported (``X as X``): callers import them from here.
from septa_detours.feeds import ALL_FEEDS as ALL_FEEDS
from septa_detours.feeds import Feed as Feed
from septa_detours.paths import GTFS_DIR

# What each loader returns: the columns kept from its table, with their
# dtypes once loaded, then ``feed``. Only columns present in BOTH feeds
# belong here, so the per-feed frames can be stacked with pl.concat.
# Integer widths fit the GTFS spec's legal range, not today's data.
ROUTES_SCHEMA = pl.Schema(
    {
        "route_id": pl.String,
        "route_short_name": pl.String,
        "route_long_name": pl.String,
        "route_type": pl.Int16,
        "route_color": pl.String,
        "route_text_color": pl.String,
        "feed": pl.String,
    }
)
TRIPS_SCHEMA = pl.Schema(
    {
        "route_id": pl.String,
        "service_id": pl.String,
        "trip_id": pl.String,
        "trip_headsign": pl.String,
        "direction_id": pl.Int8,
        "shape_id": pl.String,
        "feed": pl.String,
    }
)
DIRECTIONS_SCHEMA = pl.Schema(
    {
        "route_id": pl.String,
        "direction_id": pl.Int8,
        "direction": pl.String,
        "direction_destination": pl.String,
        "feed": pl.String,
    }
)
STOPS_SCHEMA = pl.Schema(
    {
        "stop_id": pl.String,
        "stop_name": pl.String,
        "stop_lat": pl.Float64,
        "stop_lon": pl.Float64,
        "wheelchair_boarding": pl.Int8,
        "feed": pl.String,
    }
)
ROUTE_STOPS_SCHEMA = pl.Schema(
    {
        "route_id": pl.String,
        "direction_id": pl.Int8,
        "stop_id": pl.String,
        "route_stop_sort_order": pl.Int32,
        "feed": pl.String,
    }
)
STOP_TIMES_SCHEMA = pl.Schema(
    {
        "trip_id": pl.String,
        "stop_id": pl.String,
        "pickup_type": pl.Int8,
        "drop_off_type": pl.Int8,
        "feed": pl.String,
    }
)
SERVED_STOPS_SCHEMA = pl.Schema(
    {
        "route_id": pl.String,
        "direction_id": pl.Int8,
        "stop_id": pl.String,
        "feed": pl.String,
    }
)
"""What ``load_served_stops`` returns (not a table: no ``TABLE_SCHEMAS`` entry)."""
SHAPES_SCHEMA = pl.Schema(
    {
        "shape_id": pl.String,
        "shape_pt_lat": pl.Float64,
        "shape_pt_lon": pl.Float64,
        "shape_pt_sequence": pl.Int32,
        "feed": pl.String,
    }
)
FEED_INFO_SCHEMA = pl.Schema(
    {
        "feed_version": pl.String,
        "feed_start_date": pl.String,
        "feed_end_date": pl.String,
        "feed": pl.String,
    }
)
CALENDAR_SCHEMA = pl.Schema(
    {
        "service_id": pl.String,
        "monday": pl.Int8,
        "tuesday": pl.Int8,
        "wednesday": pl.Int8,
        "thursday": pl.Int8,
        "friday": pl.Int8,
        "saturday": pl.Int8,
        "sunday": pl.Int8,
        "start_date": pl.String,
        "end_date": pl.String,
        "feed": pl.String,
    }
)
CALENDAR_DATES_SCHEMA = pl.Schema(
    {
        "service_id": pl.String,
        "date": pl.String,
        "exception_type": pl.Int8,
        "feed": pl.String,
    }
)

TABLE_SCHEMAS: Mapping[str, pl.Schema] = {
    "routes": ROUTES_SCHEMA,
    "trips": TRIPS_SCHEMA,
    "directions": DIRECTIONS_SCHEMA,
    "stops": STOPS_SCHEMA,
    "route_stops": ROUTE_STOPS_SCHEMA,
    "stop_times": STOP_TIMES_SCHEMA,
    "shapes": SHAPES_SCHEMA,
    "feed_info": FEED_INFO_SCHEMA,
    "calendar": CALENDAR_SCHEMA,
    "calendar_dates": CALENDAR_DATES_SCHEMA,
}
"""Every table a loader reads (name without ``.txt``), with its schema.

``gtfs unpack`` extracts only these tables: a new loader adds its table
here.
"""


def feed_dir(feed: Feed, root: Path = GTFS_DIR) -> Path:
    """Return the directory that holds ``feed``'s ``.txt`` files.

    Expects ``root/<feed>/routes.txt`` etc. (no extra nesting).
    """
    return root / feed


def read_table(
    feed: Feed,
    table: str,
    columns: Sequence[str],
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Read one GTFS table from one feed as all-string columns.

    Keeps only ``columns`` (in that order) and adds a ``feed`` column.
    Empty strings in GTFS mean "no value"; they become nulls here.

    Args:
        feed: Which feed to read.
        table: Table name without extension, e.g. ``"routes"``.
        columns: Columns to keep.
        root: Directory containing the feed directories.

    Raises:
        FileNotFoundError: The feed has no ``<table>.txt``.
        ValueError: A column in ``columns`` is missing from the file. The
            message names the feed and table, the chained error the
            column: clearer than a failed join later.
    """
    source = feed_dir(feed, root) / f"{table}.txt"
    try:
        df = pl.read_csv(source, columns=columns, infer_schema=False)
    except ColumnNotFoundError as err:
        raise _missing_column(feed, table) from err
    return df.with_columns(_EMPTY_TO_NULL, pl.lit(feed).alias("feed"))


# read_csv only nulls unquoted empty fields; quoted "" stays an empty string
_EMPTY_TO_NULL = pl.col(pl.String).replace("", None)


def _missing_column(feed: Feed, table: str) -> ValueError:
    return ValueError(f"{feed} feed's {table}.txt is missing an expected column.")


def _load(
    feeds: Sequence[Feed],
    table: str,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``table`` for ``feeds``, stacked into one frame and cast to its schema."""
    schema = TABLE_SCHEMAS[table]
    columns = [name for name in schema if name != "feed"]
    frames = [read_table(feed, table, columns, root) for feed in feeds]
    return pl.concat(frames, how="vertical").cast(schema)


def load_routes(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``routes`` for the given feeds, stacked into one frame.

    Columns and dtypes: ``ROUTES_SCHEMA``. The bus feed includes metro
    lines (L1, B1, route_type 1), so filter by ``route_type``, not by
    ``feed``, when you mean a mode.
    """
    return _load(feeds, "routes", root)


def load_trips(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``trips`` for the given feeds, stacked into one frame.

    Columns and dtypes: ``TRIPS_SCHEMA`` (``shape_id`` stays a string).
    """
    return _load(feeds, "trips", root)


def load_directions(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``directions`` for the given feeds, stacked into one frame.

    ``directions.txt`` is not part of the GTFS spec; it's an extension SEPTA
    publishes, naming each ``(route_id, direction_id)``'s direction (e.g.
    route 55: ``0`` = ``"Northbound"``, ``1`` = ``"Southbound"``). Bus
    routes mostly use compass names, a few use ``"Inbound"``/``"Outbound"``
    /``"Loop"``; rail uses only ``"Inbound"``/``"Outbound"``. Some routes
    have only one row.

    Columns and dtypes: ``DIRECTIONS_SCHEMA``; ``direction_id`` has
    ``load_trips``' dtype, so the two join without a cast. A feed without
    the file raises ``FileNotFoundError``: if SEPTA drops the extension,
    we should notice.
    """
    return _load(feeds, "directions", root)


def load_stops(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``stops`` for the given feeds, stacked into one frame.

    Columns and dtypes: ``STOPS_SCHEMA`` (``stop_id`` stays a string).
    ``wheelchair_boarding`` is GTFS's: 0 or null no information, 1
    accessible, 2 not.

    Rows without coordinates are kept (null lat/lon), not dropped: GTFS
    allows them for ``location_type`` 3 (generic node) and 4 (boarding
    area), and the bus feed has such rows inside stations (e.g. "Track 1
    Boarding - South Side"). Callers needing points must drop
    nulls themselves. ``location_type`` isn't loaded: the rail feed lacks
    the column, and only shared columns are loaded.
    """
    return _load(feeds, "stops", root)


def load_route_stops(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``route_stops`` for the given feeds, stacked into one frame.

    ``route_stops.txt`` is not part of the GTFS spec; it's an extension
    SEPTA publishes, listing each ``(route_id, direction_id)``'s stops in
    ``route_stop_sort_order`` (ascending, with gaps). It lists stops no
    trip serves, and stop IDs missing from ``stops.txt``: check against
    ``load_served_stops`` and ``load_stops``.

    Columns and dtypes: ``ROUTE_STOPS_SCHEMA``; ``direction_id`` has
    ``load_trips``' dtype. A feed without the file raises
    ``FileNotFoundError``.
    """
    return _load(feeds, "route_stops", root)


def load_served_stops(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load every ``(route_id, direction_id, stop_id)`` some trip calls at.

    Joins ``stop_times`` (its ``STOP_TIMES_SCHEMA`` columns) to ``trips``
    while scanning, so the bus feed's 100+ MB file is never held whole.
    Columns and dtypes: ``SERVED_STOPS_SCHEMA``, one row per distinct
    triple, sorted within each feed. Dropped: a stop time whose trip isn't
    in ``trips.txt``, and one with ``pickup_type`` and ``drop_off_type``
    both 1 (the trip passes the stop without stopping).

    Raises:
        FileNotFoundError: A feed has no ``stop_times.txt`` or ``trips.txt``.
        ValueError: A column is missing, as ``read_table``.
    """
    columns = [name for name in STOP_TIMES_SCHEMA if name != "feed"]
    keys = [name for name in SERVED_STOPS_SCHEMA if name != "feed"]
    frames = []
    for feed in feeds:
        trips = load_trips([feed], root).lazy()
        trips = trips.select("trip_id", "route_id", "direction_id")
        source = feed_dir(feed, root) / "stop_times.txt"
        served = (
            pl.scan_csv(source, infer_schema=False)
            .select(columns)
            .with_columns(_EMPTY_TO_NULL)
            .cast({"pickup_type": pl.Int8, "drop_off_type": pl.Int8})
            # empty means 0 (a regular stop), so null must not match 1
            .filter(
                ~(
                    pl.col("pickup_type").eq_missing(1)
                    & pl.col("drop_off_type").eq_missing(1)
                )
            )
            .join(trips, on="trip_id")
            .select(keys)
            .unique()
            .sort(keys)
            .with_columns(pl.lit(feed).alias("feed"))
        )
        try:
            frames.append(served.collect(engine="streaming"))
        except ColumnNotFoundError as err:
            raise _missing_column(feed, "stop_times") from err
    return pl.concat(frames, how="vertical").cast(SERVED_STOPS_SCHEMA)


def load_shapes(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``shapes`` for the given feeds, stacked into one frame.

    Columns and dtypes: ``SHAPES_SCHEMA``. Does not sort; ordering is the
    caller's job (see ``shapes.shape_coordinates``).
    """
    return _load(feeds, "shapes", root)


def load_feed_info(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``feed_info`` for the given feeds: which GTFS release this is.

    SEPTA publishes one row per feed, e.g. ``feed_version`` ``v202611220``,
    valid ``20261122`` to ``20270220``. Columns: ``FEED_INFO_SCHEMA``,
    all strings (the dates are ``YYYYMMDD``; nothing needs them as dates).
    Both real files have CRLF line endings.

    ``feed_info.txt`` is optional in GTFS: a feed without it raises
    ``FileNotFoundError``, and the caller decides what that means.
    """
    return _load(feeds, "feed_info", root)


def load_calendar(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``calendar`` for the given feeds: each service's weekly pattern.

    Columns and dtypes: ``CALENDAR_SCHEMA``; the dates stay ``YYYYMMDD``
    strings (``service.running_services`` reads them). A feed without the
    file raises ``FileNotFoundError``.
    """
    return _load(feeds, "calendar", root)


def load_calendar_dates(
    feeds: Sequence[Feed] = ALL_FEEDS,
    root: Path = GTFS_DIR,
) -> pl.DataFrame:
    """Load ``calendar_dates`` for the given feeds: services added or removed.

    Columns and dtypes: ``CALENDAR_DATES_SCHEMA``; ``date`` stays a
    ``YYYYMMDD`` string. A feed without the file raises
    ``FileNotFoundError``.
    """
    return _load(feeds, "calendar_dates", root)
