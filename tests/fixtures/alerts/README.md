# Alert fixtures

Real route entries copied from SEPTA alerts API snapshots (`data/raw/alerts/`).

## Rules

- One file = one route entry from the API list, copied with `jq`. Decoded
  values are identical to the snapshot; only JSON formatting differs
  (whitespace, and the API's `\/` escapes become `/`). The full `detour`
  list is kept; tests pick items by index.
- Name: `<snapshot stamp>__<api route_id>.json`. The stamp is the source
  snapshot's file name without `.json`. API `route_id` is unique within a
  snapshot, so names cannot collide.
- Never edit a fixture to make a test pass. If a fixture seems wrong,
  that is a finding about the data or the parser.

Copy command (from the repo root):

```bash
STAMP=2026-11-25T025344Z ROUTE=bus_route_21
jq --arg r "$ROUTE" '.[] | select(.route_id == $r)' \
  "data/raw/alerts/$STAMP.json" > "tests/fixtures/alerts/${STAMP}__${ROUTE}.json"
```

## Index

One row per detour item worth testing (`#` = index in the `detour` list;
`-` = the route entry itself). "Expected" is a guess written before the
parser exists; parse tests are built from it. LS/LE = `location_start` /
`location_end`. One table per source snapshot.

### Snapshot `2026-11-25T025344Z`

| Route | # | What makes it ugly | Expected |
| ----- | - | ------------------ | -------- |
| `bus_route_2` | 0 | Recurring "7am - 4pm Mon thru Fri" window inside a multi-week span; API start is 6:30 AM, not 7am; LE has a double space | SB; start/end from API fields; recurrence not modelled -> issue |
| `bus_route_2` | 2 | "3pn" typo; comma inside the date phrase ("2am on, 11/26/26") | SB; times from API fields, not message |
| `bus_route_2` | 3 | LE describes the closed area, not an endpoint ("JFK/17th to 30th & Market 23rd to 19th"); "S Penn Sq,L - JFK Blvd"; "Right on, 16th St" split by a comma; LS double space | NB; LE kept as cleaned text |
| `bus_route_2` | 4 | "Reg Rte" spelling | complete, NB |
| `rr_route_mfo` | - | Owl *bus* (route `MFO`) with an `rr_` id and mode "Market/ Frankford" | match must not treat it as rail |
| `rr_route_mfo` | 0 | "W/B"; every turn ends in a doubled comma | WB |
| `rr_route_mfo` | 1 | "Schuykill" typo in LS; message ends with trailing spaces | EB |
| `rr_route_mfo` | 2, 3 | Stop closure, not a reroute; "until 12/3126" (date typo) | direction EB / WB; end from API; kind `stop_closure` |
| `bus_route_64` | - | `advisory` holds ~650 chars of HTML | ignored by detour parsing |
| `bus_route_64` | 1 | Blank LS *and* LE; two stops in one message ("4th & Washington,, Moyamensing &, Washington") | unknown (no LS) |
| `bus_route_64` | 2 | Blank LS and LE; single stop in message | unknown (no LS) |
| `bus_route_64` | 3, 4 | "Eastbound" / "Westbound" spelled out, at the end; "Until 23:59" (24-hour); same text also on routes 12 and 79 | EB / WB |
| `bus_route_64` | 5 | Clean reroute with no time text in the message at all | complete, WB |
| `bus_route_6` | 0 | Canonical discontinued stop: blank LE, no direction, 4-digit year | kind `stop_closure`; no direction -> partial |
| `bus_route_9` | 0 | Closure in prose, typo "disontiuned"; LS is the *replacement* boarding spot and LE the closed stop | NB; LS/LE meaning differs from reroutes |
| `bus_route_7` | 0 | Dash shorthand "L-Fairmount R--23rd L-, Spring Garden" (double dash, turn split across a comma); "3pm - 2am 11/25/26, - 11/26/26"; reason double space | SB |
| `bus_route_7` | 1 | LS "22nd  &  Chestnut" (double spaces on both sides) | NB; LS inner spaces collapsed? (decide) |
| `bus_route_31` | 2 | Blank LE; doubled commas; dash date "7-1-27"; schedule repeated *after* "Reg Rt" ("Reg Rt 24/7 11/16/26-, 07/01/27") | EB |
| `bus_route_31` | 3 | No "Reg Rt": ends "Take Recovery On Broad, & Walnut St" (bus short-turns instead of rejoining) | EB |
| `bus_route_24` | 0 | "Gloria Dei Tower/Manor, Trips Only" (affects some trips only); second direction word ("Recover NB On"); LE "Gloria Dei Towers & Maner Discontinued" (typo + status in a location) | NB |
| `bus_route_24` | 1 | No direction at all ("Via Huntingdon Pke") | direction None -> partial |
| `bus_route_24` | 2 | "7am -330pm" (no colon in 3:30) | NB |
| `bus_route_49` | 0, 1 | Same closed stop posted twice with different wording | two notices; both SB |
| `bus_route_49` | 2 | "SB Only" closure; LS == LE; API end "12:59 AM" | SB |
| `bus_route_49` | 3 | Imperative "Discontinue the transit stop, NB on Convention Ave" | NB |
| `bus_route_49` | 5 | "Pennsylvania,Rg Rt" ("Rg Rt", no space after comma); "Left on Vine,," | NB |
| `bus_route_61` | 0, 1 | LS "Ridge Ave & Ridge Ave"; "Stay on Ridge Ave" (no turns); #1 message says 5:30pm, API end says 5:00 PM | SB / NB |
| `rr_route_bso` | - | Owl bus with an `rr_` id, mode "Broad Street Line" | match must not treat it as rail |
| `rr_route_bso` | 0, 1 | Stop *relocation* ("Clothespin stop"), neither reroute nor closure; direction after the time ("Until 12/31/26 11:59pm SB,"); "15th & MArket"; broken parens "(, Clothespin Side )" | SB / NB; kind unclear, so `detour` (decided 2026-11-27) |
| `bus_route_32` | 0 | Truncated ending "Hunting Park Ave,Reg R" | NB |
| `bus_route_32` | 2 | "Monday thru Wednesday, 7:00PM to 5:00AM": overnight recurring window, no dates in message; "Ben Franklinn Pkwy" | NB; recurrence -> issue |
| `bus_route_44` | 0 | Closure with direction *before* the location ("24/7 EB 5th St & Market St") | EB |
| `bus_route_44` | 3 | Message end date "until, 11/23/26" is earlier than the API end (11/24 11:59 PM); "9am -11:59"; "38th Parallel Pl" (a street name starting with a number) | EB; API times win; mismatch -> issue? (decide) |
| `bus_route_103` | 0, 1 | Blank LE; time range split by a comma ("7:40am -, 6:00 pm"); "Regular Route" spelled out; no end date in message | NB / SB |
| `bus_route_68` | 0, 1 | Identical postings, start one minute apart (`source_key` differs); PNC detour labelled EB here but SB/NB on routes 108/115 | two notices, both EB |
| `bus_route_68` | 2 | "Express Trips Only" (affects some trips only) | NB |
| `bus_route_55` | 0 | Baseline: single clean reroute; only quirks are the dash date "12-31-2026" and a trailing space in `reason` | complete, SB |
| `trolley_route_15` | - | No detours; a trolley whose `mode` is "Bus" | zero notices |
| `APP` | - | System entry ("Mobile APP"), not a route; no detours | zero notices, no error |

### Snapshot `2026-11-25T121123Z`

About 9 hours after the first. Most new detours are Thanksgiving Day
parade reroutes (11/26), posted ~14 hours before they start.

| Route | # | What makes it ugly | Expected |
| ----- | - | ------------------ | -------- |
| `bus_route_31` | 2 | Identical to `bus_route_31` #2 in the earlier snapshot; items 0-4 keep their indices (new items are appended) | same `source_key` as the earlier copy |
| `bus_route_31` | 3, 5 | Parade set-up then parade day: #3 ends 11/26 2:00 AM exactly when #5 starts; both short-turn ("Take recovery at Broad &, Walnut", comma inside the intersection) | two notices, both EB |
| `bus_route_31` | 4, 6 | #6 LS is `"Broad &"` (cross street missing); LE "JFK btwn 20th & 15th/ Art Museum 16th" is an area, not an endpoint | WB; LS kept as `"Broad &"` (incomplete, but not blank) |
| `bus_route_124` | 0, 1 | Date split by a comma ("2am on, 11/26/26"); LS "30th & Chestnut Sts" vs "30th & Chestnut" in #3 (same place, different spelling) | EB / WB |
| `bus_route_124` | 2, 3 | Doubled-dash date "11-26--26" (pasted onto 7 routes); "S PEnn Sq" | WB / EB; times from API fields |
| `bus_route_37` | 0 | Ends in a layover aside, no "Reg Rt" ("(Layover on Tinicum Blvd, Btwn 89th St & 90th St )") | WB; no route steps |
| `bus_route_37` | 1 | Two steps that start and rejoin at one corner; "Batrum" typo for Bartram | EB; no path |
| `bus_route_37` | 2 | U-turn around Tinicum Blvd's median ("Left on 90th St, Left on Tinicum Blvd"); Tinicum's ways meet at 89th St only through a loop OSM names 89th St | WB; a path |
| `bus_route_37` | 3 | LS (Tinicum & 90th) isn't on the path, which begins where the `via` street (Bartram) meets 89th | EB; a path from Bartram & 89th |
| `bus_route_27` | 0, 1 | U-turn around Vine St's median ("Right on Vine, Left on 13th, Left on Vine"): both Vine carriageways are one crossing with 13th | NB; a path |
| `bus_route_108` | 2, 3 | LS and LE are a place name ("PNC Center"), not a crossing | SB / NB; no start place |

### Snapshot `2026-12-05T230117Z`

Old City Holiday Stroll reroutes, around Independence Mall and Penn's
Landing; an overnight closure at Haverford & 66th.

| Route | # | What makes it ugly | Expected |
| ----- | - | ------------------ | -------- |
| `bus_route_17` | 0 | Stop closure, direction before the location ("24/7 SB 5th St & Market St"); "12/3126" | stop closure, SB |
| `bus_route_17` | 2 | "Left on 6th": OSM names 6th from Arch to Market "Independence Mall West"; LE is an area ("JFK/15th to Market. Market/15th to 5th.") | SB; a path |
| `bus_route_57` | 0 | "Right on 5th St": OSM names 5th from Arch to Race "Independence Mall East"; "Columbus Blvd" is "Christopher Columbus Boulevard" in OSM | NB; a path |
| `bus_route_65` | 0, 1 | Hours after the days ("6am - 6pm Mon - Fri"); LE "MalvernAve btwn 64th & Wynnewood" | NB / SB; weekdays 06:00-18:00 |
| `bus_route_65` | 2 | LS (Haverford & 66th) is ~280 m off the route, which turns off 66th at Lansdowne; "Landsdowne" typo for Lansdowne | SB; a path, with a lead-in down 66th |
| `bus_route_65` | 3 | The steps contradict themselves: "NB via 66th, Right on Haverford, Left on 66th" (66th and Haverford cross once) | NB; no path |

### Snapshot `2026-12-07T161607Z`

A PGW job on 4th St in Society Hill.

| Route | # | What makes it ugly | Expected |
| ----- | - | ------------------ | -------- |
| `bus_route_57` | 0 | "Left on Washington" means Washington Ave, ~1.4 km down 6th; South Washington Square crosses 6th first. LE (4th & Spruce) is on the skipped stretch, not the rejoin | SB; a path back to 4th & Washington |

### Snapshot `2026-12-12T171612Z`

A PWD job on 17th St north of Ridge; work on 10th St in North
Philadelphia.

| Route | # | What makes it ugly | Expected |
| ----- | - | ------------------ | -------- |
| `bus_route_2` | 0 | "Mon- Fri 7am-5:00pm" (no space before the dash, one time with minutes) | SB; weekdays 07:00-17:00 |
| `bus_route_2` | 1 | "Left on Frances" typo for Francis St; the route itself jogs 17th -> Ridge -> Francis -> 17th, so the last two streets' crossing (Ridge & Francis) is on it | SB; a path back to Ridge & Francis |
| `bus_route_2` | 2 | LE "16th & Sampsom" typo for Sansom | NB |
| `bus_route_23` | 0 | Stop closure written as a sentence split by commas ("SB Transit Stop at, Germantown & Erie is, Discontinued") | stop closure, SB |
| `bus_route_23` | 1 | LS (Germantown & 8th) is ~220 m off the route, which leaves Germantown at 10th; LE "On 10th btwn ..." | SB; a path with a lead-in down Germantown; the skipped stretch begins at 10th & Germantown |
| `bus_route_23` | 2, 3 | LE cut off mid-word ("JFk btwn 15"); "Left on 8thg" typo | SB / NB |
