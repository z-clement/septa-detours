"""Tests for ``gtfs.load.load_served_stops`` over small files in ``tmp_path``.

Rows are copied from the real feeds (release v202611220); each feed's
``stop_times.txt`` lists stops of several trips, some trips listed and
some not.
"""

from pathlib import Path

import polars as pl
import pytest

from septa_detours.gtfs.load import load_served_stops

TRIPS_HEADER = "route_id,service_id,trip_id,trip_headsign,direction_id,shape_id\n"
STOP_TIMES_HEADER = (
    "trip_id,arrival_time,departure_time,stop_id,stop_sequence,stop_headsign,"
    "pickup_type,drop_off_type,shape_dist_traveled,timepoint\n"
)
BUS_TRIPS = (
    TRIPS_HEADER + "124,28,840861,Chesterbrook via King of Prussia,0,319702\n"
    "124,28,840883,Chesterbrook via King of Prussia,0,319702\n"
    "129,28,841169,Bridgewater Industrial Park,1,315567\n"
    "90,28,841852,Norristown State Hospital,0,315614\n"
)
# 840883 repeats 840861's stops; 21131 is passed without stopping (1, 1);
# 26538 is drop-off only (1, 0); trip 842841 isn't in BUS_TRIPS.
BUS_STOP_TIMES = (
    STOP_TIMES_HEADER + "840861,15:05:00,15:05:00,1721,1,,0,0,,1\n"
    "840861,15:09:05,15:09:05,17842,2,,0,0,0.5607,0\n"
    "840883,04:15:00,04:15:00,1721,1,,0,0,,1\n"
    "840883,04:17:20,04:17:20,17842,2,,0,0,0.5607,0\n"
    "841169,06:11:53,06:11:53,21130,18,,0,0,7.2737,0\n"
    "841169,06:14:00,06:14:00,21131,20,,1,1,8.09,1\n"
    "841169,06:15:02,06:15:02,29633,21,,0,0,8.5877,0\n"
    "841852,07:00:52,07:01:00,26538,22,,1,0,5.564,0\n"
    "842841,06:26:00,06:26:00,809,32,,1,0,12.1377,1\n"
)
RAIL_TRIPS = TRIPS_HEADER + "CYN,SID189798,CYN1055_20261019_SID189798,Cynwyd,1,005001\n"
# Rail leaves pickup_type and drop_off_type empty: regular stops.
RAIL_STOP_TIMES = (
    STOP_TIMES_HEADER
    + "CYN1055_20261019_SID189798,06:44:00,06:44:00,90005,1,Cynwyd,,,,1\n"
    "CYN1055_20261019_SID189798,06:49:00,06:49:00,90004,2,Cynwyd,,,,1\n"
)

OUTPUT_SCHEMA = {
    "route_id": pl.String,
    "direction_id": pl.Int8,
    "stop_id": pl.String,
    "feed": pl.String,
}


def write_feed(root: Path, feed: str, trips: str, stop_times: str) -> None:
    (root / feed).mkdir(parents=True, exist_ok=True)
    (root / feed / "trips.txt").write_text(trips)
    (root / feed / "stop_times.txt").write_text(stop_times)


@pytest.fixture
def gtfs_root(tmp_path: Path) -> Path:
    write_feed(tmp_path, "bus", BUS_TRIPS, BUS_STOP_TIMES)
    write_feed(tmp_path, "rail", RAIL_TRIPS, RAIL_STOP_TIMES)
    return tmp_path


def test_each_served_triple_once_sorted(gtfs_root: Path):
    """Repeats collapse; pass-throughs and unknown trips drop; drop-off only stays."""
    expected = [
        ("124", 0, "1721", "bus"),
        ("124", 0, "17842", "bus"),
        ("129", 1, "21130", "bus"),
        ("129", 1, "29633", "bus"),
        ("90", 0, "26538", "bus"),
        ("CYN", 1, "90004", "rail"),
        ("CYN", 1, "90005", "rail"),
    ]
    assert expected == load_served_stops(root=gtfs_root).rows()


def test_output_schema(gtfs_root: Path):
    assert load_served_stops(root=gtfs_root).schema == OUTPUT_SCHEMA


def test_single_feed(gtfs_root: Path):
    output = load_served_stops(["rail"], root=gtfs_root)
    assert output["stop_id"].to_list() == ["90004", "90005"]


def test_quoted_empty_types_are_regular_stops(tmp_path: Path):
    """``""`` means "no value", the same as an unquoted empty field."""
    stop_times = (
        STOP_TIMES_HEADER
        + 'CYN1055_20261019_SID189798,06:44:00,06:44:00,90005,1,Cynwyd,"","",,1\n'
    )
    write_feed(tmp_path, "rail", RAIL_TRIPS, stop_times)
    output = load_served_stops(["rail"], root=tmp_path)
    assert output["stop_id"].to_list() == ["90005"]


def test_missing_stop_times_raises(tmp_path: Path):
    write_feed(tmp_path, "bus", BUS_TRIPS, BUS_STOP_TIMES)
    (tmp_path / "bus" / "stop_times.txt").unlink()
    with pytest.raises(FileNotFoundError):
        load_served_stops(["bus"], root=tmp_path)


def test_missing_column_raises(tmp_path: Path):
    stop_times = "trip_id,stop_id,pickup_type\n840861,1721,0\n"
    write_feed(tmp_path, "bus", BUS_TRIPS, stop_times)
    with pytest.raises(ValueError, match=r"bus feed's stop_times\.txt"):
        load_served_stops(["bus"], root=tmp_path)
