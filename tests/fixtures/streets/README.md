# Street excerpts

Real streets and route shapes around places where the path walk is hard,
so tests can match real notices on real geometry in milliseconds
(`street_excerpt` in `tests/conftest.py`; tests in
`tests/match/test_notice.py`, "Real streets").

## Rules

- One file = one box. `ways`: every street-cache way with a node in the
  box, whole. `shapes`: each shape of the listed routes, clipped to its
  run in the box plus one point either side; `trips` and `directions`:
  their real rows. Street data © OpenStreetMap contributors (ODbL);
  shapes from SEPTA's GTFS.
- Made by `extract.py` from the real data in `data/`, never edited by
  hand. Pick a box each shape enters only once (the script refuses
  others), with every crossing the notices name inside it.
- Matching a notice against an excerpt must give what it gives against
  the full data: check that when adding one.

Command (from the repo root):

```bash
uv run python tests/fixtures/streets/extract.py NAME WEST SOUTH EAST NORTH ROUTES
```

## Index

| Name | Box | Routes | What makes it hard |
| ---- | --- | ------ | ------------------ |
| `tinicum` | `-75.2515 39.8830 -75.2440 39.8910` | 37, 108 | Tinicum Blvd is divided (U-turns via 90th St); at 89th St its ways meet only through a small loop OSM names 89th St |
| `vine` | `-75.1675 39.9525 -75.1598 39.9600` | 27 | Vine St's two carriageways are one crossing with 13th St (a U-turn across the expressway) |
| `oldcity` | `-75.1520 39.9495 -75.1375 39.9585` | 17, 57 | OSM names 5th and 6th along Independence Mall after the mall, and Columbus Blvd "Christopher Columbus Boulevard" |
| `haverford66` | `-75.2600 39.9705 -75.2495 39.9765` | 65 | The start (Haverford & 66th) is ~280 m off the route, which leaves 66th St at Lansdowne Ave; alerts spell it "Landsdowne" |
| `societyhill` | `-75.1560 39.9330 -75.1465 39.9490` | 57 | "Washington" (no type) also matches South Washington Square, which crosses 6th St just south of Walnut; the detour means Washington Ave |
| `francisville` | `-75.1690 39.9660 -75.1570 39.9805` | 2 | Route 2 SB jogs 17th -> Ridge -> Francis -> 17th, so a detour ending "Right on Ridge, Left on Frances" rejoins at Ridge & Francis; alerts spell it "Frances" |
| `germantown10th` | `-75.1515 39.9835 -75.1445 39.9925` | 23 | Route 23 SB leaves Germantown Ave at 10th St; a detour starting at Germantown & 8th, ~220 m off the route, needs a lead-in down Germantown |
