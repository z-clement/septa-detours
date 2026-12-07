"""Tests for ``paths.py``: where the pipeline's files live and their names."""

from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from septa_detours.paths import (
    GEOFABRIK_REGIONS,
    GTFS_DIR,
    PROCESSED_DIR,
    RAW_ALERTS_DIR,
    RAW_GTFS_DIR,
    RAW_OSM_DIR,
    STREET_CACHE,
    WEB_DATA_DIR,
    WEB_DIR,
    detours_name,
    detours_snapshot,
    extract_name,
    gtfs_date,
    gtfs_release_name,
    gtfs_release_order,
    gtfs_release_tag,
    is_detours_name,
    is_extract_name,
    is_snapshot_name,
    newest,
    snapshot_name,
    snapshot_time,
)

PHILLY = ZoneInfo("America/New_York")
FETCHED_AT = datetime(2026, 11, 24, 15, 30, 0, tzinfo=UTC)


def test_layout() -> None:
    # The README, the hosted workflow and .gitignore name these paths too.
    layout = {
        "raw alerts": RAW_ALERTS_DIR,
        "raw gtfs": RAW_GTFS_DIR,
        "raw osm": RAW_OSM_DIR,
        "gtfs": GTFS_DIR,
        "processed": PROCESSED_DIR,
        "street cache": STREET_CACHE,
        "web": WEB_DIR,
        "web data": WEB_DATA_DIR,
    }
    assert layout == {
        "raw alerts": Path("data/raw/alerts"),
        "raw gtfs": Path("data/raw/gtfs"),
        "raw osm": Path("data/raw/osm"),
        "gtfs": Path("data/gtfs"),
        "processed": Path("data/processed"),
        "street cache": Path("data/processed/streets.parquet"),
        "web": Path("web"),
        "web data": Path("web/data"),
    }


def test_regions_biggest_first() -> None:
    assert GEOFABRIK_REGIONS == ("pennsylvania", "new-jersey", "delaware")


# --- snapshot names -------------------------------------------------------


def test_snapshot_name() -> None:
    assert snapshot_name(FETCHED_AT) == "2026-11-24T153000Z.json"


def test_snapshot_name_converts_to_utc() -> None:
    eastern_winter = timezone(timedelta(hours=-5))
    local = datetime(2026, 11, 24, 10, 30, 0, tzinfo=eastern_winter)
    assert snapshot_name(local) == "2026-11-24T153000Z.json"


def test_snapshot_name_drops_microseconds() -> None:
    fetched_at = FETCHED_AT.replace(microsecond=999_999)
    assert snapshot_name(fetched_at) == "2026-11-24T153000Z.json"


class NoOffset(tzinfo):
    """A zone that doesn't know its offset: Python counts such times as naive."""

    def utcoffset(self, dt):
        return None

    def dst(self, dt):
        return None

    def tzname(self, dt):
        return None


@pytest.mark.parametrize(
    "fetched_at",
    [
        datetime(2026, 11, 24, 15, 30, 0),  # noqa: DTZ001 - naive on purpose
        datetime(2026, 11, 24, 15, 30, 0, tzinfo=NoOffset()),
    ],
    ids=["no-tzinfo", "no-offset"],
)
def test_snapshot_name_rejects_naive_datetime(fetched_at: datetime) -> None:
    # astimezone would read either as local time: a guess.
    with pytest.raises(ValueError, match="timezone-aware"):
        snapshot_name(fetched_at)


def test_snapshot_names_sort_in_time_order() -> None:
    times = [
        datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        datetime(2026, 1, 2, 10, 0, 0, tzinfo=UTC),
        datetime(2026, 11, 2, 9, 0, 0, tzinfo=UTC),
        datetime(2026, 11, 20, 0, 0, 0, tzinfo=UTC),
    ]
    names = [snapshot_name(t) for t in reversed(times)]
    assert sorted(names) == [snapshot_name(t) for t in times]


def test_snapshot_names_tell_the_repeated_hour_apart() -> None:
    first = datetime(2026, 11, 1, 1, 30, tzinfo=PHILLY)  # clocks go back at 2am
    second = first.replace(fold=1)  # the same wall time, an hour later
    assert (snapshot_name(first), snapshot_name(second)) == (
        "2026-11-01T053000Z.json",
        "2026-11-01T063000Z.json",
    )


@pytest.mark.parametrize(
    "fetched_at",
    [
        datetime(2026, 11, 25, 12, 11, 23, tzinfo=UTC),
        datetime(2026, 7, 4, 8, 5, 9, tzinfo=PHILLY),  # summer, not UTC
    ],
)
def test_snapshot_name_round_trips(fetched_at: datetime) -> None:
    name = snapshot_name(fetched_at)
    assert is_snapshot_name(name)
    read_back = snapshot_time(name)
    assert read_back == fetched_at
    assert read_back is not None
    assert read_back.tzinfo is UTC


@pytest.mark.parametrize(
    "name",
    [
        "mine.json",
        "2026-11-25T121123Z",  # no .json
        "2026-11-25T121123Z.json.tmp",
        "2026-11-25T121123.json",  # no Z
        "2026-1-25T121123Z.json",  # strptime alone would accept this
        "\u0662\u0660\u0662\u0666-11-25T121123Z.json",  # Arabic-Indic, so would it
        "detours-2026-11-25T121123Z.json",
    ],
)
def test_not_snapshot_names(name: str) -> None:
    assert not is_snapshot_name(name)
    assert snapshot_time(name) is None


@pytest.mark.parametrize(
    "name",
    ["2026-13-25T121123Z.json", "2026-11-25T251123Z.json"],  # month 13, hour 25
)
def test_snapshot_name_form_without_a_real_time(name: str) -> None:
    assert is_snapshot_name(name)
    assert snapshot_time(name) is None


