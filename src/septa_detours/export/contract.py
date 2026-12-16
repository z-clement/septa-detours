"""The data contract: every file the web page reads, as Python types.

The page reads only these files, all under ``web/data/``; nothing else
(overview: ``docs/architecture.md``, "Export and the data contract").
Layout::

    status.json             Status (read first: its schema_version)
    routes.json             list[RouteEntry], in display order
    network.geojson         FeatureCollection (NETWORK_PROPERTIES)
    starts.geojson          FeatureCollection (START_PROPERTIES)
    skipped.geojson         FeatureCollection (SKIPPED_PROPERTIES)
    paths.geojson           FeatureCollection (PATH_PROPERTIES)
    stops.geojson           FeatureCollection (STOP_PROPERTIES)
    routes/<key>.json       RouteDetail
    timetable/<key>/<YYYY-MM-DD>.json
                            list[TimetableTrip]: one route's trips on one
                            service date (bus feed routes only; dates in
                            Status.timetables)

Each export overwrites these in place (no history), one file at a time;
a page loading mid-export may rarely mix old and new files.

Plain JSON files (not GeoJSON) keep lists as lists and missing values as
explicit ``null``. In GeoJSON files, MapLibre drops null properties and
turns nested values into strings, so their properties stay flat scalars.

Bump ``SCHEMA_VERSION`` (and ``SCHEMA_VERSION`` in ``web/js/data.js``) on
any change a page already in use couldn't read (renamed or removed field,
changed meaning), or when the page starts relying on a new field (old
data would then read silently wrong: refuse it instead). Adding a file or
an optional field the page can ignore doesn't need a bump.
"""

from typing import Final, Literal, TypedDict

from septa_detours.export.geojson import FeatureCollection, Position
from septa_detours.gtfs.load import Feed
from septa_detours.model import Direction, NoticeKind, NoticeStatus, Turn

SCHEMA_VERSION: Final = 12

type Mode = Literal["metro", "trolley", "trackless", "bus", "rail"]
"""A route's mode, from GTFS ``route_type`` (see ``route_mode``)."""

type Timing = Literal["active", "upcoming", "ended", "unknown"]
"""Whether a detour is in effect at some moment. The page computes it
(``detourTiming`` in ``web/js/detours.js``); no file carries it."""

type Bounds = tuple[Position, Position]
"""``([west, south], [east, north])``, as MapLibre's ``fitBounds`` takes."""


class StepObject(TypedDict):
    """One turn of a detour's path, as the message says it (``model.Step``)."""

    turn: Turn
    street: str
    """As written in the message: ``"Washington"``, ``"S Penn Sq"``."""


class HoursObject(TypedDict):
    """When a detour runs each day (``model.DailyHours``)."""

    days: list[int]
    """Weekdays it starts on, Monday = 0, ascending."""
    start: str
    """Local time, ``"HH:MM"`` (24-hour)."""
    end: str
    """As ``start``; earlier than ``start`` = overnight (ends next day)."""


class RoutePointObject(TypedDict):
    """Where a placed detour starts (or rejoins): an OSM node near the route."""

    lon: float
    lat: float
    node_id: int


class DetourObject(TypedDict):
    """One detour, in route detail files and ``Status.unmatched``."""

    source_key: str
    route: str
    """A route ``key`` (``bus-21``) for matched detours; the alerts API's
    ``route_id`` (``bus_route_H``) in ``Status.unmatched``."""
    kind: NoticeKind
    """``"stop_closure"`` (a stop discontinued, the route unchanged) or
    ``"detour"`` (everything else, unclear included)."""
    status: NoticeStatus
    direction: Direction | None
    direction_id: int | None
    """From the matched shapes when they all agree, else ``None``."""
    location_start: str | None
    location_end: str | None
    start: str | None
    """ISO 8601 with the parsed UTC offset."""
    end: str | None
    reason: str | None
    message: str
    """The raw API text."""
    issues: list[str]
    """Parse issues, then match issues."""
    start_point: RoutePointObject | None
    rejoin_point: RoutePointObject | None
    """Where the detour gets back on its route, or ``None``."""
    rejoin_streets: list[str] | None
    """How to name the rejoin, streets as written in the message: two
    (``["Passyunk", "17th"]``: their crossing, "at Passyunk & 17th") or
    one (``["Francis St"]``: that street leads back, "via Francis St");
    ``None`` without a rejoin (``rejoin_point`` is then ``None`` too)."""
    skipped: list[Position] | None
    """The regular route it skips, start to rejoin, ``[lon, lat]`` in
    travel order (simplified at ``DETAIL_TOLERANCE_M``, rounded), or
    ``None`` when unknown."""
    path: list[Position] | None
    """Where the detour goes, start to rejoin, ``[lon, lat]`` in
    travel order (simplified and rounded as ``skipped``), or ``None``
    when unknown."""
    bypassed_stops: list[str] | None
    """``stop_id``s of its direction's stops along the skipped stretch,
    in ``DirectionEntry.stops`` order: within ``BYPASS_RADIUS_M`` of it
    and more than ``BYPASS_END_M`` from either end (``export/site.py``;
    a stop at the start or rejoin corner may still be served). ``None``
    when unknown: no skipped stretch, or its direction isn't listed."""
    hours: HoursObject | None
    """Daily hours within ``start``/``end``, or ``None``: all day."""
    route_steps: list[StepObject]
    """The message's path, in order: ``via`` the route street, then each
    turn; ``[]`` when the message gives none (stop closures, layovers,
    messages parse can't read)."""
    shape_ids: list[str]
    """The matched shapes, in match order; ``[]`` when unmatched."""


