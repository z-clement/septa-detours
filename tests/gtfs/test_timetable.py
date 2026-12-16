"""Tests for ``gtfs.timetable`` over a small feed in ``tmp_path``.

Rows from the real v202611220 bus feed: route 124's trips 840861 (afternoon)
and 840895 (past midnight), route 90's 841852 (no pickup at a stop that
arrives and leaves at different times), route 310's 842841 (a loop: no
drop-off at its first stop, no pickup at its last). Weekday services 22
and 28 (the trips'), and 310 (from 2026-12-07, no trips here); Sunday
service 13 (no trips here); Thanksgiving removes 22 and 28 and adds 13.
Stop times are excerpts of each trip.
"""

from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.service import SERVICES_SCHEMA
from septa_detours.gtfs.timetable import TIMETABLE_SCHEMA, covered_days, load_timetable

FEED_INFO = (
    "feed_publisher_name,feed_publisher_url,feed_lang,"
    "feed_start_date,feed_end_date,feed_version\r\n"
    "SEPTA,https://septa.org/,en,20261122,20270220,v202611220\r\n"
)
CALENDAR = (
    "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
    "start_date,end_date\n"
    "13,0,0,0,0,0,0,1,20261122,20270220\n"
    "22,1,1,1,1,1,0,0,20261122,20270220\n"
    "28,1,1,1,1,1,0,0,20261122,20270220\n"
    "310,1,1,1,1,1,0,0,20261207,20270220\n"
)
CALENDAR_DATES = (
    "service_id,date,exception_type\n"
    + "13,20261126,1\n"
    + "22,20261126,2\n"
    + "28,20261126,2\n"
)
TRIPS_HEADER = (
    "route_id,service_id,trip_id,trip_headsign,trip_short_name,direction_id,"
    "block_id,shape_id,wheelchair_accessible,bikes_allowed\n"
)
TRIPS = (
    TRIPS_HEADER
    + "124,28,840861,Chesterbrook via King of Prussia,,0,6177,319702,1,1\n"
    + "124,28,840895,13th-Market,,1,6182,319699,1,1\n"
    + "90,28,841852,Norristown State Hospital,,0,6261,315614,1,1\n"
    + "310,22,842841,Horsham Loop,,0,8551,315680,1,1\n"
)
STOP_TIMES_HEADER = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence,stop_headsign,"
    "pickup_type,drop_off_type,shape_dist_traveled,timepoint\n"
)
STOP_TIMES = (
    STOP_TIMES_HEADER
    + "840861,15:05:00,15:05:00,1721,1,,0,0,,1\n"
    + "840861,15:09:05,15:09:05,17842,2,,0,0,0.5607,0\n"
    + "840861,16:28:00,16:28:00,1725,43,,0,0,43.1548,1\n"
    + "840895,23:50:00,23:50:00,1725,1,,0,0,,1\n"
    + "840895,23:59:46,23:59:46,26819,13,,0,0,6.4395,0\n"
    + "840895,24:00:36,24:00:36,14964,14,,0,0,6.9984,0\n"
    + "840895,24:52:00,24:52:00,1721,48,,0,0,44.6394,1\n"
    + "841852,07:00:03,07:00:03,26537,21,,0,0,5.3222,0\n"
    + "841852,07:00:52,07:01:00,26538,22,,1,0,5.564,0\n"
    + "842841,06:05:00,06:05:00,809,1,,0,1,,1\n"
    + "842841,06:05:36,06:05:36,27684,2,,0,0,0.3236,0\n"
    + "842841,06:24:53,06:24:53,31567,31,,0,0,11.4918,0\n"
    + "842841,06:26:00,06:26:00,809,32,,1,0,12.1377,1\n"
)
STOPS = (
    "stop_id,stop_code,stop_name,stop_lat,stop_lon,zone_id,stop_url,"
    "location_type,parent_station,wheelchair_boarding,level_id,platform_code\n"
    "809,809,Willow Grove Park Mall,40.142263,-75.122493,1,,0,,1,,\n"
    "1721,1721,13th St & Market St - MBFS,39.952672,-75.161283,1,,0,,1,,\n"
    "1725,1725,Morris Dr & Liberty Ridge Dr - MBFS,40.069408,-75.467624,1,,0,,1,,\n"
    "14964,14964,Swedesford Rd & South Warner - MBNS,40.081737,-75.40461,1,,0,,1,,\n"
    "17842,17842,JFK Blvd & 15th St,39.953652,-75.164763,1,,0,,1,,\n"
    "26537,26537,Sterigere St & Buttonwood St,40.129902,-75.349545,1,,0,,1,,\n"
    "26538,26538,Sterigere St & Stanbridge St,40.128562,-75.347298,1,,0,,1,,\n"
    "26819,26819,Swedesford Rd & Drummers Ln,40.080774,-75.411094,1,,0,,1,,\n"
    "27684,27684,Moreland Rd & Center Av - MBFS,40.143803,-75.120923,1,,0,,1,,\n"
    "31567,31567,Moreland Rd & Park Av,40.142801,-75.119672,1,,0,,1,,\n"
)
WEDNESDAY = date(2026, 12, 16)