# --- detours names --------------------------------------------------------


def test_detours_name_round_trips() -> None:
    snapshot = snapshot_name(FETCHED_AT)
    name = detours_name(snapshot)
    assert name == "detours-2026-11-24T153000Z.json"
    assert is_detours_name(name)
    assert detours_snapshot(name) == snapshot


def test_detours_name_of_a_hand_named_snapshot() -> None:
    name = detours_name("mine.json")
    assert name == "detours-mine.json"
    assert not is_detours_name(name)  # not picked as "newest"
    assert detours_snapshot(name) == "mine.json"


@pytest.mark.parametrize(
    "name",
    [
        "2026-11-24T153000Z.json",  # a snapshot, not detours
        "detours-2026-11-24T153000Z.json.tmp",
        "detours-2026-11-24T153000Z.geojson",
        "xdetours-2026-11-24T153000Z.json",
        "streets.parquet",
    ],
)
def test_not_detours_names(name: str) -> None:
    assert not is_detours_name(name)


def test_detours_snapshot_keeps_a_name_without_the_prefix() -> None:
    assert detours_snapshot("mine.json") == "mine.json"


# --- extract and GTFS release names ---------------------------------------


@pytest.mark.parametrize("region", GEOFABRIK_REGIONS)
def test_extract_name_round_trips(region: str) -> None:
    name = extract_name(region, "261124")
    assert name == f"{region}-261124.osm.pbf"
    assert is_extract_name(name, region)


@pytest.mark.parametrize(
    ("name", "region"),
    [
        ("new-jersey-261124.osm.pbf", "new"),  # another region's
        ("delaware-latest.osm.pbf", "delaware"),  # Geofabrik's undated name
        ("delaware-261124.osm.pbf.tmp", "delaware"),
        ("delaware-2611240.osm.pbf", "delaware"),
        ("delaware-261124.osm.pbf", "dela.are"),  # region is literal, not a regex
    ],
)
def test_not_extract_names(name: str, region: str) -> None:
    assert not is_extract_name(name, region)


def test_gtfs_release_name_round_trips() -> None:
    name = gtfs_release_name("v202611220")
    assert name == "gtfs_public-v202611220.zip"
    assert gtfs_release_order(name) == ("20261122", 0)


def test_gtfs_release_revisions_compare_as_numbers() -> None:
    nine, ten = gtfs_release_name("v202611229"), gtfs_release_name("v2026112210")
    assert ten < nine  # as text, revision 10 sorts first
    assert (gtfs_release_order(nine), gtfs_release_order(ten)) == (
        ("20261122", 9),
        ("20261122", 10),
    )


@pytest.mark.parametrize(
    "name",
    [
        "gtfs_public.zip",
        "gtfs_public-v20261122.zip",  # no revision
        "gtfs_public-v202611220.zip.tmp",
        "gtfs_public-202611220.zip",  # no v
    ],
)
def test_not_gtfs_release_names(name: str) -> None:
    assert gtfs_release_order(name) is None


def test_gtfs_date_reads_yyyymmdd() -> None:
    assert (gtfs_date("20270220"), gtfs_date("20280229")) == (
        date(2027, 2, 20),
        date(2028, 2, 29),
    )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "2027022",  # 7 digits
        "202702201",  # 9 digits
        "2027-02-20",
        "20271320",  # month 13
        "20270229",  # not a leap year
        "20270000",
        "\u0662\u0660\u0662\u0667\u0660\u0662\u0662\u0660",  # Arabic-Indic digits
        " 20270220",
    ],
)
def test_gtfs_date_rejects_anything_else(text: str) -> None:
    assert gtfs_date(text) is None


def test_gtfs_release_tag_reads_start_and_revision() -> None:
    assert (gtfs_release_tag("v202611220"), gtfs_release_tag("v2026112210")) == (
        (date(2026, 11, 22), 0),
        (date(2026, 11, 22), 10),
    )


@pytest.mark.parametrize(
    "tag",
    [
        "v20261122",  # no revision
        "202611220",  # no v
        "V202611220",
        "v202613220",  # month 13
        "v20261122x",
        "v202611220 ",
        "gtfs_public-v202611220.zip",
        "v\u0662\u0660\u0662\u0666\u0661\u0661\u0662\u0662\u0660",
    ],
)
def test_gtfs_release_tag_rejects_anything_else(tag: str) -> None:
    assert gtfs_release_tag(tag) is None


# --- newest -----------------------------------------------------------------


def touch(directory: Path, *names: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        (directory / name).touch()


def test_newest_picks_the_last_matching_name(tmp_path: Path) -> None:
    touch(
        tmp_path,
        "2026-11-25T025344Z.json",
        "2026-11-27T160311Z.json",
        "2026-11-26T141550Z.json",
        "2027-01-01T000000Z.json.tmp",  # sorts last, but doesn't match
    )
    assert newest(tmp_path, is_snapshot_name) == tmp_path / "2026-11-27T160311Z.json"


def test_newest_checks_names_only(tmp_path: Path) -> None:
    touch(tmp_path, "2026-11-25T025344Z.json")
    (tmp_path / "2027-01-01T000000Z.json").mkdir()
    assert newest(tmp_path, is_snapshot_name) == tmp_path / "2027-01-01T000000Z.json"


def test_newest_none_without_a_match(tmp_path: Path) -> None:
    touch(tmp_path, "notes.txt")
    assert newest(tmp_path, is_snapshot_name) is None


def test_newest_none_without_the_directory(tmp_path: Path) -> None:
    assert newest(tmp_path / "missing", is_snapshot_name) is None
