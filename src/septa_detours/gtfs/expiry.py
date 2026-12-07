"""Warn when a GTFS feed is about to run out (shared, not a stage).

SEPTA's feeds say how long they're valid (``feed_info.txt``,
``feed_end_date``, ``YYYYMMDD``). The hosted job fetches the release in
effect itself, so a feed near or past its end means no newer release is
in effect yet: SEPTA hasn't published one, it starts later, or
``ingest`` doesn't recognize its tag. The job logs a warning for the
maintainer; riders see nothing. The check never fails the job: an old
feed still beats no map.
"""

from datetime import date

from septa_detours.paths import gtfs_date

WARN_WITHIN_DAYS = 14
"""Warn this many days before ``feed_end_date`` (inclusive) and after it."""


def end_date_warning(
    feed: str,
    feed_end_date: str | None,
    today: date,
    within_days: int = WARN_WITHIN_DAYS,
) -> str | None:
    """A warning line if ``feed``'s GTFS ends within ``within_days``, else None.

    ``feed_end_date`` is the last day of service (GTFS: inclusive), so on
    that day the feed "ends today" and the day after it "ended 1 day ago".
    Exactly ``within_days`` left still warns. A missing or unreadable date
    also gives a warning rather than an error: it's worth a look, and
    this check must never stop the job.
    """
    end = None if feed_end_date is None else gtfs_date(feed_end_date)
    if end is None:
        return f"{feed} GTFS: can't read feed_end_date {feed_end_date!r}"
    days_left = (end - today).days
    if days_left > within_days:
        return None
    if days_left > 0:
        when = f"ends {end.isoformat()}, in {_days(days_left)}"
    elif days_left == 0:
        when = f"ends {end.isoformat()}, today"
    else:
        when = f"ended {end.isoformat()}, {_days(-days_left)} ago"
    return f"{feed} GTFS {when}: no newer release in effect"


def _days(count: int) -> str:
    return f"{count} day" if count == 1 else f"{count} days"
