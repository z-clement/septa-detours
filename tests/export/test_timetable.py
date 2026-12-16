"""Tests for ``export.timetable``.

Release zips are built in ``tmp_path`` in SEPTA's layout from rows of the
real v202611220 bus feed: route 124's trips 840861 and 840895 (past
midnight) and route 90's 841852 (no pickup at its last stop here), all on
weekday service 28. ``v202612200`` is the same feed from 2026-12-20 with
one stop changed under the same trip and sequence, as SEPTA's next release
did to 163 stop times while keeping its trip IDs.
"""

import io
import json
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from septa_detours.export.timetable import (
    export_timetables,
    route_timetables,
    timetable_path,
)
from septa_detours.gtfs.timetable import TIMETABLE_SCHEMA

FEED_INFO = (
    "feed_publisher_name,feed_publisher_url,feed_lang,"
    "feed_start_date,feed_end_date,feed_version\r\n"
    "SEPTA,https://septa.org/,en,{start},{end},{version}\r\n"
)
CALENDAR = (
    "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
    "start_date,end_date\n"
    "28,1,1,1,1,1,0,0,{start},{end}\n"
)
CALENDAR_DATES = "service_id,date,exception_type\n"
TRIPS = (
    "route_id,service_id,trip_id,trip_headsign,trip_short_name,direction_id,"
    "block_id,shape_id,wheelchair_accessible,bikes_allowed\n"
    + "124,28,840861,Chesterbrook via King of Prussia,,0,6177,319702,1,1\n"
    + "124,28,840895,13th-Market,,1,6182,319699,1,1\n"
    + "90,28,841852,Norristown State Hospital,,0,6261,315614,1,1\n"
)
STOP_TIMES = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence,stop_headsign,"
    "pickup_type,drop_off_type,shape_dist_traveled,timepoint\n"
    + "840861,15:05:00,15:05:00,1721,1,,0,0,,1\n"
    + "840861,16:28:00,16:28:00,1725,43,,0,0,43.1548,1\n"
    + "840895,23:50:00,23:50:00,1725,1,,0,0,,1\n"
    + "840895,24:52:00,24:52:00,1721,48,,0,0,44.6394,1\n"
    + "841852,07:00:03,07:00:03,26537,21,,0,0,5.3222,0\n"
    + "841852,07:00:52,07:01:00,26538,22,,1,0,5.564,0\n"
)
STOPS = (
    "stop_id,stop_code,stop_name,stop_lat,stop_lon,zone_id,stop_url,"
    "location_type,parent_station,wheelchair_boarding,level_id,platform_code\n"
    "1721,1721,13th St & Market St - MBFS,39.952672,-75.161283,1,,0,,1,,\n"
    "1725,1725,Morris Dr & Liberty Ridge Dr - MBFS,40.069408,-75.467624,1,,0,,1,,\n"
    "17842,17842,JFK Blvd & 15th St,39.953652,-75.164763,1,,0,,1,,\n"
    "26537,26537,Sterigere St & Buttonwood St,40.129902,-75.349545,1,,0,,1,,\n"
    "26538,26538,Sterigere St & Stanbridge St,40.128562,-75.347298,1,,0,,1,,\n"
)
OLD = "v202611220"
NEW = "v202612200"


def utc(*parts: int) -> int:
    return int(datetime(*parts, tzinfo=UTC).timestamp())


