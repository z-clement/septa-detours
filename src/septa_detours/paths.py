"""Where the pipeline's files live and how they're named (shared, not a stage).

One stage writes what another reads, so the locations and names they agree
on live here rather than in either stage. Every path is relative to the
repo root: run the commands from there.
"""

import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

RAW_ALERTS_DIR = Path("data/raw/alerts")
"""Alerts API snapshots (``snapshot_name``), saved by ``ingest``."""

RAW_GTFS_DIR = Path("data/raw/gtfs")
"""SEPTA's GTFS releases (``gtfs_release_name``), saved by ``ingest``."""

RAW_OSM_DIR = Path("data/raw/osm")
"""Geofabrik extracts (``extract_name``), saved by ``ingest``."""

GTFS_DIR = Path("data/gtfs")
"""The unpacked GTFS feeds: ``<feed>/<table>.txt``."""

PROCESSED_DIR = Path("data/processed")
"""``match``'s output (``detours_name``) and the street cache."""

STREET_CACHE = PROCESSED_DIR / "streets.parquet"
"""The streets of every extract, clipped to SEPTA's area (``streets/``)."""

WEB_DIR = Path("web")
"""The map page."""

WEB_DATA_DIR = WEB_DIR / "data"
"""The data contract ``export site`` writes for the page."""

GEOFABRIK_REGIONS = ("pennsylvania", "new-jersey", "delaware")
"""The Geofabrik extracts (US states) that SEPTA's routes touch: buses run
to Trenton and Claymont. ``ingest osm`` downloads them in this order,
biggest first, so a failure on the one that matters most shows up
first."""

# A snapshot's name is its fetch time in UTC: no colons (awkward in shells,
# illegal on Windows), and fixed width, so names sort in time order.
_SNAPSHOT_FORMAT = "%Y-%m-%dT%H%M%SZ.json"
_SNAPSHOT_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{6}Z\.json")
_DETOURS_PREFIX = "detours-"
_GTFS_DATE = re.compile(r"([0-9]{4})([0-9]{2})([0-9]{2})")
_GTFS_TAG = r"v([0-9]{8})([0-9]+)"
_GTFS_RELEASE_NAME = re.compile(rf"gtfs_public-{_GTFS_TAG}\.zip")


def snapshot_name(fetched_at: datetime) -> str:
    """An alerts snapshot's file name, e.g. ``2026-11-24T153000Z.json``.

    The time is converted to UTC (local time repeats an hour every
    November) and cut to the second: two fetches in the same second share a
    name.

    Raises:
        ValueError: ``fetched_at`` is naive; its zone would be a guess.
    """
    if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
        msg = f"fetched_at must be timezone-aware, got naive {fetched_at!r}"
        raise ValueError(msg)
    return fetched_at.astimezone(UTC).strftime(_SNAPSHOT_FORMAT)


def is_snapshot_name(name: str) -> bool:
    """Whether ``name`` has ``snapshot_name``'s form.

    ASCII digits only: other digits (Arabic-Indic, say) sort after them,
    so such a name would look newest. The digits aren't checked as a real
    date: ``ingest`` only writes real ones.
    """
    return _SNAPSHOT_NAME.fullmatch(name) is not None


def snapshot_time(name: str) -> datetime | None:
    """The UTC fetch time in a snapshot's name, or ``None`` if it has none.

    ``None`` for a hand-named snapshot (``mine.json``) or a stamp that isn't
    a real date (month 13).
    """
    if not is_snapshot_name(name):
        return None
    try:
        return datetime.strptime(name, _SNAPSHOT_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        return None


def detours_name(snapshot: str) -> str:
    """``match``'s output name for a snapshot: ``detours-<stem>.json``.

    Any snapshot name works, a hand-named one too (``mine.json`` gives
    ``detours-mine.json``).
    """
    return f"{_DETOURS_PREFIX}{Path(snapshot).stem}.json"


def is_detours_name(name: str) -> bool:
    """Whether ``name`` is ``detours_name`` of a stamped snapshot's name."""
    return name.startswith(_DETOURS_PREFIX) and is_snapshot_name(
        name.removeprefix(_DETOURS_PREFIX)
    )


def detours_snapshot(name: str) -> str:
    """The snapshot name a detours file's name says it came from.

    ``detours-<x>.json`` gives ``<x>.json``; a name without the prefix is
    returned as it is.
    """
    return name.removeprefix(_DETOURS_PREFIX)


def extract_name(region: str, stamp: str) -> str:
    """A Geofabrik extract's file name, e.g. ``delaware-261124.osm.pbf``.

    ``stamp`` is Geofabrik's ``YYMMDD`` for the day the data is from.
    """
    return f"{region}-{stamp}.osm.pbf"


def is_extract_name(name: str, region: str) -> bool:
    """Whether ``name`` is one of ``region``'s extracts.

    Exact: region ``"new"`` doesn't match ``new-jersey-261124.osm.pbf``.
    ``YYMMDD`` stamps sort in date order (within one century).
    """
    pattern = re.escape(region) + r"-[0-9]{6}\.osm\.pbf"
    return re.fullmatch(pattern, name) is not None


def gtfs_release_name(tag: str) -> str:
    """A SEPTA GTFS release's file name, e.g. ``gtfs_public-v202611220.zip``."""
    return f"gtfs_public-{tag}.zip"


def gtfs_date(text: str) -> date | None:
    """A GTFS ``YYYYMMDD`` date, or ``None`` if not 8 digits or not a real day.

    ASCII digits only, as in the tags: not other scripts' (Arabic-Indic, say).
    """
    match = _GTFS_DATE.fullmatch(text)
    if match is None:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def gtfs_release_tag(tag: str) -> tuple[date, int] | None:
    """A release tag's ``(service start date, revision)``, or ``None``.

    The tag must be exactly ``v<YYYYMMDD><n>`` with a real date
    (``gtfs_date``), e.g. ``v202611220`` gives 2026-11-22 and revision 0.
    """
    match = re.fullmatch(_GTFS_TAG, tag)
    if match is None:
        return None
    start = gtfs_date(match.group(1))
    if start is None:
        return None
    return start, int(match.group(2))


def gtfs_release_order(name: str) -> tuple[str, int] | None:
    """A release's ``(start date, revision)`` from its name, or ``None``.

    For sorting releases: the tag is ``v`` + the service start date
    (``YYYYMMDD``) + a revision, and revisions compare as numbers
    (``...10`` after ``...9``), so the names don't sort by themselves.
    """
    match = _GTFS_RELEASE_NAME.fullmatch(name)
    if match is None:
        return None
    return match.group(1), int(match.group(2))


def newest(directory: Path, is_name: Callable[[str], bool]) -> Path | None:
    """The entry in ``directory`` whose name passes ``is_name`` and sorts last.

    For names that sort in time order, like ``snapshot_name``'s. Only names
    are checked (not whether an entry is a file), so leftovers like
    ``*.tmp`` are ignored as long as ``is_name`` rejects them. ``None`` if
    ``directory`` doesn't exist or holds no such entry.
    """
    if not directory.is_dir():
        return None
    matching = [path for path in directory.iterdir() if is_name(path.name)]
    return max(matching, key=lambda path: path.name, default=None)
