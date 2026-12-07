"""Download OpenStreetMap extracts from Geofabrik and save them untouched.

Source: Geofabrik's daily state extracts (``.osm.pbf``), one per US state.
SEPTA's service area crosses three: Pennsylvania (almost everything), New
Jersey (bus stops reach Trenton Transit Center) and Delaware (bus stops
reach Claymont Transit Center). Together about 540 MB.

Why Geofabrik, not the Overpass API: Overpass's public server refused even
small test queries ("at capacity") and asks automated or bulk users to run
their own instance; Geofabrik's download server is built for bulk files.

Like all of ingest: fetch only, saving the bytes exactly as received
under ``data/raw/osm/``. Reading the ``.pbf`` (with pyosmium) is
``streets/``'s job.

Every extract has a published ``.md5`` file in ``md5sum`` format, used to
reject truncated or corrupted downloads before they replace a good file.
"""

import hashlib
import re
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path

import httpx

from septa_detours.io import write_chunks_atomic
from septa_detours.paths import RAW_OSM_DIR, extract_name

GEOFABRIK_US_URL = "https://download.geofabrik.de/north-america/us"

# Lowercase words joined by single hyphens, like Geofabrik's own names.
_REGION_PATTERN = re.compile(r"[a-z]+(?:-[a-z]+)*")

# md5sum text-mode output: 32 lowercase hex digits, two spaces, file name,
# optional final newline. Groups: digest, name. The name excludes "\r" too,
# so a CRLF file is reported as malformed, not as naming "<name>\r".
_MD5_LINE_PATTERN = re.compile(r"([0-9a-f]{32})  ([^\r\n]+)\n?")


def extract_url(region: str) -> str:
    """Return Geofabrik's "latest" download URL for a US state extract.

    ``extract_url("delaware")`` gives
    ``https://download.geofabrik.de/north-america/us/delaware-latest.osm.pbf``.
    That link redirects to a dated file (``.../delaware/delaware-261124.osm.pbf``);
    following the redirect is the fetcher's job.

    Pure: builds a string, touches no network.

    ``region`` becomes a URL path segment, so it must be lowercase words
    joined by single hyphens. Anything else is rejected rather than cleaned
    up: ``"../x"`` or ``"us/pennsylvania"`` would point at a different file.
    It is not limited to ``paths.GEOFABRIK_REGIONS``.

    Args:
        region: Geofabrik's name for the state, e.g. ``"new-jersey"``.

    Raises:
        ValueError: If ``region`` isn't lowercase hyphenated words.
    """
    _check_region(region)
    return f"{GEOFABRIK_US_URL}/{region}-latest.osm.pbf"


def dated_extract_name(region: str, final_url: str) -> str:
    """Return the dated file name a "latest" download redirected to.

    ``dated_extract_name("delaware",
    "https://download.geofabrik.de/north-america/us/delaware/delaware-261124.osm.pbf")``
    gives ``"delaware-261124.osm.pbf"``. Saving under this name records
    which day's data the file holds (Geofabrik's date, ``YYMMDD``), not when
    we fetched it.

    Pure: inspects a string, touches no network.

    Strict on purpose: the *whole* URL must be
    ``<GEOFABRIK_US_URL>/<region>/<region>-<YYMMDD>.osm.pbf``. If the redirect
    lands anywhere else (another host or folder, another region, a query
    string, or no redirect at all, so the name is still ``-latest``), that's
    a change on Geofabrik's side and it raises instead of guessing. The date
    must be a real calendar date (``261340`` is rejected); ``%y`` reads
    ``26`` as 2026.

    Args:
        region: The region that was requested, e.g. ``"new-jersey"``.
        final_url: The URL after following redirects, as a string
            (``str(response.url)``).

    Raises:
        ValueError: If ``region`` is invalid, the URL isn't the expected
            dated-file URL for it, or the date doesn't exist.
    """
    _check_region(region)
    pattern = (
        re.escape(f"{GEOFABRIK_US_URL}/{region}/{region}-")
        + r"([0-9]{6})"
        + re.escape(".osm.pbf")
    )
    match = re.fullmatch(pattern, final_url)
    if match is None:
        msg = (
            f"{region!r} download did not redirect to a dated extract: "
            f"got {final_url!r}"
        )
        raise ValueError(msg)

    stamp = match.group(1)
    try:
        # Only the calendar date is checked; no time or zone is involved.
        datetime.strptime(stamp, "%y%m%d")  # noqa: DTZ007
    except ValueError:
        msg = f"{region!r} extract has an impossible date {stamp!r} in {final_url!r}"
        raise ValueError(msg) from None
    return extract_name(region, stamp)


def _check_region(region: str) -> None:
    """Raise ``ValueError`` unless ``region`` is lowercase hyphenated words."""
    if not _REGION_PATTERN.fullmatch(region):
        msg = f"invalid Geofabrik region {region!r}: expected e.g. 'new-jersey'"
        raise ValueError(msg)