def utc(*parts: int) -> int:
    return int(datetime(*parts, tzinfo=UTC).timestamp())


def write_feed(root: Path, **changes: str) -> Path:
    tables = {
        "feed_info": FEED_INFO,
        "calendar": CALENDAR,
        "calendar_dates": CALENDAR_DATES,
        "trips": TRIPS,
        "stop_times": STOP_TIMES,
        "stops": STOPS,
        **changes,
    }
    (root / "bus").mkdir(parents=True)
    for table, text in tables.items():
        (root / "bus" / f"{table}.txt").write_text(text)
    return root


def timetable(root: Path, day: date = WEDNESDAY) -> pl.DataFrame:
    _, services = covered_days("bus", [day], root)
    output = load_timetable("bus", day, services[day], root)
    assert output.schema == TIMETABLE_SCHEMA
    return output


# --- covered_days -----------------------------------------------------------------


def test_covered_days_need_the_feed_range_and_a_running_service(
    tmp_path: Path,
) -> None:
    root = write_feed(tmp_path)
    days = [
        date(2026, 11, 21),  # before feed_start_date
        date(2026, 11, 22),  # its first day, a Sunday
        date(2026, 11, 26),  # Thanksgiving: Sunday service
        WEDNESDAY,
        date(2026, 12, 19),  # a Saturday: no service in this excerpt
        date(2027, 2, 20),  # feed_end_date, a Saturday
        date(2027, 2, 22),  # a Monday past feed_end_date
    ]
    version, covered = covered_days("bus", days, root)
    assert version == "v202611220"
    assert {day: frame.rows() for day, frame in covered.items()} == {
        date(2026, 11, 22): [("bus", "13")],
        date(2026, 11, 26): [("bus", "13")],
        WEDNESDAY: [("bus", "22"), ("bus", "28"), ("bus", "310")],
    }
    assert all(frame.schema == SERVICES_SCHEMA for frame in covered.values())


def test_the_last_feed_day_counts(tmp_path: Path) -> None:
    root = write_feed(tmp_path)
    _, covered = covered_days("bus", [date(2027, 2, 19)], root)
    assert list(covered) == [date(2027, 2, 19)]


@pytest.mark.parametrize(
    "row",
    [
        "SEPTA,https://septa.org/,en,20261122,20270220,",
        "SEPTA,https://septa.org/,en,,20270220,v202611220",
        "SEPTA,https://septa.org/,en,20261122,2027-02-20,v202611220",
    ],
    ids=["no-version", "no-start", "bad-end"],
)
def test_feed_info_without_version_or_dates_raises(tmp_path: Path, row: str) -> None:
    header = FEED_INFO.splitlines()[0]
    root = write_feed(tmp_path, feed_info=f"{header}\n{row}\n")
    with pytest.raises(ValueError, match="lacks a version or its dates"):
        covered_days("bus", [WEDNESDAY], root)


