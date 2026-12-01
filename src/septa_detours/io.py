"""Atomic file writes, shared by every stage (not a stage itself).

Bytes in, so callers choose the encoding: ``ingest/`` saves responses
exactly as received, and ``export/`` encodes its own JSON.
"""

from collections.abc import Iterable
from pathlib import Path


def write_bytes_atomic(content: bytes, path: Path) -> None:
    """Write ``content`` to ``path``, replacing any old file atomically.

    ``write_chunks_atomic`` with one chunk, so the same guarantees.
    """
    write_chunks_atomic([content], path)


def write_chunks_atomic(chunks: Iterable[bytes], path: Path) -> None:
    """Stream ``chunks`` into ``path``, replacing any old file atomically.

    Readers see the old complete file or the new complete one, never part
    of one, even if the process dies mid-write: the chunks go to
    ``<name>.tmp`` beside ``path`` (the same directory, since a rename
    across filesystems isn't atomic), which then replaces it. On any
    failure, Ctrl+C included, the temp file is removed and ``path`` is left
    as it was. The parent directory is created if missing.

    Each chunk is written as soon as the iterator yields it, never joined in
    memory (OSM extracts are hundreds of MB), and the replace happens only
    once the iterator is exhausted. So a generator that checks the whole
    stream after its last chunk (a checksum, a size) and raises keeps a bad
    download from landing.

    Known limit: the temp name is fixed, so two processes writing the same
    ``path`` at once would share it. Nothing does that today.

    Args:
        chunks: Byte chunks in file order, consumed once. No chunks at all
            writes an empty file.
        path: Destination file.

    Raises:
        OSError: The directory or file can't be written (e.g. ``path`` is
            an existing directory).
        Exception: Anything ``chunks`` raises, unchanged.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.tmp")
    try:
        with tmp_path.open("wb") as file:
            for chunk in chunks:
                file.write(chunk)
        tmp_path.replace(path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
