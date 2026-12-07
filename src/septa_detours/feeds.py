"""SEPTA's two GTFS feeds' names (shared, not a stage).

Apart from ``gtfs/load.py`` so that importing the models doesn't import
polars.
"""

from typing import Literal

type Feed = Literal["bus", "rail"]

ALL_FEEDS: tuple[Feed, ...] = ("bus", "rail")