def test_feed_info_with_two_rows_raises(tmp_path: Path) -> None:
    root = write_feed(tmp_path, feed_info=FEED_INFO + FEED_INFO.splitlines()[1] + "\n")
    with pytest.raises(ValueError, match="has 2 rows, not 1"):
        covered_days("bus", [WEDNESDAY], root)


def test_no_calendar_dates_raises(tmp_path: Path) -> None:
    root = write_feed(tmp_path)
    (root / "bus" / "calendar_dates.txt").unlink()
    with pytest.raises(FileNotFoundError):
        covered_days("bus", [WEDNESDAY], root)


# --- load_timetable ---------------------------------------------------------------


def test_a_weekday_in_route_then_first_departure_order(tmp_path: Path) -> None:
    root = write_feed(tmp_path)
    day = WEDNESDAY
    assert timetable(root).rows() == [
        ("124", day, "840861", 0, "Chesterbrook via King of Prussia", "1721", 1,
         utc(2026, 12, 16, 20, 5), utc(2026, 12, 16, 20, 5), 0, 0, 1, "bus"),
        ("124", day, "840861", 0, "Chesterbrook via King of Prussia", "17842", 2,
         utc(2026, 12, 16, 20, 9, 5), utc(2026, 12, 16, 20, 9, 5), 0, 0, 0, "bus"),
        ("124", day, "840861", 0, "Chesterbrook via King of Prussia", "1725", 43,
         utc(2026, 12, 16, 21, 28), utc(2026, 12, 16, 21, 28), 0, 0, 1, "bus"),
        ("124", day, "840895", 1, "13th-Market", "1725", 1,
         utc(2026, 12, 17, 4, 50), utc(2026, 12, 17, 4, 50), 0, 0, 1, "bus"),
        ("124", day, "840895", 1, "13th-Market", "26819", 13,
         utc(2026, 12, 17, 4, 59, 46), utc(2026, 12, 17, 4, 59, 46), 0, 0, 0, "bus"),
        # Past 24:00: the next calendar day, still Wednesday's service.
        ("124", day, "840895", 1, "13th-Market", "14964", 14,
         utc(2026, 12, 17, 5, 0, 36), utc(2026, 12, 17, 5, 0, 36), 0, 0, 0, "bus"),
        ("124", day, "840895", 1, "13th-Market", "1721", 48,
         utc(2026, 12, 17, 5, 52), utc(2026, 12, 17, 5, 52), 0, 0, 1, "bus"),
        ("310", day, "842841", 0, "Horsham Loop", "809", 1,
         utc(2026, 12, 16, 11, 5), utc(2026, 12, 16, 11, 5), 0, 1, 1, "bus"),
        ("310", day, "842841", 0, "Horsham Loop", "27684", 2,
         utc(2026, 12, 16, 11, 5, 36), utc(2026, 12, 16, 11, 5, 36), 0, 0, 0, "bus"),
        ("310", day, "842841", 0, "Horsham Loop", "31567", 31,
         utc(2026, 12, 16, 11, 24, 53), utc(2026, 12, 16, 11, 24, 53), 0, 0, 0, "bus"),
        ("310", day, "842841", 0, "Horsham Loop", "809", 32,
         utc(2026, 12, 16, 11, 26), utc(2026, 12, 16, 11, 26), 1, 0, 1, "bus"),
        ("90", day, "841852", 0, "Norristown State Hospital", "26537", 21,
         utc(2026, 12, 16, 12, 0, 3), utc(2026, 12, 16, 12, 0, 3), 0, 0, 0, "bus"),
        ("90", day, "841852", 0, "Norristown State Hospital", "26538", 22,
         utc(2026, 12, 16, 12, 0, 52), utc(2026, 12, 16, 12, 1), 1, 0, 0, "bus"),
    ]  # fmt: skip


def test_thanksgiving_drops_the_weekday_trips(tmp_path: Path) -> None:
    root = write_feed(tmp_path)
    assert timetable(root, date(2026, 11, 26)).is_empty()


