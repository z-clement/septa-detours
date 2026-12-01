"""Write the data contract to ``web/data/`` (``export/contract.py``).

What goes in each file is decided in ``site.py``; this module only
decides where and how it's written: compact UTF-8 JSON, replaced
atomically. ``web/data/`` is pipeline output, gitignored.
"""

import json
from collections.abc import Mapping
from pathlib import Path

from septa_detours.export.site import is_route_key
from septa_detours.io import write_bytes_atomic
from septa_detours.paths import WEB_DATA_DIR

SITE_FILES = frozenset(
    {
        "status.json",
        "routes.json",
        "network.geojson",
        "starts.geojson",
        "skipped.geojson",
        "paths.geojson",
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
    2. Encode every file in memory (``_encode_json``), so a NaN anywhere
       fails before any file changes.
    3. Write each atomically: route files, then the rest, ``status.json``
       last (the page reads it first, so it should describe a finished
       export). A failure part-way leaves some files new and some old:
       accepted (plain overwrite, decided), and the next export fixes it.
    4. Delete stale route files: ``routes/*.json`` with a route-file name
       that wasn't written now (a route gone from GTFS). Other files are
       left alone.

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
    encoded = {name: _encode_json(value) for name, value in files.items()}
    order = sorted(
        encoded, key=lambda name: (name == "status.json", name in SITE_FILES)
    )
    written = []
    for name in order:
        path = root / name
        write_bytes_atomic(encoded[name], path)
        written.append(path)
    routes_dir = root / "routes"
    if routes_dir.is_dir():
        for path in routes_dir.iterdir():
            stale = f"routes/{path.name}" not in encoded
            if stale and path.is_file() and _is_route_file(path.name):
                path.unlink()
    return written


def _is_site_file(name: str) -> bool:
    """Whether ``name`` is a contract file's path relative to the data dir."""
    if name in SITE_FILES:
        return True
    folder, _, file_name = name.partition("/")
    return folder == "routes" and _is_route_file(file_name)


def _is_route_file(name: str) -> bool:
    """Whether ``name`` is a route detail file's: ``<route key>.json``."""
    return name.endswith(".json") and is_route_key(name.removesuffix(".json"))


def _encode_json(value: object) -> bytes:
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
