"""Build and write the timetable files (``timetable/<key>/<date>.json``).

Each service date's timetable comes from the saved release in effect on
it (``gtfs.unpack.release_in_effect``), never a neighbouring one: around a
changeover, adjacent dates come from different releases. A date with no
release, or whose release doesn't cover it or can't be read, gets no files
and a ``None`` version in ``status.json``. Only the bus feed is published.
"""

import tempfile
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Final, NamedTuple

import polars as pl

from septa_detours.export.contract import StopTimeRow, TimetableTrip
from septa_detours.export.site import route_key
from septa_detours.export.write import (
    TIMETABLE_DIR,
    delete_stale_timetables,
    encode_json,
    write_timetables,
)
from septa_detours.gtfs.load import Feed
from septa_detours.gtfs.timetable import (
    TIMETABLE_TABLES,
    covered_days,
    load_timetable,
)
from septa_detours.gtfs.unpack import extract_tables, release_in_effect
from septa_detours.paths import RAW_GTFS_DIR, WEB_DATA_DIR

TIMETABLE_FEED: Final[Feed] = "bus"

# A release that can't be read leaves its dates without a timetable
# instead of failing the export (the detours still publish). A disk error
# while writing still fails it.
_RELEASE_ERRORS = (
    FileNotFoundError,
    ValueError,
    zipfile.BadZipFile,
    pl.exceptions.PolarsError,
)


class TimetableExport(NamedTuple):
    """What ``export_timetables`` did."""

    versions: dict[date, str | None]
    """Each date's ``feed_version``, ``None`` without a timetable."""
    written: list[Path]
    warnings: list[str]
    """One line per release that couldn't be read, naming it and why."""


def timetable_path(key: str, day: date) -> str:
    """A timetable file's path: ``timetable/bus-21/2026-12-16.json``."""
    return f"{TIMETABLE_DIR}/{key}/{day.isoformat()}.json"


def route_timetables(
    frame: pl.DataFrame, day: date, feed_version: str
) -> Iterator[tuple[str, list[TimetableTrip]]]:
    """Each route's trips in a ``load_timetable`` frame of ``day``, by key.

    Keeps the frame's order: routes, trips and stop times as sorted there.

    Raises:
        ValueError: A ``route_id`` can't be a key (``site.route_key``).
    """
    service_date = day.isoformat()
    for route in frame.partition_by("route_id", maintain_order=True):
        key = route_key(TIMETABLE_FEED, route["route_id"][0])
        trips: list[TimetableTrip] = []
        current: TimetableTrip | None = None
        for row in route.iter_rows(named=True):
            if current is None or current["trip_id"] != row["trip_id"]:
                current = {
                    "trip_id": row["trip_id"],
                    "direction_id": row["direction_id"],
                    "trip_headsign": row["trip_headsign"],
                    "service_date": service_date,
                    "feed_version": feed_version,
                    "stop_times": [],
                }
                trips.append(current)
            stop_time: StopTimeRow = (
                row["stop_id"],
                row["stop_sequence"],
                row["arrival"],
                row["departure"],
                row["pickup_type"],
                row["drop_off_type"],
                row["timepoint"],
            )
            current["stop_times"].append(stop_time)
        yield key, trips


def export_timetables(
    days: Sequence[date],
    raw_root: Path = RAW_GTFS_DIR,
    root: Path = WEB_DATA_DIR,
) -> TimetableExport:
    """Write the timetables of ``days`` under ``root``; delete any others.

    Each release is extracted to a temporary folder and read one date at a
    time. A release that fails (``_RELEASE_ERRORS``) adds a line to
    ``warnings`` and leaves its remaining dates ``None``.

    Raises:
        OSError: A file can't be written.
    """
    versions: dict[date, str | None] = dict.fromkeys(days)
    by_release: dict[Path, list[date]] = {}
    for day in days:
        release = release_in_effect(day, raw_root)
        if release is not None:
            by_release.setdefault(release, []).append(day)
    written: list[Path] = []
    warnings: list[str] = []
    for release, release_days in by_release.items():
        try:
            for day, version, paths in _export_release(release, release_days, root):
                versions[day] = version
                written.extend(paths)
        except _RELEASE_ERRORS as exc:
            warnings.append(f"timetables from {release.name}: {exc}")
    delete_stale_timetables(
        root, {path.relative_to(root).as_posix() for path in written}
    )
    return TimetableExport(versions, written, warnings)


def _export_release(
    release: Path, days: Sequence[date], root: Path
) -> Iterator[tuple[date, str, list[Path]]]:
    """Write each covered day's files; yield the day, version and paths."""
    with tempfile.TemporaryDirectory(prefix="timetable-") as tmp:
        tables = Path(tmp)
        extract_tables(release, [TIMETABLE_FEED], tables, TIMETABLE_TABLES)
        version, covered = covered_days(TIMETABLE_FEED, days, tables)
        for day, services in covered.items():
            frame = load_timetable(TIMETABLE_FEED, day, services, tables)
            files = _encoded(route_timetables(frame, day, version), day)
            yield day, version, write_timetables(files, root)


def _encoded(
    routes: Iterator[tuple[str, list[TimetableTrip]]], day: date
) -> Mapping[str, bytes]:
    """Each route's file, encoded as it's built so only bytes are held."""
    return {timetable_path(key, day): encode_json(trips) for key, trips in routes}