def zip_bytes(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def save_release(raw: Path, version: str, start: str, end: str, **changes: str) -> Path:
    """Save ``gtfs_public-<version>.zip`` under ``raw``, as ``ingest gtfs`` does."""
    bus = {
        "feed_info.txt": FEED_INFO.format(start=start, end=end, version=version),
        "calendar.txt": CALENDAR.format(start=start, end=end),
        "calendar_dates.txt": CALENDAR_DATES,
        "trips.txt": TRIPS,
        "stop_times.txt": STOP_TIMES,
        "stops.txt": STOPS,
        "fare_media.txt": "fare_media_id,fare_media_name,fare_media_type\n",
        **{f"{table}.txt": text for table, text in changes.items()},
    }
    rail = {"feed_info.txt": FEED_INFO.format(start=start, end=end, version=version)}
    path = raw / f"gtfs_public-{version}.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    outer = {"google_bus.zip": bus, "google_rail.zip": rail}
    with zipfile.ZipFile(path, "w") as archive:
        for name, files in outer.items():
            archive.writestr(name, zip_bytes(files))
    return path


def save_old(raw: Path) -> Path:
    return save_release(raw, OLD, "20261122", "20270220")


def save_new(raw: Path) -> Path:
    changed = STOP_TIMES.replace(
        "840861,16:28:00,16:28:00,1725,43", "840861,16:28:00,16:28:00,17842,43"
    )
    return save_release(raw, NEW, "20261220", "20270320", stop_times=changed)


def files_under(root: Path) -> dict[str, Any]:
    return {
        path.relative_to(root).as_posix(): json.loads(path.read_text())
        for path in sorted(root.rglob("*.json"))
    }


# --- route_timetables -------------------------------------------------------------


def test_route_timetables_group_rows_into_trips_per_route() -> None:
    day = date(2026, 12, 16)
    rows = [
        ("124", day, "840861", 0, "Chesterbrook", "1721", 1, 100, 100, 0, 0, 1, "bus"),
        ("124", day, "840861", 0, "Chesterbrook", "1725", 43, 200, 260, 0, 0, 1, "bus"),
        ("124", day, "840895", None, None, None, None, None, None, None, 1, None, "bus"),  # noqa: E501
        ("90", day, "841852", 0, "Norristown", "26538", 22, 300, 308, 1, 0, 0, "bus"),
    ]  # fmt: skip
    frame = pl.DataFrame(rows, schema=TIMETABLE_SCHEMA, orient="row")
    assert list(route_timetables(frame, day, OLD)) == [
        (
            "bus-124",
            [
                {
                    "trip_id": "840861",
                    "direction_id": 0,
                    "trip_headsign": "Chesterbrook",
                    "service_date": "2026-12-16",
                    "feed_version": OLD,
                    "stop_times": [
                        ("1721", 1, 100, 100, 0, 0, 1),
                        ("1725", 43, 200, 260, 0, 0, 1),
                    ],
                },
                {
                    "trip_id": "840895",
                    "direction_id": None,
                    "trip_headsign": None,
                    "service_date": "2026-12-16",
                    "feed_version": OLD,
                    "stop_times": [(None, None, None, None, None, 1, None)],
                },
            ],
        ),
        (
            "bus-90",
            [
                {
                    "trip_id": "841852",
                    "direction_id": 0,
                    "trip_headsign": "Norristown",
                    "service_date": "2026-12-16",
                    "feed_version": OLD,
                    "stop_times": [("26538", 22, 300, 308, 1, 0, 0)],
                },
            ],
        ),
    ]


def test_route_timetables_of_an_empty_day() -> None:
    frame = pl.DataFrame(schema=TIMETABLE_SCHEMA)
    assert list(route_timetables(frame, date(2026, 12, 16), OLD)) == []


def test_route_timetables_reject_an_unsafe_route_id() -> None:
    day = date(2026, 12, 16)
    row = ("1/2", day, "1", 0, None, "1721", 1, 1, 1, 0, 0, 1, "bus")
    frame = pl.DataFrame([row], schema=TIMETABLE_SCHEMA, orient="row")
    with pytest.raises(ValueError, match="not safe to use as a key"):
        list(route_timetables(frame, day, OLD))


def test_timetable_path() -> None:
    assert (
        timetable_path("bus-L1", date(2027, 1, 2)) == "timetable/bus-L1/2027-01-02.json"
    )


# --- export_timetables ------------------------------------------------------------


def test_one_release_writes_each_route_and_date(tmp_path: Path) -> None:
    raw, root = tmp_path / "raw", tmp_path / "data"
    save_old(raw)
    days = (date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 17))
    result = export_timetables(days, raw, root)
    assert result.versions == dict.fromkeys(days, OLD)
    names = [path.relative_to(root).as_posix() for path in result.written]
    assert names == [
        f"timetable/{key}/{day.isoformat()}.json"
        for day in days
        for key in ("bus-124", "bus-90")
    ]
    trip = files_under(root)["timetable/bus-124/2026-12-16.json"][1]
    assert trip == {
        "trip_id": "840895",
        "direction_id": 1,
        "trip_headsign": "13th-Market",
        "service_date": "2026-12-16",
        "feed_version": OLD,
        "stop_times": [
            ["1725", 1, utc(2026, 12, 17, 4, 50), utc(2026, 12, 17, 4, 50), 0, 0, 1],
            ["1721", 48, utc(2026, 12, 17, 5, 52), utc(2026, 12, 17, 5, 52), 0, 0, 1],
        ],
    }