class StatusCounts(TypedDict):
    """Every detour in the snapshot: matched to a route, and placed."""

    total: int
    matched: int
    placed: int


class Status(TypedDict):
    """``status.json``: where the build came from, and totals."""

    schema_version: int
    generated_at: str
    """When the export ran, ISO 8601 UTC."""
    snapshot: str
    """The alerts snapshot's file name."""
    snapshot_fetched_at: str | None
    """From the snapshot's stamp name (UTC); ``None`` for a hand-named one."""
    gtfs: dict[Feed, str | None]
    """Each feed's ``feed_version`` from ``feed_info.txt`` (``v202611220``);
    ``None`` when a feed has no such file or value."""
    detours: StatusCounts
    unmatched: list[DetourObject]
    """Detours whose route isn't in GTFS, listed so none silently vanish."""
    timetables: dict[str, str | None]
    """Each service date timetables are published for (``"2026-12-16"``;
    yesterday, today and tomorrow in New York, in order) -> the bus feed
    ``feed_version`` its files come from, or ``None``: no timetable that
    date (no saved release covers it, or it couldn't be read), and no
    files. A date's release is the one in effect on it, so adjacent dates
    can differ around a changeover. A route with no trips that date has no
    file even when the date has a version."""


type StopTimeRow = tuple[
    str | None, int | None, int | None, int | None, int | None, int | None, int | None
]
"""One stop time, as GTFS ``stop_times.txt`` has it: ``[stop_id,
stop_sequence, arrival, departure, pickup_type, drop_off_type,
timepoint]``. ``arrival`` and ``departure`` are POSIX seconds (UTC),
converted with GTFS's rule (from noon minus 12 hours, New York time, on
the service date), so times past midnight and on clock-change days are
right; ``null`` when GTFS gives none or it can't be read. The three codes
are GTFS's: ``pickup_type`` 1 means no pickup (don't show a departure),
``drop_off_type`` 1 no drop-off; ``timepoint`` 1 exact, 0 approximate. An
empty code is written as GTFS defines it (0, 0, 1); an illegal one is
``null``, as is a ``stop_sequence`` that isn't a non-negative integer."""


class TimetableTrip(TypedDict):
    """One scheduled trip in a ``timetable/<key>/<date>.json`` file.

    A file lists its trips by first departure (trips without one last),
    then ``trip_id``; each trip's ``stop_times`` by ``stop_sequence``.
    """

    trip_id: str
    direction_id: int | None
    trip_headsign: str | None
    service_date: str
    """``YYYY-MM-DD``, the file's date."""
    feed_version: str
    """The release it comes from, as in ``Status.timetables``."""
    stop_times: list[StopTimeRow]


type DetourWindow = tuple[str | None, str | None, HoursObject | None]
"""A detour's overall ``(start, end)``, ISO 8601 as in ``DetourObject``
(``None`` when unknown), and its daily ``hours`` (``None``: all day).
JSON: a 3-item list."""


class RouteDetourCounts(TypedDict):
    """A route's matched detours, and how many of them are placed."""

    total: int
    placed: int
    windows: list[DetourWindow]
    """Every matched detour's window (placed or not), snapshot order, so
    the page can compute each one's ``Timing`` without the route file."""


