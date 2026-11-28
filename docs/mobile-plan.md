# Mobile plan

Status: **done 2026-11-28** (M1-M9), built on branch `mobile-ux` and
merged into `main` the same day; live since. Fixes from trying it on an
iPhone (icons, status bar) and what was built: `notes/export-and-web.md`,
"Mobile pass"; the kind field: `notes/parse.md`, "Kind". Written from the
user's point of view: "I", "my choice" = the user.

## Goal

The mobile UI/UX pass the backlog held for after hosting: my wishlist,
plus the testers' feedback as it comes in. Phones first (below 700 px the
sidebar is a bottom sheet), without making the desktop worse.

## Decisions (2026-11-27)

- **Sheet**: drag it to any height and it stays where it's let go (not
  three fixed heights). Drags start only in its header (the handle and
  the status line; not the search box, where a drag would fight typing),
  so they never fight the list's own scrolling. A flick goes on to the
  next stop that way. Tapping the handle still steps peek -> half -> full, and
  the arrow keys move it: a way in without a gesture.
- **Location**: only when I ask (a "locate me" button). It stays in the
  browser: the site has no server to send it to. (Changed 2026-11-28:
  also asked on load, unless refused; `docs/notes/export-and-web.md`.)
- **Near you**: routes ordered by the distance from me to the route's
  *line* (routes I could catch here), not to the detour. Every route
  within 1 mile, detoured or not, nearest first.
- **Stop closures vs reroutes**: the map and cards tell "stop
  discontinued" apart from "detour". A notice parse can't sort into one
  or the other, or one that's both (a reroute that also closes stops),
  keeps today's detour look: nothing that reroutes is shown as "just a
  stop closed".
- **Also in**: the back button, add to home screen, share, landscape
  and notches. Then a UI pass for a more professional look, without
  losing usability.

## Facts measured (snapshot `2026-11-27T160311Z`)

- 131 notices. 30 are stop closures by their text ("Discontinued
  Transit Stop, at Ogontz and Roselyn", "Transit Stop discontinued");
  23 of those have a start dot, drawn exactly like a reroute's start,
  with no path. One stop-closure notice also has route steps (both).
- The route list already shows every route (181), so "Near you" is a
  group above it, not a new list.
- `network.geojson` (all routes' lines, ~1 MB) is already loaded, so
  distances need no new data.
- A phone in landscape (e.g. 844 x 390) is wider than 700 px, so it
  gets the desktop sidebar today.

## Order of work

Each step: small increments, tests and lint, a mutation check,
screenshots at phone sizes (390 x 844, and 844 x 390 from M3), then I
review.

- **M1 Sheet drag.** `sheet.js` (pure) moves from three named heights
  to pixel heights: limits (peek to full), where a tap goes from any
  height, the arrow keys' steps. `main.js`: pointer events on the
  header; the sheet follows the finger, and the map's padding updates
  once on release (no jitter). `state.js` may need the sheet as a
  height rather than a name: say so before changing it.
- **M2 Back button.** Check first: does Back close a route panel, or
  leave the site? Focus is in the URL hash; whether it pushes or
  replaces history decides it. Fix only if needed.
- **M3 Landscape and notches.** Safe-area insets (`env(safe-area-inset-*)`)
  for the sheet, banners and map controls; the landscape-phone layout
  (sheet or sidebar at 844 x 390).
- **M4 Locate me.** MapLibre's built-in `GeolocateControl` (no new
  dependency): a button and a dot. A line on the page and in the README
  that the location never leaves the phone. Needs HTTPS or `localhost`.
- **M5 Near you.** A pure function (node tests): each route's least
  distance from a point to its lines (equirectangular metres, like
  `geo.py`), those within 1 mile, nearest first. A "Near you" group
  above the list, each row with its distance ("0.3 mi"). Real numbers:
  56 routes are within a mile of City Hall, so the nearest 10 show and
  a "Show 46 more" button lists the rest (Claude's call, 2026-11-28;
  nothing within the mile is dropped).
- **M6 Share.** A button on the route panel: the phone's share sheet
  (`navigator.share`) with the route's link (`#route=bus-31`); where
  there's none (most desktops), copy the link and say so.
- **M7 Add to home screen.** A web app manifest (name, colours, icons)
  and an Apple touch icon; no offline mode. PNG icons are made from
  `favicon.svg` (no new tool: headless Brave can render them). Check
  `export deploy` publishes the manifest and its icons at the right
  paths.
- **M8 Stop closures.** Three stages, in order:
  1. Parse: a `kind` on `DetourNotice` from a pure function, driven by
     fixtures. **Changes `model.py`** (flagged 2026-11-27), and the
     pins (`NOT_COMPLETE` etc.) as fixtures are added.
  2. Export: `kind` in `starts.geojson` and the route files; **schema
     11** (`export/contract.py` and `web/js/data.js`).
  3. Page: its own marker, a "Stop closed" card label, a legend row.
- **M9 UI pass.** Last, so nothing new is restyled twice: design tokens
  (type scale, spacing, colours) in `app.css`, then each component
  (header, chips, list rows, cards, banners, legend), consistent inline
  SVG icons, loading and empty states. Screenshots before and after.
  Nothing taken from SEPTA's branding (route colours from GTFS are
  data).

## Later, maybe

From the brainstorm, not chosen yet: tap-target sizes (44 px), the
first load on a slow connection (`network.geojson`), a first-visit hint.