def test_a_changeover_takes_each_date_from_its_own_release(tmp_path: Path) -> None:
    raw, root = tmp_path / "raw", tmp_path / "data"
    save_old(raw)
    save_new(raw)
    # Friday, a Saturday with no service, Monday: new from 12-20.
    days = (date(2026, 12, 18), date(2026, 12, 19), date(2026, 12, 21))
    result = export_timetables(days, raw, root)
    assert result.versions == {
        date(2026, 12, 18): OLD,
        date(2026, 12, 19): None,
        date(2026, 12, 21): NEW,
    }
    files = files_under(root)
    assert sorted(files) == [
        "timetable/bus-124/2026-12-18.json",
        "timetable/bus-124/2026-12-21.json",
        "timetable/bus-90/2026-12-18.json",
        "timetable/bus-90/2026-12-21.json",
    ]

    def last_stop(name: str) -> tuple[str, list]:
        trip = files[name][0]
        return trip["feed_version"], trip["stop_times"][-1][:2]

    assert last_stop("timetable/bus-124/2026-12-18.json") == (OLD, ["1725", 43])
    assert last_stop("timetable/bus-124/2026-12-21.json") == (NEW, ["17842", 43])


def test_a_release_saved_ahead_of_its_start_is_not_used_early(tmp_path: Path) -> None:
    raw, root = tmp_path / "raw", tmp_path / "data"
    save_new(raw)
    result = export_timetables([date(2026, 12, 18)], raw, root)
    assert result.versions == {date(2026, 12, 18): None}
    assert files_under(root) == {}


def test_a_date_past_its_release_calendar_gets_none(tmp_path: Path) -> None:
    # The old release's service ends 12-19 and no newer one is saved: the
    # date is left empty, never filled from the old release.
    raw, root = tmp_path / "raw", tmp_path / "data"
    save_release(raw, OLD, "20261122", "20261219")
    result = export_timetables([date(2026, 12, 18), date(2026, 12, 21)], raw, root)
    assert result.versions == {date(2026, 12, 18): OLD, date(2026, 12, 21): None}


def test_an_unreadable_release_warns_and_its_dates_get_none(tmp_path: Path) -> None:
    raw, root = tmp_path / "raw", tmp_path / "data"
    save_old(raw)
    save_release(
        raw, NEW, "20261220", "20270320", stops=STOPS.replace("1725,", "9999,")
    )
    days = (date(2026, 12, 18), date(2026, 12, 21))
    result = export_timetables(days, raw, root)
    assert result.versions == {date(2026, 12, 18): OLD, date(2026, 12, 21): None}
    assert sorted(files_under(root)) == [
        "timetable/bus-124/2026-12-18.json",
        "timetable/bus-90/2026-12-18.json",
    ]
    assert result.warnings == [
        f"timetables from gtfs_public-{NEW}.zip: bus stop_times.txt "
        "names 1 stops not in stops.txt: 1725"
    ]


def test_a_corrupt_zip_warns(tmp_path: Path) -> None:
    raw, root = tmp_path / "raw", tmp_path / "data"
    raw.mkdir()
    (raw / f"gtfs_public-{OLD}.zip").write_bytes(b"<html>not a zip</html>")
    result = export_timetables([date(2026, 12, 18)], raw, root)
    assert result.versions == {date(2026, 12, 18): None}
    assert result.warnings == [
        f"timetables from gtfs_public-{OLD}.zip: File is not a zip file"
    ]


def test_old_dates_and_failed_dates_lose_their_files(tmp_path: Path) -> None:
    raw, root = tmp_path / "raw", tmp_path / "data"
    save_old(raw)
    export_timetables([date(2026, 12, 15), date(2026, 12, 16)], raw, root)
    (raw / f"gtfs_public-{OLD}.zip").write_bytes(b"broken")
    result = export_timetables([date(2026, 12, 16), date(2026, 12, 17)], raw, root)
    assert result.versions == {date(2026, 12, 16): None, date(2026, 12, 17): None}
    assert files_under(root) == {}
    assert not (root / "timetable" / "bus-124").exists()


def test_no_saved_release(tmp_path: Path) -> None:
    result = export_timetables(
        [date(2026, 12, 16)], tmp_path / "raw", tmp_path / "data"
    )
    assert result == ({date(2026, 12, 16): None}, [], [])
