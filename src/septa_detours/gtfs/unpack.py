"""Unpack a saved SEPTA GTFS release into ``data/gtfs/`` (shared, not a stage).

``ingest gtfs`` saves SEPTA's release untouched as
``data/raw/gtfs/gtfs_public-<tag>.zip``: an outer zip holding
``google_bus.zip`` and ``google_rail.zip``, each a flat set of ``.txt``
tables. This extracts the tables ``gtfs/load.py`` reads
(``load.TABLE_SCHEMAS``) into ``data/gtfs/bus/`` and ``data/gtfs/rail/``;
the rest, the large ``stop_times.txt`` included, stays in the zip.

The zip comes from the internet, so only those exact names are written
(no paths, no hidden files), and the new tree replaces the old one only
once both feeds have been extracted. Where releases live and how
they're named: ``paths.py``.
"""

import io
import shutil
import tempfile
import zipfile
from datetime import date
from pathlib import Path

from septa_detours.gtfs.load import ALL_FEEDS, TABLE_SCHEMAS
from septa_detours.paths import GTFS_DIR, RAW_GTFS_DIR, gtfs_release_order

INGEST_COMMAND = "uv run septa-detours ingest gtfs"

_READ_TABLES = frozenset(f"{table}.txt" for table in TABLE_SCHEMAS)


def release_in_effect(day: date, raw_root: Path = RAW_GTFS_DIR) -> Path | None:
    """The saved release in effect on ``day``, or ``None``.

    As ``ingest.gtfs.pick_release`` chooses: of the releases whose start
    date (in the tag) is on or before ``day``, the newest ``(start date,
    revision)`` (``paths.gtfs_release_order``). A release saved ahead of
    its start is skipped. Other files (``*.zip.tmp`` leftovers, anything
    else) are ignored.
    """
    stamp = day.strftime("%Y%m%d")
    releases = []
    if raw_root.is_dir():
        for path in raw_root.iterdir():
            order = gtfs_release_order(path.name)
            if order is not None and order[0] <= stamp:
                releases.append((order, path))
    return max(releases)[1] if releases else None


def find_gtfs_zip(day: date, raw_root: Path = RAW_GTFS_DIR) -> Path:
    """``release_in_effect`` on ``day``, which must exist.

    Raises:
        FileNotFoundError: No saved release is in effect on ``day``; the
            message names the ingest command.
    """
    release = release_in_effect(day, raw_root)
    if release is None:
        msg = (
            f"no GTFS release in effect on {day.isoformat()} in {raw_root}; "
            f"fetch one with: {INGEST_COMMAND}"
        )
        raise FileNotFoundError(msg)
    return release


def unpack_gtfs(release_zip: Path, root: Path = GTFS_DIR) -> list[str]:
    """Replace ``root`` with the release's tables; return them as ``<feed>/<name>``.

    Each feed's ``google_<feed>.zip`` inside ``release_zip`` gives
    ``root/<feed>/<name>.txt``; feeds in ``ALL_FEEDS`` order, names sorted.
    Only the tables in ``load.TABLE_SCHEMAS`` are extracted; anything else
    in the inner zips is skipped. A feed missing some of them still
    unpacks (its loader raises ``FileNotFoundError`` later). The tree is
    built in a temporary directory beside ``root`` and swapped in at the
    end, so tables dropped from a release are dropped here too, and a
    failure leaves ``root`` as it was.

    Raises:
        ValueError: A feed's inner zip is missing or holds none of the
            tables read.
        zipfile.BadZipFile: ``release_zip`` (or an inner zip) isn't a zip.
        OSError: ``release_zip`` can't be read, or ``root`` can't be written.
    """
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{root.name}-new-", dir=root.parent))
    try:
        tables = _extract_feeds(release_zip, staging)
        _swap_in(staging, root)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return tables


def _extract_feeds(release_zip: Path, staging: Path) -> list[str]:
    """Extract every feed's read tables into ``staging/<feed>/``."""
    tables = []
    with zipfile.ZipFile(release_zip) as outer:
        inner_names = set(outer.namelist())
        for feed in ALL_FEEDS:
            inner_name = f"google_{feed}.zip"
            if inner_name not in inner_names:
                msg = f"{release_zip.name} has no {inner_name}"
                raise ValueError(msg)
            inner_bytes = io.BytesIO(outer.read(inner_name))
            with zipfile.ZipFile(inner_bytes) as inner:
                names = sorted(_READ_TABLES.intersection(inner.namelist()))
                if not names:
                    msg = (
                        f"{release_zip.name}: {inner_name} has none of the tables read"
                    )
                    raise ValueError(msg)
                feed_dir = staging / feed
                feed_dir.mkdir()
                for name in names:
                    with (
                        inner.open(name) as source,
                        (feed_dir / name).open("wb") as out,
                    ):
                        shutil.copyfileobj(source, out)
                tables.extend(f"{feed}/{name}" for name in names)
    return tables


def _swap_in(staging: Path, root: Path) -> None:
    """Put ``staging`` where ``root`` is; delete the old ``root``.

    Two renames (a directory can't replace a non-empty one in one step):
    ``root`` is briefly absent between them. If the second fails, the old
    tree is put back.
    """
    if not root.exists():
        staging.rename(root)
        return
    old = Path(tempfile.mkdtemp(prefix=f".{root.name}-old-", dir=root.parent))
    old.rmdir()  # only its unique name is wanted; rename needs it absent
    root.rename(old)
    try:
        staging.rename(root)
    except BaseException:
        old.rename(root)
        raise
    shutil.rmtree(old)
