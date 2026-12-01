"""Static GTFS reference data for SEPTA's bus and rail feeds.

Shared by the pipeline stages; not a stage itself. Returns Polars frames
and plain ``[lon, lat]`` lists only: geometry is built where it's used
(``match/``, ``export/``).
"""
