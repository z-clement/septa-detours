"""Turn GTFS shape points into ordered coordinate lists.

Pure functions over DataFrames (no file I/O) so they can be tested with
small hand-built frames.
"""

import polars as pl


def shape_coordinates(shapes: pl.DataFrame) -> pl.DataFrame:
    """Collapse shape points into one row per ``(feed, shape_id)``.

    Args:
        shapes: Output of ``load.load_shapes``.

    Returns:
        A frame with columns ``feed``, ``shape_id`` and ``coordinates``:
        one row per shape, in order of first appearance, with its
        ``[lon, lat]`` pairs (GeoJSON order, not GTFS's lat/lon columns)
        sorted by ``shape_pt_sequence``.

    Points needn't be in sequence order in the file, and sequence numbers
    can have gaps (1, 2, 5): they're sorted by, never indexed by. Grouped
    by ``feed`` too, since a ``shape_id`` is only unique within a feed.
    Duplicate ``shape_pt_sequence`` values (invalid GTFS) keep an
    arbitrary order.
    """
    return shapes.group_by(["feed", "shape_id"], maintain_order=True).agg(
        coordinates=pl.concat_list(
            pl.col("shape_pt_lon"), pl.col("shape_pt_lat")
        ).sort_by("shape_pt_sequence")
    )