def parse_md5_file(content: bytes, expected_name: str) -> str:
    r"""Return the MD5 hex digest from a Geofabrik ``.md5`` file.

    The file is one ``md5sum`` line, e.g.
    ``b"1ae124a257f93a0854f9efedfe7dd389  delaware-261124.osm.pbf\n"``.

    Strict on purpose: only that exact shape is accepted (the final newline
    is optional). Uppercase hex, the ``md5sum -b`` marker (``*name``), extra
    lines, or non-ASCII bytes all raise: a changed format should be noticed,
    not half-understood.

    The name in the file must equal ``expected_name``. Geofabrik's
    ``-latest`` and dated ``.md5`` files name different files, so a mismatch
    means the checksum belongs to some other download.

    Args:
        content: The raw ``.md5`` response body.
        expected_name: The file name the checksum must be for, e.g.
            ``"delaware-261124.osm.pbf"``.

    Returns:
        The 32-character lowercase hex digest.

    Raises:
        ValueError: If the content isn't one well-formed line, or names a
            different file.
    """
    try:
        text = content.decode("ascii")
    except UnicodeDecodeError:
        msg = f"MD5 file for {expected_name!r} is not ASCII: {content[:80]!r}"
        raise ValueError(msg) from None

    match = _MD5_LINE_PATTERN.fullmatch(text)
    if match is None:
        msg = f"MD5 file for {expected_name!r} is not one md5sum line: {text[:80]!r}"
        raise ValueError(msg)

    digest, name = match.groups()
    if name != expected_name:
        msg = f"MD5 file is for {name!r}, expected {expected_name!r}"
        raise ValueError(msg)
    return digest


PROGRESS_STEP_BYTES = 50_000_000
"""How often ``fetch_extract`` reports a download's progress: every 50 MB."""


def fetch_extract(
    client: httpx.Client,
    region: str,
    root: Path = RAW_OSM_DIR,
    report: Callable[[int, int | None], None] | None = None,
) -> tuple[Path, bool]:
    """Download one region's latest extract, verify its MD5, and save it.

    Steps, in this order so that cheap failures come before the big download:
        1. Open a streaming GET of ``extract_url(region)``; the client
           follows Geofabrik's redirects to the dated file. Non-2xx raises.
        2. Take the dated name from the final URL (``dated_extract_name``).
        3. GET ``<final url>.md5``, the checksum of *that* dated file (not
           of ``-latest``, which could move on mid-download), and parse it.
        4. If ``root / <dated name>`` exists with that MD5, stop: the
           body is never read. Otherwise read the body, streaming it
           through an MD5 check into ``root / <dated name>`` with
           ``write_chunks_atomic``.

    Anything failing in steps 1-3 means the body is never read and nothing
    is written (not even ``root``). A failure in step 4 (dropped connection,
    MD5 mismatch, Ctrl+C) leaves any existing file untouched.

    The body is read with ``iter_bytes`` (HTTP content-encoding undone, if
    any), because Geofabrik's MD5 is of the ``.pbf`` file itself. No
    content-type or empty-body checks: an error page or empty body can't
    match the MD5.

    An existing file with the wrong MD5 (a corrupt copy) is downloaded
    again and replaced.

    Args:
        client: An open client that follows redirects.
        region: Geofabrik's name for the state, e.g. ``"new-jersey"``.
        root: Directory for extracts. Defaults to ``data/raw/osm``.
        report: Called with the bytes read so far and the file's size
            (``None`` without a Content-Length) each time another
            ``PROGRESS_STEP_BYTES`` arrive: a download can take minutes.

    Returns:
        The extract's path, and whether it was downloaded now (False: the
        file was already there with the right MD5).

    Raises:
        httpx.HTTPError: Network failure, timeout, or non-2xx status (for
            the extract or its ``.md5``).
        ValueError: Invalid region, a redirect to an unexpected URL, a
            malformed ``.md5``, or an MD5 mismatch.
        OSError: If the file can't be written.
    """
    with client.stream("GET", extract_url(region)) as response:
        response.raise_for_status()
        name = dated_extract_name(region, str(response.url))

        md5_response = client.get(f"{response.url}.md5")
        md5_response.raise_for_status()
        expected_md5 = parse_md5_file(md5_response.content, name)

        path = root / name
        if path.is_file() and _file_md5(path) == expected_md5:
            return path, False

        chunks: Iterable[bytes] = response.iter_bytes()
        if report is not None:
            size = response.headers.get("content-length")
            total = int(size) if size is not None and size.isdigit() else None
            chunks = _counted_chunks(
                chunks, PROGRESS_STEP_BYTES, lambda done: report(done, total)
            )
        write_chunks_atomic(_verified_chunks(chunks, expected_md5, name), path)
    return path, True


def _file_md5(path: Path) -> str:
    """The MD5 hex digest of the file at ``path``."""
    with path.open("rb") as file:
        return hashlib.file_digest(
            file, lambda: hashlib.md5(usedforsecurity=False)
        ).hexdigest()


def _counted_chunks(
    chunks: Iterable[bytes], step: int, report: Callable[[int], None]
) -> Iterator[bytes]:
    """Yield ``chunks`` unchanged, reporting every ``step`` bytes.

    ``report`` gets the bytes so far, at most once per chunk, however many
    steps that chunk spans.
    """
    done = 0
    next_report = step
    for chunk in chunks:
        done += len(chunk)
        if done >= next_report:
            report(done)
            next_report = (done // step + 1) * step
        yield chunk


def _verified_chunks(
    chunks: Iterable[bytes], expected_md5: str, name: str
) -> Iterator[bytes]:
    """Yield ``chunks`` unchanged; after the last one, raise if the MD5 is wrong.

    Raising *after* the last chunk (not before the first) is what lets
    ``write_chunks_atomic`` discard the temp file instead of replacing the
    target.

    Raises:
        ValueError: If the MD5 of all chunks isn't ``expected_md5``.
    """
    digest = hashlib.md5(usedforsecurity=False)
    for chunk in chunks:
        digest.update(chunk)
        yield chunk
    actual = digest.hexdigest()
    if actual != expected_md5:
        msg = f"MD5 mismatch for {name}: expected {expected_md5}, got {actual}"
        raise ValueError(msg)
