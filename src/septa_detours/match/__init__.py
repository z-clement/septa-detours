"""Match stage: tie each ``DetourNotice`` to the GTFS network.

Input is ``model.DetourNotice`` (from ``parse/``) plus GTFS frames from
``gtfs/`` and OSM ways from ``streets/``; output is ``model.Detour``.
Distances are equirectangular metres (``geo.py``); only ``skipped``
projects (pyproj, EPSG:2272) and cuts lines (shapely).

Layout:
    ``routes``: API route ID -> GTFS ``(feed, route_id)``.
    ``directions``: a notice's NB/SB/EB/WB -> GTFS ``direction_id``.
    ``notice``: assembles each ``Detour`` (route, shapes, places, path).
    ``streets``: alert street names -> OSM's spelled-out names.
    ``lookup``: the run's streets, each name's ways and graph built once.
    ``crossings``: where two streets' OSM ways meet ("A & B").
    ``place``: the start and rejoin points on the streets.
    ``skipped``: the stretch of regular route a detour skips.
    ``path``, ``walk``: the detour's own path along OSM streets.
    ``__main__``: the command (parse + match one snapshot).

Rule: never guess. A notice that can't be matched gets ``match=None`` and
an issue saying why; a wrong map is worse than an incomplete one.
"""