class RouteEntry(TypedDict):
    """One row of ``routes.json`` (the sidebar's route list)."""

    key: str
    """``<feed>-<route_id>``: the only route ID the page uses."""
    feed: Feed
    route_id: str
    short_name: str
    """GTFS ``route_short_name``, or ``route_id`` when it has none."""
    long_name: str | None
    mode: Mode
    color: str | None
    """CSS ``#RRGGBB``; ``None`` when GTFS has none (the page picks one)."""
    text_color: str | None
    has_shapes: bool
    """``False`` for routes with no trips/shapes (substitution shuttles):
    listed greyed out, not drawn."""
    bounds: Bounds | None
    """``None`` exactly when ``has_shapes`` is ``False``."""
    detours: RouteDetourCounts


class StopObject(TypedDict):
    """One stop of a route direction (GTFS ``stops.txt``)."""

    stop_id: str
    """GTFS ``stop_id``; the bus feed's ``stop_code`` always equals it."""
    name: str | None
    lon: float
    lat: float
    wheelchair: bool | None
    """GTFS ``wheelchair_boarding``: ``True`` for 1 (accessible), ``False``
    for 2, ``None`` for 0 or empty (no information)."""


class DirectionEntry(TypedDict):
    """One direction of a route, from SEPTA's ``directions.txt``."""

    direction_id: int
    name: str | None
    """``"Northbound"``, ``"Inbound"``, ``"Loop"``...; ``None`` if missing."""
    destination: str | None
    stops: list[StopObject]
    """The stops some trip in this direction calls at, in SEPTA's
    ``route_stops.txt`` order (``route_stop_sort_order``, ties by
    ``stop_id``). SEPTA keeps one list per direction, so this is an
    order, not a path: don't draw lines between them. ``[]`` when no
    trip serves the direction."""


class RouteDetail(TypedDict):
    """``routes/<key>.json``: fetched when the page focuses a route."""

    schema_version: int
    key: str
    directions: list[DirectionEntry]
    shapes: FeatureCollection
    """The route's lines, each direction drawn once (``SHAPE_PROPERTIES``):
    pieces of its covering shapes, the same as ``network.geojson``'s at
    finer detail."""
    detours: list[DetourObject]
    """Every matched detour on the route, placed or not, snapshot order."""


NETWORK_PROPERTIES: Final = ("key", "direction_id", "mode", "color")
"""Feature properties in ``network.geojson`` (LineStrings: each
route-direction's pieces, so a street is drawn once per direction). The
rest of a route's fields come from ``routes.json`` by ``key``."""

START_PROPERTIES: Final = (
    "key",
    "source_key",
    "kind",
    "color",
    "start",
    "end",
    "hours_days",
    "hours_start",
    "hours_end",
)
"""Feature properties in ``starts.geojson`` (Points, one per placed
detour). ``kind`` and ``start``/``end`` as ``DetourObject``'s (ISO 8601 or null:
MapLibre drops nulls, but the page reads them from the parsed file).
``hours_*`` flatten ``HoursObject`` (GeoJSON properties stay scalars):
``hours_days`` is its weekday digits (``"01234"``), ``hours_start`` and
``hours_end`` its times; all three null without daily hours."""

SKIPPED_PROPERTIES: Final = START_PROPERTIES
"""Feature properties in ``skipped.geojson`` (LineStrings, one per detour
with a skipped stretch), as ``START_PROPERTIES``."""

PATH_PROPERTIES: Final = START_PROPERTIES
"""Feature properties in ``paths.geojson`` (LineStrings, one per detour
with a path), as ``START_PROPERTIES``."""

STOP_PROPERTIES: Final = ("feed", "stop_id", "name", "wheelchair", "routes")
"""Feature properties in ``stops.geojson`` (Points, one per stop some
route's trips serve: every stop in a ``DirectionEntry.stops``). ``feed``
and ``stop_id`` identify the stop (IDs are only unique within a feed);
``name`` and ``wheelchair`` as ``StopObject``'s (MapLibre drops their
nulls); ``routes`` the keys of the routes serving it, joined with commas
(``"bus-2,bus-17"``), in ``routes.json`` order."""

SHAPE_PROPERTIES: Final = ("shape_id", "direction_id", "trip_count", "color")
"""Feature properties of ``RouteDetail.shapes`` (LineStrings, one per
piece): the shape the piece comes from and its trips in that direction."""
