"""Tests for ``gtfs.service.running_services``.

Rows from the real v202611220 bus feed: weekday services 940 (ends
2026-12-19), 10, 16 and 17 (no weekly days, dates only), Sunday services
13 and 943, and Thanksgiving (Thursday 2026-11-26), which removes 10 and
16 and adds 13 and 17. A rail row checks that feeds stay apart.
"""

from datetime import date

import polars as pl
import pytest

from septa_detours.gtfs.load import CALENDAR_DATES_SCHEMA, CALENDAR_SCHEMA
from septa_detours.gtfs.service import SERVICES_SCHEMA, running_services

CALENDAR_ROWS = [
    ("940", 1, 1, 1, 1, 1, 0, 0, "20261122", "20261219", "bus"),
    ("943", 0, 0, 0, 0, 0, 0, 1, "20261122", "20261219", "bus"),
    ("10", 1, 1, 1, 1, 1, 0, 0, "20261122", "20270220", "bus"),
    ("13", 0, 0, 0, 0, 0, 0, 1, "20261122", "20270220", "bus"),
    ("16", 1, 1, 1, 1, 1, 0, 0, "20261122", "20270220", "bus"),
    ("17", 0, 0, 0, 0, 0, 0, 0, "20261122", "20270220", "bus"),
    ("SID190146", 1, 1, 1, 1, 1, 0, 0, "20261122", "20261206", "rail"),
]
DATES_ROWS = [
    ("13", "20261126", 1, "bus"),
    ("17", "20261126", 1, "bus"),
    ("10", "20261126", 2, "bus"),
    ("16", "20261126", 2, "bus"),
    ("17", "20261127", 1, "bus"),
    ("10", "20261127", 2, "bus"),
]


def calendar(rows: list[tuple] = CALENDAR_ROWS) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=CALENDAR_SCHEMA, orient="row")


def calendar_dates(rows: list[tuple] = DATES_ROWS) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=CALENDAR_DATES_SCHEMA, orient="row")


def services(
    day: date, cal: pl.DataFrame | None = None, dates: pl.DataFrame | None = None
) -> list[tuple]:
    output = running_services(
        calendar() if cal is None else cal,
        calendar_dates() if dates is None else dates,
        day,
    )
    assert output.schema == SERVICES_SCHEMA
    return output.rows()


def test_an_ordinary_weekday() -> None:
    assert services(date(2026, 12, 2)) == [
        ("bus", "10"),
        ("bus", "16"),
        ("bus", "940"),
        ("rail", "SID190146"),
    ]


def test_a_sunday() -> None:
    assert services(date(2026, 11, 29)) == [("bus", "13"), ("bus", "943")]


def test_thanksgiving_removes_and_adds() -> None:
    assert services(date(2026, 11, 26)) == [
        ("bus", "13"),
        ("bus", "17"),
        ("bus", "940"),
        ("rail", "SID190146"),
    ]


def test_the_day_after_removes_one_only() -> None:
    assert services(date(2026, 11, 27)) == [
        ("bus", "16"),
        ("bus", "17"),
        ("bus", "940"),
        ("rail", "SID190146"),
    ]


def test_start_and_end_dates_count() -> None:
    # 943 starts on Sunday 11-22; 940's last weekday is Friday 12-18.
    assert ("bus", "940") in services(date(2026, 12, 18))
    assert ("bus", "943") in services(date(2026, 11, 22))
    assert ("bus", "940") not in services(date(2026, 12, 21))


def test_an_exception_outside_the_calendar_still_adds() -> None:
    dates = calendar_dates([("940", "20270102", 1, "bus")])
    assert services(date(2027, 1, 2), dates=dates) == [("bus", "940")]


def test_feeds_stay_apart() -> None:
    # The same service_id in the other feed isn't removed.
    cal = calendar(
        [*CALENDAR_ROWS, ("10", 1, 1, 1, 1, 1, 0, 0, "20261122", "20270220", "rail")]
    )
    assert ("rail", "10") in services(date(2026, 11, 26), cal=cal)


def test_no_service_at_all() -> None:
    assert services(date(2030, 1, 1)) == []


@pytest.mark.parametrize("bad", ["2026-11-22", "20261322", None])
def test_unreadable_calendar_date_raises(bad: str | None) -> None:
    cal = calendar([("940", 1, 1, 1, 1, 1, 0, 0, bad, "20261219", "bus")])
    with pytest.raises(ValueError, match="start_date"):
        services(date(2026, 12, 2), cal=cal)


def test_unreadable_exception_date_raises() -> None:
    dates = calendar_dates([("13", "2026112", 1, "bus")])
    with pytest.raises(ValueError, match=r"calendar_dates\.txt: date"):
        services(date(2026, 12, 2), dates=dates)


@pytest.mark.parametrize("flag", [2, None])
def test_weekday_flag_other_than_0_or_1_raises(flag: int | None) -> None:
    cal = calendar([("940", 1, 1, 1, 1, 1, 0, flag, "20261122", "20261219", "bus")])
    with pytest.raises(ValueError, match="sunday"):
        services(date(2026, 12, 2), cal=cal)


@pytest.mark.parametrize("kind", [0, 3, None])
def test_exception_type_other_than_1_or_2_raises(kind: int | None) -> None:
    dates = calendar_dates([("13", "20261126", kind, "bus")])
    with pytest.raises(ValueError, match="exception_type"):
        services(date(2026, 12, 2), dates=dates)


def test_added_and_removed_on_the_day_raises() -> None:
    dates = calendar_dates([("13", "20261126", 1, "bus"), ("13", "20261126", 2, "bus")])
    with pytest.raises(ValueError, match=r"adds and removes .*\('bus', '13'\)"):
        services(date(2026, 11, 26), dates=dates)


def test_added_and_removed_on_another_day_is_fine() -> None:
    dates = calendar_dates([("13", "20261126", 1, "bus"), ("13", "20261127", 2, "bus")])
    assert ("bus", "13") in services(date(2026, 11, 26), dates=dates)
