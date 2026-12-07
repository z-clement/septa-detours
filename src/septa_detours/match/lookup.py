"""The street cache for one run, with each street's ways and graph built once.

Matching asks about the same streets many times: a notice's start,
turn-off and rejoin, then each walk of its path, and again for the next
notice on the same route. ``StreetLookup`` remembers the answers.
"""

import networkx as nx
import polars as pl

from septa_detours.match.streets import street_key_table, street_matches
from septa_detours.match.walk import street_graph


class StreetLookup:
    """The street cache and its name keys, answering each question once.

    Attributes:
        ways: The street cache (``streets.cache.read_street_cache``).
        keys: ``streets.street_key_table(ways)``.
    """

    __slots__ = ("_graphs", "_matches", "keys", "ways")

    def __init__(self, ways: pl.DataFrame, keys: pl.DataFrame | None = None) -> None:
        """Keep ``ways`` and ``keys`` (derived from ``ways`` if not given).

        Nothing else is built until asked.
        """
        self.ways = ways
        self.keys = street_key_table(ways) if keys is None else keys
        self._matches: dict[str, pl.DataFrame] = {}
        self._graphs: dict[frozenset[int], nx.Graph] = {}

    def matches(self, name: str) -> pl.DataFrame:
        """``streets.street_matches`` for one alert street name.

        Raises:
            ValueError: ``name`` is blank (never remembered).
        """
        if name not in self._matches:
            self._matches[name] = street_matches(self.keys, name)
        return self._matches[name]

    def graph(self, selected: pl.DataFrame) -> nx.Graph:
        """``walk.street_graph`` of the selected ways (a ``way_id`` column).

        Built once per set of ways, whatever their order, and the same
        graph is returned to every caller: callers must not change it.
        """
        key = frozenset(selected["way_id"].to_list())
        if key not in self._graphs:
            self._graphs[key] = street_graph(self.ways, selected)
        return self._graphs[key]
