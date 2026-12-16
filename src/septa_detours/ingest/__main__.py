"""Fetch raw data and save it untouched under ``data/raw/``, or store a snapshot.

Usage (from the repo root)::

    uv run septa-detours ingest [alerts]          # an alerts snapshot
    uv run septa-detours ingest gtfs              # SEPTA's GTFS releases in effect
    uv run septa-detours ingest osm               # Geofabrik's OSM extracts
    uv run septa-detours ingest store <snapshot>  # hosted job only: pushes

What each reads and writes: ``docs/development.md``.

Output: ``wrote <path>`` on stdout for each file written (``osm``:
``wrote``/``have <path>``, ``have`` for an extract already saved;
``gtfs``: ``wrote``/``have <path> (<tag>, in effect from <date>)``, one
line per release, oldest first; ``store``:
``stored <name> on snapshots (<id>)`` or ``unchanged: ...``); progress
(``fetching ...``; for ``osm``, ``<region>: <MB> of <MB> MB, <rate> MB/s``
every 50 MB) and errors on stderr.

Exit codes:
    0: everything requested was written.
    1: a fetch failed (network, timeout, bad status, bad content); for
       ``osm``, the other regions are still fetched first. For ``store``,
       a git command failed (its stderr is printed) or the snapshot's name
       is wrong or clashes with a stored one.
    2: bad command-line arguments.
"""

import argparse
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx

from septa_detours.clock import septa_today, timetable_dates
from septa_detours.ingest.alerts import save_alerts_snapshot
from septa_detours.ingest.client import make_client
from septa_detours.ingest.gtfs import fetch_gtfs
from septa_detours.ingest.osm import extract_url, fetch_extract
from septa_detours.ingest.store import STORE_BRANCH, store_snapshot
from septa_detours.paths import GEOFABRIK_REGIONS

# Expected, explainable failures only (the network is unreliable). Anything
# else, e.g. OSError on a read-only disk, keeps its traceback. (pydantic's
# ValidationError is a ValueError.)
_FETCH_ERRORS = (httpx.HTTPError, ValueError)


def _build_parser() -> argparse.ArgumentParser:
    """Build the parser: optional ``source`` (default ``alerts``), ``snapshot``.

    ``snapshot`` belongs to ``store`` only; ``main`` checks that.
    """
    parser = argparse.ArgumentParser(
        prog="septa-detours ingest",
        description="Fetch raw source data and save it untouched to data/raw/.",
    )
    parser.add_argument(
        "source",
        nargs="?",
        choices=("alerts", "osm", "gtfs", "store"),
        default="alerts",
        help=(
            "alerts: one SEPTA alerts API snapshot (default); "
            "osm: Geofabrik OSM extracts for every region SEPTA serves; "
            "gtfs: SEPTA's GTFS releases in effect yesterday, today and tomorrow; "
            f"store: push a snapshot to the {STORE_BRANCH} branch if it changed "
            "(hosted job only)"
        ),
    )
    parser.add_argument(
        "snapshot",
        nargs="?",
        type=Path,
        help="store only: the snapshot file, e.g. data/raw/alerts/<stamp>.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one fetch from the command line.

    Args:
        argv: Arguments without the program name. ``None`` means
            ``sys.argv[1:]``, so tests can pass a list.

    Returns:
        Process exit code (see module docstring).
    """
    parser = _build_parser()
    args = parser.parse_args(argv)
    if (args.source == "store") != (args.snapshot is not None):
        parser.error("a snapshot file goes with store, and only with store")
    if args.source == "store":
        return _store(args.snapshot)
    if args.source == "osm":
        return _fetch_osm()
    if args.source == "gtfs":
        return _fetch_gtfs()
    return _fetch_alerts()


def _fetch_gtfs() -> int:
    """Save the GTFS releases in effect on the timetable dates; exit code 0 or 1."""
    token = os.environ.get("GITHUB_TOKEN") or None
    days = timetable_dates(septa_today())
    try:
        with make_client() as client:
            saved = fetch_gtfs(client, days, token=token)
    except _FETCH_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for release, path, downloaded in saved:
        verb = "wrote" if downloaded else "have"
        since = release.service_start.isoformat()
        print(f"{verb} {path} ({release.tag}, in effect from {since})")
    return 0


def _store(snapshot: Path) -> int:
    """Store one snapshot on the branch; exit code 0 or 1."""
    try:
        commit = store_snapshot(snapshot)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        command = " ".join(exc.cmd[3:])  # without "git -C <repo>"
        print(f"error: git {command} failed:\n{exc.stderr}", file=sys.stderr)
        return 1

    if commit is None:
        print(f"unchanged: nothing new in {snapshot.name}; nothing pushed")
    else:
        print(f"stored {snapshot.name} on {STORE_BRANCH} ({commit[:12]})")
    return 0


def _fetch_alerts() -> int:
    """Fetch one alerts snapshot; exit code 0 or 1."""
    try:
        with make_client() as client:
            path = save_alerts_snapshot(client)
    except _FETCH_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"wrote {path}")
    return 0


def _progress(region: str) -> Callable[[int, int | None], None]:
    """A ``fetch_extract`` reporter: one stderr line per step, with the speed."""
    start = time.monotonic()

    def report(done: int, total: int | None) -> None:
        seconds = max(time.monotonic() - start, 1e-9)
        of = "" if total is None else f" of {total / 1e6:.0f}"
        rate = done / 1e6 / seconds
        print(f"{region}: {done / 1e6:.0f}{of} MB, {rate:.1f} MB/s", file=sys.stderr)

    return report


def _fetch_osm() -> int:
    """Fetch every region's extract; keep going past a failed region.

    The regions are independent, so one failure (say Delaware) shouldn't
    throw away the others. Exit code 1 if any region failed.
    """
    failed: list[str] = []
    with make_client() as client:
        for region in GEOFABRIK_REGIONS:
            print(f"fetching {region} ({extract_url(region)})", file=sys.stderr)
            try:
                path, downloaded = fetch_extract(
                    client, region, report=_progress(region)
                )
            except _FETCH_ERRORS as exc:
                print(f"error: {region}: {exc}", file=sys.stderr)
                failed.append(region)
                continue
            print(f"{'wrote' if downloaded else 'have'} {path}")

    if failed:
        total = len(GEOFABRIK_REGIONS)
        msg = f"error: {len(failed)} of {total} regions failed: {', '.join(failed)}"
        print(msg, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
