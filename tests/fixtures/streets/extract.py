"""Write a street excerpt: the real streets and route shapes in one box.

Usage (from the repo root, with the real data in ``data/``)::

    uv run python tests/fixtures/streets/extract.py NAME WEST SOUTH EAST NORTH ROUTES

``ROUTES`` is a comma-separated list of bus GTFS route IDs. Writes
``tests/fixtures/streets/NAME.json``: every street-cache way with a node in
the box (whole, so the graph around the box's edge stays right), and each
route shape's points in the box, plus one point either side of each run
in it so the segments crossing the edge are kept. Shapes that miss the
box are left out, with their trips; a shape that enters it more than
once is refused, as its runs can't be one line. One way or shape per
line, so a changed excerpt diffs readably.
"""

import json
import sys
from collections.abc import Iterable
from pathlib import Path

import polars as pl

from septa_detours.gtfs.load import load_directions, load_shapes, load_trips
from septa_detours.gtfs.shapes import shape_coordinates
from septa_detours.streets.cache import read_street_cache

HERE = Path(__file__).parent


def clip(line: list[list[float]], box: tuple[float, ...]) -> list[list[float]]:
    """The run of ``line`` inside ``box``, one point beyond it each side."""
    west, south, east, north = box
    inside = [
        i
        for i, (lon, lat) in enumerate(line)
        if west <= lon <= east and south <= lat <= north
    ]
    if not inside:
        return []
    first, last = inside[0], inside[-1]
    if last - first + 1 != len(inside):
        raise SystemExit("a shape enters the box more than once: pick another box")
    return line[max(first - 1, 0) : last + 2]


def main(name: str, *args: str) -> None:
    box = tuple(float(value) for value in args[:4])
    route_ids = args[4].split(",")
    west, south, east, north = box
    ways = read_street_cache()
    lon = pl.col("coordinates").list.get(0)
    lat = pl.col("coordinates").list.get(1)
    in_box = (
        ways.explode("coordinates")
        .filter(lon.is_between(west, east) & lat.is_between(south, north))
        .select("way_id")
        .unique()
    )
    excerpt = ways.join(in_box, on="way_id", how="semi").sort("way_id")

    feeds = ("bus",)
    trips = (
        load_trips(feeds)
        .filter(pl.col("route_id").is_in(route_ids))
        .select("route_id", "direction_id", "shape_id")
        .unique(maintain_order=True)
    )
    directions = (
        load_directions(feeds)
        .filter(pl.col("route_id").is_in(route_ids))
        .select("route_id", "direction_id", "direction")
        .sort("route_id", "direction_id")
    )
    lines = dict(
        shape_coordinates(load_shapes(feeds))
        .filter(pl.col("shape_id").is_in(trips["shape_id"].implode()))
        .select("shape_id", "coordinates")
        .iter_rows()
    )
    shapes = {
        shape_id: clipped
        for shape_id in dict.fromkeys(trips["shape_id"])
        if (clipped := clip(lines[shape_id], box))
    }
    trips = trips.filter(pl.col("shape_id").is_in(list(shapes)))
    sections = [f'"box": {json.dumps(list(box))}']
    for key, rows in (
        ("directions", directions.rows()),
        ("trips", trips.rows()),
        ("ways", excerpt.rows()),
    ):
        sections.append(f'"{key}": [\n{_one_per_line(json.dumps(r) for r in rows)}\n]')
    shape_lines = (f"{json.dumps(k)}: {json.dumps(v)}" for k, v in shapes.items())
    sections.append(f'"shapes": {{\n{_one_per_line(shape_lines)}\n}}')
    (HERE / f"{name}.json").write_text("{\n" + ",\n".join(sections) + "\n}\n")


def _one_per_line(items: Iterable[str]) -> str:
    return ",\n".join(f"  {item}" for item in items)


if __name__ == "__main__":
    main(*sys.argv[1:])