def test_trips_are_ordered_by_first_departure_not_trip_id(tmp_path: Path) -> None:
    # 840895 leaves before 840861 here, so it comes first.
    rows = STOP_TIMES.replace("840895,23:50:00,23:50:00", "840895,05:00:00,05:00:00")
    root = write_feed(tmp_path, stop_times=rows)
    trips = timetable(root).filter(pl.col("route_id") == "124")["trip_id"]
    assert trips.unique(maintain_order=True).to_list() == ["840895", "840861"]


def test_empty_and_unreadable_values(tmp_path: Path) -> None:
    rows = (
        STOP_TIMES_HEADER
        # empty pickup and drop-off mean 0, empty timepoint 1 (GTFS)
        + "840861,15:05:00,15:05:00,1721,1,,,,,\n"
        # no times (a non-timepoint stop may have none); illegal codes
        + "840861,,,17842,2,,4,x,0.5607,2\n"
        # a time that isn't H:MM:SS; a negative and a text sequence
        + '840861,15:9:05,"",1725,-1,,0,0,43.1548,1\n'
        + "840895,23:50:00,23:50:00,1725,one,,0,0,,1\n"
    )
    root = write_feed(tmp_path, stop_times=rows)
    output = timetable(root).select(
        "trip_id", "stop_id", "stop_sequence", "arrival", "departure",
        "pickup_type", "drop_off_type", "timepoint",
    )  # fmt: skip
    first = utc(2026, 12, 16, 20, 5)
    assert output.rows() == [
        ("840861", "1721", 1, first, first, 0, 0, 1),
        ("840861", "17842", 2, None, None, None, None, None),
        ("840861", "1725", None, None, None, 0, 0, 1),
        ("840895", "1725", None, utc(2026, 12, 17, 4, 50), utc(2026, 12, 17, 4, 50),
         0, 0, 1),
    ]  # fmt: skip


def test_a_stop_time_of_an_unknown_trip_is_dropped(tmp_path: Path) -> None:
    rows = STOP_TIMES + "999999,08:00:00,08:00:00,1721,1,,0,0,,1\n"
    root = write_feed(tmp_path, stop_times=rows)
    assert "999999" not in timetable(root)["trip_id"].to_list()


def test_an_unknown_stop_raises(tmp_path: Path) -> None:
    rows = STOP_TIMES + "840861,16:30:00,16:30:00,99999,44,,0,0,,1\n"
    root = write_feed(tmp_path, stop_times=rows)
    with pytest.raises(ValueError, match=r"1 stops not in stops\.txt: 99999"):
        timetable(root)


def test_an_unknown_stop_of_a_trip_not_running_is_ignored(tmp_path: Path) -> None:
    # On a Sunday no trip in the excerpt runs.
    rows = STOP_TIMES + "840861,16:30:00,16:30:00,99999,44,,0,0,,1\n"
    root = write_feed(tmp_path, stop_times=rows)
    assert timetable(root, date(2026, 11, 29)).is_empty()


def test_a_repeated_trip_id_raises(tmp_path: Path) -> None:
    trips = TRIPS + "124,28,840861,13th-Market,,1,6177,319699,1,1\n"
    root = write_feed(tmp_path, trips=trips)
    with pytest.raises(ValueError, match=r"repeats trip_ids .*\['840861'\]"):
        timetable(root)


def test_a_missing_stop_times_column_raises(tmp_path: Path) -> None:
    rows = STOP_TIMES.replace(",timepoint\n", "\n", 1)
    root = write_feed(tmp_path, stop_times=rows)
    with pytest.raises(ValueError, match=r"stop_times\.txt is missing"):
        timetable(root)


def test_no_stop_times_file_raises(tmp_path: Path) -> None:
    root = write_feed(tmp_path)
    (root / "bus" / "stop_times.txt").unlink()
    with pytest.raises(FileNotFoundError, match=r"no stop_times\.txt"):
        timetable(root)
