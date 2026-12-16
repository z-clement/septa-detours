"""Export data for the web map: the whole site, or the copy to publish.

Usage (from the repo root)::

    uv run septa-detours export site [detours.json]
    uv run septa-detours export deploy <out>

What each reads and writes: ``docs/development.md``.

Output: one ``wrote ...`` summary line on stdout. ``site`` also prints a
``::warning::<message>`` line on stderr for each saved GTFS release whose
timetables can't be read (GitHub Actions shows these as annotations).

Exit codes:
    0: files written (a release with unreadable timetables still exits
       0: its dates have none, and the detours are published).
    1: nothing written: a missing file (GTFS, detours, the page's data), a
       ``deploy`` folder that isn't empty, or data that can't be exported
       (invalid detours, or detours that disagree with GTFS). ``error: ...``
       on stderr.
    2: bad command-line arguments.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from septa_detours.clock import SEPTA_ZONE, timetable_dates
from septa_detours.export.deploy import build_site
from septa_detours.export.site import (
    direction_stops,
    lines_bounds,
    network_collection,
    paths_collection,
    route_catalog,
    route_detail,
    route_directions,
    route_key,
    route_shapes,
    skipped_collection,
    starts_collection,
    status,
    stops_collection,
)
from septa_detours.export.timetable import export_timetables
from septa_detours.export.write import write_site
from septa_detours.gtfs.load import (
    ALL_FEEDS,
    Feed,
    load_directions,
    load_feed_info,
    load_route_stops,
    load_routes,
    load_served_stops,
    load_shapes,
    load_stops,
    load_trips,
)
from septa_detours.gtfs.shapes import shape_coordinates
from septa_detours.model import Detour, read_detours
from septa_detours.paths import (
    PROCESSED_DIR,
    RAW_GTFS_DIR,
    WEB_DATA_DIR,
    WEB_DIR,
    detours_snapshot,
    is_detours_name,
    newest,
)

MATCH_COMMAND = "uv run septa-detours match"

GITHUB_WARNING = "::warning::"


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser: a ``site`` or ``deploy`` command."""
    parser = argparse.ArgumentParser(
        prog="septa-detours export",
        description="Write data for the web map to web/data/.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    site = commands.add_parser("site", help="Write every file the map page reads.")
    site.add_argument(
        "detours_file",
        nargs="?",
        type=Path,
        help="match output to read (default: the newest in data/processed/).",
    )

    deploy = commands.add_parser(
        "deploy", help="Copy web/ to a new folder as it's published."
    )
    deploy.add_argument("out", type=Path, help="Folder to write (new or empty).")
    deploy.add_argument(
        "--web", type=Path, default=WEB_DIR, help="Page to copy (default: web)."
    )

    return parser


def find_latest_detours(root: Path = PROCESSED_DIR) -> Path:
    """The newest ``match`` output in ``root``, by the snapshot time in its name.

    Other files (leftovers, the street cache, the output of a hand-named
    snapshot such as ``detours-mine.json``) are ignored; pass those
    explicitly.

    Raises:
        FileNotFoundError: ``root`` doesn't exist or holds no detours
            file; the message names the match command.
    """
    detours_file = newest(root, is_detours_name)
    if detours_file is None:
        msg = f"no detours file in {root}; make one with: {MATCH_COMMAND}"
        raise FileNotFoundError(msg)
    return detours_file


def export_site(
    detours_file: Path,
    root: Path = WEB_DATA_DIR,
    now: datetime | None = None,
    raw_gtfs: Path = RAW_GTFS_DIR,
) -> str:
    """Write the whole data contract for a detours file; return a summary.

    Reads the detours first (a bad file fails before ~1 s of GTFS
    loading), then both feeds. Every catalog route gets a detail file,
    even with no shapes or detours, so the page never asks for a missing
    one. A feed without ``feed_info.txt`` gets a ``null`` version.
    Timetables (``timetable.export_timetables``) come from the saved
    releases, for the ``clock.timetable_dates`` around ``now``'s date in
    New York, and are written before the rest, so ``status.json``, written
    last, describes them.

    Args:
        detours_file: A ``match`` output.
        root: Where the page's data goes.
        now: The export time (``generated_at``); default: the current
            time.
        raw_gtfs: Where ``ingest gtfs`` saves releases.

    Raises:
        FileNotFoundError: ``detours_file`` or a required GTFS file is
            missing.
        ValueError: ``detours_file`` isn't a valid detours list, or the
            detours and GTFS disagree (see the ``export/site.py`` builders).
    """
    detours = read_detours(detours_file.read_bytes())
    now = now or datetime.now(UTC)
    stops = direction_stops(load_route_stops(), load_served_stops(), load_stops())
    coordinates = shape_coordinates(load_shapes())
    shapes = route_shapes(load_trips(), coordinates)
    bounds = {
        key: lines_bounds(shape.line for shape in route)
        for key, route in shapes.items()
    }
    catalog = route_catalog(load_routes(), bounds, detours)
    directions = route_directions(load_directions(), shapes, stops)

    by_route: dict[str, list[Detour]] = {}
    for detour in detours:
        if detour.match is not None:
            key = route_key(detour.match.feed, detour.match.route_id)
            by_route.setdefault(key, []).append(detour)

    snapshot = _snapshot_name(detours, detours_file)
    starts = starts_collection(catalog, detours)
    skipped = skipped_collection(catalog, detours, shapes)
    files: dict[str, object] = {
        "routes.json": catalog,
        "network.geojson": network_collection(catalog, shapes),
        "starts.geojson": starts,
        "skipped.geojson": skipped,
        "paths.geojson": paths_collection(catalog, detours),
        "stops.geojson": stops_collection(catalog, stops),
    }
    for entry in catalog:
        key = entry["key"]
        files[f"routes/{key}.json"] = route_detail(
            entry, directions.get(key, []), shapes.get(key, []), by_route.get(key, [])
        )
    days = timetable_dates(now.astimezone(SEPTA_ZONE).date())
    timetables = export_timetables(days, raw_gtfs, root)
    for warning in timetables.warnings:
        print(f"{GITHUB_WARNING}{warning}", file=sys.stderr)
    files["status.json"] = status(
        detours, snapshot, _feed_versions(), now, timetables.versions
    )
    written = write_site(files, root)

    size_mb = sum(path.stat().st_size for path in written) / 1_000_000
    timetable_mb = sum(path.stat().st_size for path in timetables.written) / 1e6
    dated = sum(version is not None for version in timetables.versions.values())
    return (
        f"wrote {len(written)} files to {root} ({size_mb:.1f} MB: "
        f"{len(catalog)} routes ({len(shapes)} with shapes), "
        f"{len(starts['features'])} start points from {len(detours)} detours "
        f"in {detours_file.name}), and {len(timetables.written)} timetable files "
        f"({timetable_mb:.1f} MB) for {dated} of {len(days)} dates"
    )


def _snapshot_name(detours: Sequence[Detour], detours_file: Path) -> str:
    """The alerts snapshot the detours came from, e.g. ``2026-11-25T121123Z.json``.

    Taken from the detours themselves (each notice records its snapshot),
    not from the detours file's name. With no detours to ask, from the
    file's name (``paths.detours_snapshot``).

    Raises:
        ValueError: The detours come from more than one snapshot.
    """
    names = sorted({detour.notice.source.snapshot for detour in detours})
    if len(names) > 1:
        raise ValueError(f"detours from more than one snapshot: {names}")
    if names:
        return names[0]
    return detours_snapshot(detours_file.name)


def _feed_versions() -> dict[Feed, str | None]:
    """Each feed's ``feed_version``; ``None`` without ``feed_info.txt``."""
    versions: dict[Feed, str | None] = {}
    for feed in ALL_FEEDS:
        try:
            rows = load_feed_info([feed])["feed_version"].to_list()
        except FileNotFoundError:
            rows = []
        versions[feed] = rows[0] if rows else None
    return versions


def main(argv: Sequence[str] | None = None) -> int:
    """Run the export from the command line.

    Args:
        argv: Arguments without the program name. ``None`` means
            ``sys.argv[1:]`` (argparse's default), so tests can pass a list.

    Returns:
        Process exit code (see module docstring). Argument errors don't
        return: argparse raises ``SystemExit(2)`` itself.
    """
    args = _build_parser().parse_args(argv)

    try:
        if args.command == "site":
            summary = export_site(args.detours_file or find_latest_detours())
        else:
            version = build_site(args.web, args.out)
            count = sum(1 for path in args.out.rglob("*") if path.is_file())
            summary = f"wrote {count} files to {args.out} (code version {version})"
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        # Expected, explainable failures only. Anything else is a bug and
        # should surface with its full traceback.
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
