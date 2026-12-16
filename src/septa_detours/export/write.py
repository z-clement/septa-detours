"""Write the data contract to ``web/data/`` (``export/contract.py``).

What goes in each file is decided in ``site.py`` and ``timetable.py``; this module only
decides where and how it's written: compact UTF-8 JSON, replaced
atomically. ``web/data/`` is pipeline output, gitignored.
"""

import json
import re
from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path

from septa_detours.export.site import is_route_key
from septa_detours.io import write_bytes_atomic
from septa_detours.paths import WEB_DATA_DIR

TIMETABLE_DIR = "timetable"
"""Holds ``<route key>/<YYYY-MM-DD>.json`` (``write_timetables``)."""

_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

SITE_FILES = frozenset(
    {
        "status.json",
        "routes.json",
        "network.geojson",
        "starts.geojson",
        "skipped.geojson",
        "paths.geojson",
        "stops.geojson",
    }
)
"""The contract's fixed files (``export/contract.py``); route details go in
``routes/<key>.json``."""


def write_site(files: Mapping[str, object], root: Path = WEB_DATA_DIR) -> list[Path]:
    """Write the data contract's files under ``root``, replacing old ones.

    Steps:

    1. Check every path: only ``SITE_FILES`` and ``routes/<key>.json``
       (so nothing can land outside ``root``). Nothing is written if any
       is wrong.
    2. Encode every file in memory (``encode_json``), so a NaN anywhere
       fails before any file changes.
    3. Write each atomically: route files, then the rest, ``status.json``
       last (the page reads it first, so it should describe a finished
       export). A failure part-way leaves some files new and some old:
       accepted (plain overwrite), and the next export fixes it.
    4. Delete stale files: ``routes/*.json`` with a route-file name
       that wasn't written now (a route gone from GTFS), and top-level
       ``*.json`` and ``*.geojson`` files not in ``SITE_FILES`` (from an
       older contract, which ``export deploy`` would otherwise publish).
       Other files and folders are left alone, so a wrong ``root`` can't
       lose much.

    Args:
        files: Relative path (``"routes/bus-21.json"``) -> JSON value.
        root: The page's data directory.

    Returns:
        The paths written, in writing order.

    Raises:
        ValueError: A path isn't part of the contract, or a value has NaN
            or Infinity.
        TypeError: A value ``json`` can't serialize.
        OSError: A file can't be written or deleted.
    """
    bad = sorted(name for name in files if not _is_site_file(name))
    if bad:
        raise ValueError(f"not data contract files: {bad}")
    encoded = {name: encode_json(value) for name, value in files.items()}
    order = sorted(
        encoded, key=lambda name: (name == "status.json", name in SITE_FILES)
    )
    written = []
    for name in order:
        path = root / name
        write_bytes_atomic(encoded[name], path)
        written.append(path)
    _delete_stale(root, encoded.keys())
    return written


def _delete_stale(root: Path, written: Collection[str]) -> None:
    """Delete ``write_site``'s stale files (its step 4).

    ``written`` holds the paths just written, relative to ``root``.
    """
    routes_dir = root / "routes"
    if routes_dir.is_dir():
        for path in routes_dir.iterdir():
            stale = f"routes/{path.name}" not in written
            if stale and path.is_file() and _is_route_file(path.name):
                path.unlink()
    if root.is_dir():
        for path in root.iterdir():
            data = path.name.endswith((".json", ".geojson"))
            if data and path.name not in SITE_FILES and path.is_file():
                path.unlink()


def write_timetables(
    files: Mapping[str, bytes], root: Path = WEB_DATA_DIR
) -> list[Path]:
    """Write encoded ``timetable/<key>/<YYYY-MM-DD>.json`` files under ``root``.

    The values are ``encode_json``'s: a day's files are encoded as they are
    built, so only their bytes are held. Each file is replaced atomically;
    nothing is deleted (``delete_stale_timetables``).

    Returns:
        The paths written, in ``files`` order.

    Raises:
        ValueError: A path isn't a timetable file's (nothing is written).
        OSError: A file can't be written.
    """
    bad = sorted(name for name in files if not is_timetable_file(name))
    if bad:
        raise ValueError(f"not timetable files: {bad}")
    written = []
    for name, content in files.items():
        path = root / name
        write_bytes_atomic(content, path)
        written.append(path)
    return written


def delete_stale_timetables(root: Path, written: Collection[str]) -> None:
    """Delete timetable files not in ``written``, then emptied route folders.

    ``written`` holds paths relative to ``root``, as ``write_timetables``
    takes them. Only names ``is_timetable_file`` accepts are deleted, so
    a wrong ``root`` can't lose much.
    """
    timetable_dir = root / TIMETABLE_DIR
    if not timetable_dir.is_dir():
        return
    for route_dir in timetable_dir.iterdir():
        if not (route_dir.is_dir() and is_route_key(route_dir.name)):
            continue
        for path in route_dir.iterdir():
            name = f"{TIMETABLE_DIR}/{route_dir.name}/{path.name}"
            if path.is_file() and is_timetable_file(name) and name not in written:
                path.unlink()
        if not any(route_dir.iterdir()):
            route_dir.rmdir()


def is_timetable_file(name: str) -> bool:
    """Whether ``name`` is ``timetable/<route key>/<YYYY-MM-DD>.json``."""
    parts = name.split("/")
    if len(parts) != 3 or parts[0] != TIMETABLE_DIR or not is_route_key(parts[1]):
        return False
    stem = parts[2].removesuffix(".json")
    if stem == parts[2] or _ISO_DATE.fullmatch(stem) is None:
        return False
    try:
        date.fromisoformat(stem)
    except ValueError:
        return False
    return True


def _is_site_file(name: str) -> bool:
    """Whether ``name`` is a contract file's path relative to the data dir."""
    if name in SITE_FILES:
        return True
    folder, _, file_name = name.partition("/")
    return folder == "routes" and _is_route_file(file_name)


def _is_route_file(name: str) -> bool:
    """Whether ``name`` is a route detail file's: ``<route key>.json``."""
    return name.endswith(".json") and is_route_key(name.removesuffix(".json"))


def encode_json(value: object) -> bytes:
    """Compact UTF-8 JSON plus a newline.

    - ``allow_nan=False``: NaN and Infinity aren't JSON, and the browser's
      ``JSON.parse`` would reject the whole file; better to fail here.
    - UTF-8 with ``ensure_ascii=False``: JSON between systems must be UTF-8
      (RFC 8259), and real characters (an en dash in a route name) stay
      readable instead of becoming backslash-u escapes.
    - Compact separators: the files are for the browser, so size beats
      readability (``python -m json.tool <file>`` to inspect one).

    Raises:
        ValueError: NaN or Infinity.
        TypeError: A value ``json`` can't serialize.
    """
    text = json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    return (text + "\n").encode("utf-8")
