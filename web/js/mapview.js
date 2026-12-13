// Everything that touches MapLibre: the map, its layers, popups.
// The only module that uses the global `maplibregl` (from the UMD script
// in index.html).

import { element, routeBadge } from "./dom.js";
import { choiceText, legendRows, loadErrorText, stopText } from "./format.js";
import { clickChoices, detouredKeys, withRouteLabels } from "./routes.js";

const BASEMAP_STYLE = "https://tiles.openfreemap.org/styles/positron";

/** Listed before the basemap's own credits. Not required by SEPTA's
 * license; the page is titled "SEPTA Detours", so it says it isn't SEPTA's. */
const SEPTA_CREDIT =
  'Detour data from <a href="https://www.septa.org/" target="_blank">SEPTA</a>' +
  " \u00b7 Not affiliated with SEPTA";

/** How long the credits stay open after the map loads (OSM allows 5 s). */
const CREDITS_OPEN_MS = 5000;

/** Space between the open credits and a banner above them. */
const CREDITS_GAP_PX = 8;

/** Used when a route's `color` is null (export emits null, never junk). */
const FALLBACK_COLOR = "#555555";

/** The faint whole-network lines: one neutral grey, not route colors. */
const NETWORK_COLOR = "#c9cdd2";

/** Every detour mark (path, skipped stretch on the overview, start and
 * rejoin dots) in one accent color no SEPTA route uses, so detours stand
 * out from routes. app.css repeats it (`--detour-color`). */
const DETOUR_COLOR = "#D500F9";

/** Detoured routes on the overview: charcoal over the very light grey
 * network, so the affected routes stand out and the magenta detours stand
 * out more. */
const DETOURED_ROUTE_COLOR = "#4a4f55";

/** The skipped stretch on the overview, where routes are grey: a light
 * band of the accent. (Focused, it's a white fade over the route color.) */
const SKIPPED_OVERVIEW_OPACITY = 0.35;

/** The ring around the selected detour's dot. */
const SELECTED_RING_COLOR = "#111111";

/** The wash over a skipped stretch: white at this opacity leaves the route
 * line showing at about a third of its color. app.css's legend repeats it. */
const SKIPPED_FADE_OPACITY = 0.65;

/** Rough centre of Philadelphia, [lon, lat], shown before the data arrives. */
const PHILLY_CENTER = [-75.16, 39.95];

/** The network's opacity on the overview, and fainter while a route is focused. */
const NETWORK_OPACITY = 0.7;
const NETWORK_OPACITY_FOCUSED = 0.3;

const NETWORK_SOURCE = "network";
const STARTS_SOURCE = "starts";
const SKIPPED_SOURCE = "skipped";
const PATHS_SOURCE = "paths";
const REJOINS_SOURCE = "rejoins";
const MARKERS_SOURCE = "markers";
const FOCUS_SOURCE = "focus";
const STOPS_SOURCE = "stops";
const NETWORK_LAYER = "network-lines";
const STOPS_LAYER = "stop-dots";
const DETOURED_LAYER = "detoured-lines";
const FOCUS_LAYER = "focus-lines";
const FOCUS_ARROWS_LAYER = "focus-arrows";
const ARROW_IMAGE = "direction-arrow";
const PATH_ARROW_IMAGE = "path-arrow";
const PATH_ARROWS_LAYER = "path-arrows";
const SKIPPED_LAYER = "skipped-fade";
const PATH_CASING_LAYER = "path-casing";
const PATH_LAYER = "path-dashes";
const REJOIN_LAYER = "rejoin-dots";
const STARTS_LAYER = "start-dots";
const MARKER_LAYER = "detour-markers";
const MARKER_LABEL_LAYER = "detour-marker-labels";
const START_LABEL_LAYER = "start-dot-labels";
const CLOSURES_LAYER = "closed-stops";
const CLOSURE_MARKS_LAYER = "closed-stop-marks";
const CLOSURE_IMAGE = "closed-stop-mark";

/** A closed stop: dark grey, not the detour accent, so the map tells
 * "stop discontinued" from "detour". app.css's legend repeats it. */
const CLOSURE_COLOR = "#3b3f45";

/** The detour marks that are lines: a stop on one takes a click first. */
const DETOUR_LINE_LAYERS = new Set([SKIPPED_LAYER, PATH_LAYER]);

/** The start points that are stop closures (by their `kind`). */
const IS_CLOSURE = ["==", ["get", "kind"], "stop_closure"];

/** The start layers' own share of the start points: detours' dots, or
 * closed stops (and their marks). Other layers draw every kind. */
const KIND_FILTERS = new Map([
  [STARTS_LAYER, ["!", IS_CLOSURE]],
  [CLOSURES_LAYER, IS_CLOSURE],
  [CLOSURE_MARKS_LAYER, IS_CLOSURE],
]);

/**
 * `filter` narrowed to the kind `layer` draws (`KIND_FILTERS`).
 *
 * @param {string} layer
 * @param {Array} filter a MapLibre filter expression
 * @returns {Array}
 */
function forKind(layer, filter) {
  return KIND_FILTERS.has(layer) ? ["all", filter, KIND_FILTERS.get(layer)] : filter;
}

/** Zoomed out below this, each detour is a route-number marker; from it
 * up, its start dot, skipped stretch and path. */
const MARKER_ZOOM = 13;

/** A focused route's stops show from this zoom: below it they'd crowd
 * into a beaded line. */
const STOP_ZOOM = 14;

/** A stop a detour in effect bypasses: a grey ring, not the route's color,
 * and half see-through, so it reads as not served. */
const BYPASSED_STOP_COLOR = "#8a9097";
const BYPASSED_STOP_OPACITY = 0.55;

/** The basemap's own bold font (OpenFreeMap Positron serves Noto Sans):
 * MapLibre draws text with the style's glyphs only. */
const LABEL_FONT = ["Noto Sans Bold"];

/** Sources whose features are detours (`key` + `source_key`): their
 * hover/selected feature-state goes on both. */
const DETOUR_SOURCES = [STARTS_SOURCE, SKIPPED_SOURCE, PATHS_SOURCE, REJOINS_SOURCE];

const EMPTY_COLLECTION = Object.freeze({ type: "FeatureCollection", features: [] });

/**
 * Create the map in the element with id `container`, with zoom buttons.
 *
 * @param {string} container the id of the <div>
 * @returns {maplibregl.Map}
 */
export function createMap(container) {
  const map = new maplibregl.Map({
    container,
    style: BASEMAP_STYLE,
    center: PHILLY_CENTER,
    zoom: 11,
    attributionControl: false,
    // The locate button's tooltip and label.
    locale: { "GeolocateControl.FindMyLocation": LOCATE_LABEL },
  });
  map.addControl(new maplibregl.NavigationControl());
  // Compact: an (i) button that opens the credits, not a two-line box
  // across the bottom of a phone's map. MapLibre shows it open at first
  // and closes it on the first drag. OSM's attribution guidelines want it
  // seen without a click, but allow it to close "automatically after five
  // seconds": so close it then, not at load.
  const attribution = new maplibregl.AttributionControl({
    compact: true,
    customAttribution: SEPTA_CREDIT,
  });
  map.addControl(attribution);
  // The page's banners (app.css `.banner`) sit above the credits while
  // they're open: open, they span the map's bottom (two lines on a phone).
  // Closed, only the (i) button is left, which the banners clear anyway.
  const credits = map.getContainer().querySelector(".maplibregl-ctrl-attrib");
  new ResizeObserver(() => {
    const open = credits.classList.contains("maplibregl-compact-show");
    document.documentElement.style.setProperty(
      "--credits-height",
      open ? `${credits.offsetHeight + CREDITS_GAP_PX}px` : "0px",
    );
  }).observe(credits);
  map.once("load", () => {
    setTimeout(() => {
      map
        .getContainer()
        .querySelector(".maplibregl-ctrl-attrib")
        ?.classList.remove("maplibregl-compact-show");
    }, CREDITS_OPEN_MS);
  });
  return map;
}

/** How long the basemap's style may take to arrive before the page gives up. */
const STYLE_TIMEOUT_MS = 30_000;

/**
 * Wait for the map's `load`. Rejects if the basemap's style fails, or
 * hasn't arrived within `timeoutMs`.
 *
 * Only an error before `style.load` is the style's: tiles, sprites and
 * glyphs fail on their own, before `load` too, and the map still loads
 * without them.
 *
 * @param {maplibregl.Map} map
 * @param {number} [timeoutMs]
 * @returns {Promise<void>}
 */
export function mapLoaded(map, timeoutMs = STYLE_TIMEOUT_MS) {
  return new Promise((resolve, reject) => {
    const settleStyle = () => {
      map.off("error", onError);
      clearTimeout(timer);
    };
    const onError = (event) => {
      settleStyle();
      reject(event.error);
    };
    const timer = setTimeout(() => {
      settleStyle();
      reject(new Error(`The basemap's style didn't load in ${timeoutMs} ms`));
    }, timeoutMs);
    map.on("error", onError);
    map.once("style.load", settleStyle);
    map.once("load", () => resolve());
  });
}

/**
 * Draw the overview: the whole network faintly, detoured routes darker,
 * and each detour in effect: its skipped stretch, its path and its start
 * dot (zoomed out, a route-number marker instead). Returns the functions
 * that change it afterwards.
 *
 * Must run after the style has loaded (adding a source before then
 * throws). Layers draw in the order they're added: route lines, the
 * detour marks, then dots, labels and markers on top.
 *
 * @param {maplibregl.Map} map
 * @param {{routes: object[], network: object, starts: object, skipped: object, paths: object}} site
 * @returns {{
 *   showFocus: (focus: {key: string, detail: object | null, rejoins: object | null, stops: object | null} | null) => void,
 *   setInEffect: (keys: Set<string>) => void,
 *   setSavedRoutes: (keys: Set<string> | null) => void,
 *   setMarkers: (markers: object) => void,
 *   setHoveredDot: (sourceKey: string | null) => void,
 *   setSelectedDot: (sourceKey: string | null) => void,
 * }} see each below
 */
export function addOverviewLayers(map, site) {
  map.addSource(NETWORK_SOURCE, { type: "geojson", data: site.network });
  // promoteId: each dot's id is its detour's source_key, so a dot can be
  // found again for feature-state (hover/selected). Direction twins share
  // a key, and a dot: both light up together.
  map.addSource(STARTS_SOURCE, {
    type: "geojson",
    // `label`: each dot's route number, shown beside it.
    data: withRouteLabels(site.starts, site.routes),
    promoteId: "source_key",
  });
  map.addSource(SKIPPED_SOURCE, {
    type: "geojson",
    data: site.skipped,
    promoteId: "source_key",
  });
  map.addSource(PATHS_SOURCE, {
    type: "geojson",
    data: site.paths,
    promoteId: "source_key",
  });
  map.addSource(FOCUS_SOURCE, { type: "geojson", data: EMPTY_COLLECTION });
  map.addSource(STOPS_SOURCE, { type: "geojson", data: EMPTY_COLLECTION });
  // The overview's markers (`routeMarkers`), set by `setMarkers`.
  map.addSource(MARKERS_SOURCE, { type: "geojson", data: EMPTY_COLLECTION });
  map.addSource(REJOINS_SOURCE, {
    type: "geojson",
    data: EMPTY_COLLECTION,
    promoteId: "source_key",
  });

  const routeColor = ["coalesce", ["get", "color"], FALLBACK_COLOR];
  // `line-offset` shifts a line sideways relative to the order its
  // vertices run (positive: right of travel). A route's two directions run
  // in opposite orders, so one positive offset puts each on its own side
  // of the street (right-hand traffic, like the real buses), and they stop
  // hiding each other. A shape used by both directions can't be split this
  // way: its two lines have the same vertices in the same order.
  const offset = ["interpolate", ["linear"], ["zoom"], 10, 1, 16, 4];
  const lineLayout = { "line-cap": "round", "line-join": "round" };

  map.addLayer({
    id: NETWORK_LAYER,
    type: "line",
    source: NETWORK_SOURCE,
    layout: lineLayout,
    paint: {
      "line-color": NETWORK_COLOR,
      "line-opacity": NETWORK_OPACITY,
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.75, 16, 2.5],
      "line-offset": offset,
    },
  });

  // The same lines again, only for detoured routes: a darker grey on the
  // overview; in the route's own color while a focused route's detail
  // loads (`showFocus`). `["literal", [...]]` marks the array as data,
  // not an expression.
  const detouredFilter = ["in", ["get", "key"], ["literal", detouredKeys(site.routes)]];
  map.addLayer({
    id: DETOURED_LAYER,
    type: "line",
    source: NETWORK_SOURCE,
    filter: detouredFilter,
    layout: lineLayout,
    paint: {
      "line-color": DETOURED_ROUTE_COLOR,
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1, 16, 3],
      "line-offset": offset,
    },
  });

  // The focused route's lines (route detail): each direction drawn once,
  // in pieces. Empty on the overview.
  map.addLayer({
    id: FOCUS_LAYER,
    type: "line",
    source: FOCUS_SOURCE,
    layout: lineLayout,
    paint: {
      "line-color": routeColor,
      "line-width": [
        "interpolate",
        ["linear"],
        ["zoom"],
        10,
        2,
        16,
        6,
      ],
      "line-offset": offset,
    },
  });

  // Which way each of the focused route's lines runs: white chevrons
  // along it, pointing the way the bus goes (a shape's points run in
  // travel order, and a line symbol follows them). Shifted sideways like
  // the lines (`icon-offset` is in the icon's own frame: +y is right of
  // travel), so each arrow sits on its own direction's line. From zoom
  // 13: thinner lines can't hold them.
  addArrowImage(map, ARROW_IMAGE, null);
  addArrowImage(map, PATH_ARROW_IMAGE, DETOUR_COLOR);
  addCrossImage(map, CLOSURE_IMAGE);
  map.addLayer({
    id: FOCUS_ARROWS_LAYER,
    type: "symbol",
    source: FOCUS_SOURCE,
    minzoom: 13,
    layout: {
      "symbol-placement": "line",
      "symbol-spacing": 80,
      "icon-image": ARROW_IMAGE,
      "icon-rotation-alignment": "map",
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "icon-offset": [
        "interpolate",
        ["linear"],
        ["zoom"],
        13,
        ["literal", [0, 2.5]],
        16,
        ["literal", [0, 4]],
      ],
    },
  });

  // Hovered (a card under the pointer) or selected: bigger, and selected
  // gets a dark ring. `feature-state` is set per detour by the setters
  // below, on its dot, stretch and path alike (the fade doesn't use it).
  const hovered = ["boolean", ["feature-state", "hover"], false];
  const selected = ["boolean", ["feature-state", "selected"], false];
  const emphasized = ["any", hovered, selected];

  // The stretch of regular route each detour skips. On the overview
  // (routes grey): a light band of the accent. Focused (route in its
  // color): faded out, a semi-transparent white line over the route
  // (still drawn whole underneath). Either is a little wider than the
  // route so its edges show too (`showFocus` switches them). Butt caps,
  // so it ends exactly at the start and rejoin points. Same offset as the
  // route lines: a stretch is cut from its direction's shape, in travel
  // order, so it lands on that side.
  //
  // Detour layers (stretches, paths, start dots) show only detours in
  // effect: `setInEffect` sets which (nothing until it's first called).
  let inEffect = sourceKeyIn(new Set());
  map.addLayer({
    id: SKIPPED_LAYER,
    type: "line",
    source: SKIPPED_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: inEffect,
    layout: { "line-cap": "butt", "line-join": "round" },
    paint: {
      "line-color": DETOUR_COLOR,
      "line-opacity": SKIPPED_OVERVIEW_OPACITY,
      "line-width": ["interpolate", ["linear"], ["zoom"], 10, 3, 16, 8],
      "line-offset": offset,
    },
  });

  // The focused route's stops (`stopCollection`; empty on the overview):
  // small white dots ringed in the route's color, smaller than a rejoin
  // ring. A stop a detour in effect bypasses is dimmed: ringed in grey,
  // half see-through. Over the skipped fade, under the detour paths and
  // dots.
  const bypassed = ["boolean", ["get", "bypassed"], false];
  map.addLayer({
    id: STOPS_LAYER,
    type: "circle",
    source: STOPS_SOURCE,
    minzoom: STOP_ZOOM,
    paint: {
      "circle-color": "#ffffff",
      "circle-radius": ["interpolate", ["linear"], ["zoom"], STOP_ZOOM, 3, 17, 5],
      "circle-stroke-color": ["case", bypassed, BYPASSED_STOP_COLOR, routeColor],
      "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], STOP_ZOOM, 1.5, 17, 2],
      "circle-opacity": ["case", bypassed, BYPASSED_STOP_OPACITY, 1],
      "circle-stroke-opacity": ["case", bypassed, BYPASSED_STOP_OPACITY, 1],
    },
  });

  // Where each detour in effect goes instead: accent dashes over a white
  // casing, so the gaps show white, unlike any solid route line. Wider
  // when hovered or selected. Same offset: a path's points run in travel
  // order.
  const pathWidth = (narrow, wide) => [
    "interpolate",
    ["linear"],
    ["zoom"],
    10,
    ["case", emphasized, narrow * 1.5, narrow],
    16,
    ["case", emphasized, wide * 1.5, wide],
  ];
  map.addLayer({
    id: PATH_CASING_LAYER,
    type: "line",
    source: PATHS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: inEffect,
    layout: lineLayout,
    paint: {
      "line-color": "#ffffff",
      "line-width": pathWidth(3, 8),
      "line-offset": offset,
    },
  });
  map.addLayer({
    id: PATH_LAYER,
    type: "line",
    source: PATHS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: inEffect,
    // Dashes need butt caps: round caps would fill the gaps in.
    layout: { "line-cap": "butt", "line-join": "round" },
    paint: {
      "line-color": DETOUR_COLOR,
      "line-width": pathWidth(2, 5),
      // In line widths: dash 2, gap 1.5.
      "line-dasharray": [2, 1.5],
      "line-offset": offset,
    },
  });

  // Which way each detour path runs: the route's chevrons, outlined in
  // the accent so they show on the dashes and in the white gaps between
  // them. Like the paths: detours in effect, from MARKER_ZOOM on the
  // overview, every zoom when focused.
  map.addLayer({
    id: PATH_ARROWS_LAYER,
    type: "symbol",
    source: PATHS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: inEffect,
    layout: {
      "symbol-placement": "line",
      "symbol-spacing": 70,
      "icon-image": PATH_ARROW_IMAGE,
      "icon-rotation-alignment": "map",
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
      "icon-offset": [
        "interpolate",
        ["linear"],
        ["zoom"],
        13,
        ["literal", [0, 2.5]],
        16,
        ["literal", [0, 4]],
      ],
    },
  });

  // Where each of the focused route's detours in effect is back on route
  // (`rejoinCollection`; empty on the overview): a hollow accent ring,
  // smaller than a start dot (a solid accent dot), so start and end read
  // apart. Bigger when hovered or selected, like its start dot.
  map.addLayer({
    id: REJOIN_LAYER,
    type: "circle",
    source: REJOINS_SOURCE,
    paint: {
      "circle-color": "#ffffff",
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        10,
        ["case", emphasized, 5, 3],
        16,
        ["case", emphasized, 9, 6],
      ],
      "circle-stroke-color": DETOUR_COLOR,
      "circle-stroke-width": 2.5,
    },
  });

  // Start dots of detours in effect: solid accent, a white ring (dark
  // when selected).
  map.addLayer({
    id: STARTS_LAYER,
    type: "circle",
    source: STARTS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: forKind(STARTS_LAYER, inEffect),
    paint: {
      "circle-color": DETOUR_COLOR,
      // `zoom` must be interpolate's input, so the state goes in each stop.
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        10,
        ["case", emphasized, 7, 4],
        16,
        ["case", emphasized, 13, 9],
      ],
      "circle-stroke-color": ["case", selected, SELECTED_RING_COLOR, "#ffffff"],
      "circle-stroke-width": ["case", selected, 3, 2],
    },
  });

  // Closed stops in effect: a dark grey dot, a white ring (dark when
  // selected), with a white cross on it. Slightly bigger than a start dot
  // so the cross reads; grows when hovered or selected, like one. Same
  // source as the start dots (`kind` splits them), so hover, selection
  // and clicks work alike.
  map.addLayer({
    id: CLOSURES_LAYER,
    type: "circle",
    source: STARTS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: forKind(CLOSURES_LAYER, inEffect),
    paint: {
      "circle-color": CLOSURE_COLOR,
      "circle-radius": [
        "interpolate",
        ["linear"],
        ["zoom"],
        10,
        ["case", emphasized, 8, 5],
        16,
        ["case", emphasized, 14, 10],
      ],
      "circle-stroke-color": ["case", selected, SELECTED_RING_COLOR, "#ffffff"],
      "circle-stroke-width": ["case", selected, 3, 2],
    },
  });
  map.addLayer({
    id: CLOSURE_MARKS_LAYER,
    type: "symbol",
    source: STARTS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: forKind(CLOSURE_MARKS_LAYER, inEffect),
    layout: {
      "icon-image": CLOSURE_IMAGE,
      "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 0.55, 16, 1],
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });

  // From MARKER_ZOOM on the overview: each start dot's route number
  // beside it, so crowded dots can be told apart. Hidden when focused:
  // every dot is that route's.
  map.addLayer({
    id: START_LABEL_LAYER,
    type: "symbol",
    source: STARTS_SOURCE,
    minzoom: MARKER_ZOOM,
    filter: inEffect,
    layout: {
      "text-field": ["get", "label"],
      "text-font": LABEL_FONT,
      "text-size": 11,
      "text-anchor": "left",
      "text-offset": [0.9, 0],
      "text-allow-overlap": false,
    },
    paint: { "text-color": "#222222", "text-halo-color": "#ffffff", "text-halo-width": 1.5 },
  });

  // Zoomed out: an accent circle with the route number per route per
  // place (`routeMarkers`: a route's nearby detours share one), on top of
  // everything. Where different routes' markers crowd, MapLibre hides
  // labels that would overlap; every circle stays. Overview only (no
  // cards to hover); a click focuses the route with its first detour.
  map.addLayer({
    id: MARKER_LAYER,
    type: "circle",
    source: MARKERS_SOURCE,
    maxzoom: MARKER_ZOOM,
    paint: {
      "circle-color": DETOUR_COLOR,
      // Smaller zoomed out, where markers crowd (a phone's region view).
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 7, 12, 11],
      "circle-stroke-color": "#ffffff",
      "circle-stroke-width": 2,
    },
  });
  map.addLayer({
    id: MARKER_LABEL_LAYER,
    type: "symbol",
    source: MARKERS_SOURCE,
    maxzoom: MARKER_ZOOM,
    layout: {
      "text-field": ["get", "label"],
      "text-font": LABEL_FONT,
      "text-size": ["interpolate", ["linear"], ["zoom"], 9, 8, 12, 11],
      "text-allow-overlap": false,
    },
    paint: { "text-color": "#ffffff" },
  });

  // The focused route's filter, or null on the overview.
  let only = null;
  // The saved routes' filter while they filter the overview, or null.
  let saved = null;
  /**
   * Which routes the layers draw. Focused: that route's lines and
   * detours (saved or not). The overview: the saved routes' lines,
   * detours and markers while they filter it, else every route's.
   * Detour layers draw only detours in effect.
   */
  function applyFilters() {
    const routes = only ?? saved;
    map.setFilter(NETWORK_LAYER, only === null ? saved : null);
    map.setFilter(
      DETOURED_LAYER,
      only ?? (saved === null ? detouredFilter : ["all", saved, detouredFilter]),
    );
    for (const layer of [MARKER_LAYER, MARKER_LABEL_LAYER]) {
      map.setFilter(layer, saved);
    }
    const filter = routes === null ? inEffect : ["all", routes, inEffect];
    for (const layer of [
      STARTS_LAYER,
      CLOSURES_LAYER,
      CLOSURE_MARKS_LAYER,
      START_LABEL_LAYER,
      SKIPPED_LAYER,
      PATH_CASING_LAYER,
      PATH_LAYER,
      PATH_ARROWS_LAYER,
    ]) {
      map.setFilter(layer, forKind(layer, filter));
    }
  }

  /**
   * Show the overview (`null`) or one focused route.
   *
   * Focused: the network fainter, other routes' lines and detours hidden,
   * the route's own detours at every zoom, its rejoin dots and stops
   * shown, and no markers. Its shapes come from `detail`; while that
   * loads (null), its network lines stay in color so the route doesn't
   * vanish. Detour layers keep showing only detours in effect. Doesn't
   * move the camera (`fitDetours`, `fitRoute`).
   *
   * @param {{key: string, detail: object | null, rejoins: object | null, stops: object | null} | null} focus
   *   `rejoins`: `rejoinCollection`'s, `stops`: `stopCollection`'s; each
   *   null while the detail loads
   */
  function showFocus(focus) {
    only = focus === null ? null : ["==", ["get", "key"], focus.key];
    const detail = focus === null ? null : focus.detail;
    map.setPaintProperty(
      NETWORK_LAYER,
      "line-opacity",
      focus === null ? NETWORK_OPACITY : NETWORK_OPACITY_FOCUSED,
    );
    map.setPaintProperty(
      DETOURED_LAYER,
      "line-color",
      focus === null ? DETOURED_ROUTE_COLOR : routeColor,
    );
    map.setPaintProperty(SKIPPED_LAYER, "line-color", focus === null ? DETOUR_COLOR : "#ffffff");
    map.setPaintProperty(
      SKIPPED_LAYER,
      "line-opacity",
      focus === null ? SKIPPED_OVERVIEW_OPACITY : SKIPPED_FADE_OPACITY,
    );
    map.setLayoutProperty(DETOURED_LAYER, "visibility", detail === null ? "visible" : "none");
    applyFilters();
    // Focused, one route has nothing to untangle: its dots, stretches and
    // paths at every zoom, no markers. The overview: markers below
    // MARKER_ZOOM, the rest from it.
    const detailed = focus === null ? MARKER_ZOOM : 0;
    for (const layer of [
      STARTS_LAYER,
      CLOSURES_LAYER,
      CLOSURE_MARKS_LAYER,
      SKIPPED_LAYER,
      PATH_CASING_LAYER,
      PATH_LAYER,
      PATH_ARROWS_LAYER,
    ]) {
      map.setLayerZoomRange(layer, detailed, 24);
    }
    for (const layer of [MARKER_LAYER, MARKER_LABEL_LAYER, START_LABEL_LAYER]) {
      map.setLayoutProperty(layer, "visibility", focus === null ? "visible" : "none");
    }
    map.getSource(FOCUS_SOURCE).setData(detail === null ? EMPTY_COLLECTION : detail.shapes);
    map.getSource(REJOINS_SOURCE).setData(focus?.rejoins ?? EMPTY_COLLECTION);
    map.getSource(STOPS_SOURCE).setData(focus?.stops ?? EMPTY_COLLECTION);
  }

  /**
   * Which detours the map draws: those whose `source_key` is in `keys`
   * (`inEffectKeys`, recomputed by the caller as the clock moves).
   *
   * @param {Set<string>} keys
   */
  function setInEffect(keys) {
    inEffect = sourceKeyIn(keys);
    applyFilters();
  }

  /**
   * Draw only these routes on the overview (`savedOnly`), or every route
   * (null). A focused route is drawn either way.
   *
   * @param {Set<string> | null} keys route keys
   */
  function setSavedRoutes(keys) {
    saved = keys === null ? null : ["in", ["get", "key"], ["literal", [...keys]]];
    applyFilters();
  }

  /**
   * The overview's markers, from `routeMarkers` (recomputed by the caller
   * as the clock moves, like `setInEffect`).
   *
   * @param {{type: string, features: object[]}} markers
   */
  function setMarkers(markers) {
    map.getSource(MARKERS_SOURCE).setData(markers);
  }

  return {
    showFocus,
    setInEffect,
    setSavedRoutes,
    setMarkers,
    setHoveredDot: dotStateSetter(map, "hover"),
    setSelectedDot: dotStateSetter(map, "selected"),
  };
}

/**
 * Add a direction arrow: a white chevron pointing right (east), as line
 * symbols expect, drawn on a canvas at twice its size for sharp screens
 * (12 CSS px), outlined in `outline` when given (so it shows on white).
 *
 * @param {maplibregl.Map} map
 * @param {string} name the image's id
 * @param {string | null} outline a CSS color, or null for none
 */
function addArrowImage(map, name, outline) {
  const size = 24;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  context.lineCap = "round";
  context.lineJoin = "round";
  const chevron = (color, width) => {
    context.strokeStyle = color;
    context.lineWidth = width;
    context.beginPath();
    context.moveTo(9, 5);
    context.lineTo(16, 12);
    context.lineTo(9, 19);
    context.stroke();
  };
  if (outline !== null) {
    chevron(outline, 8);
  }
  chevron("#ffffff", 4);
  map.addImage(name, context.getImageData(0, 0, size, size), { pixelRatio: 2 });
}

/**
 * Add a closed stop's mark: a white cross, drawn on a canvas at twice its
 * size for sharp screens (10 CSS px), to sit on a `CLOSURE_COLOR` dot.
 *
 * @param {maplibregl.Map} map
 * @param {string} name the image's id
 */
function addCrossImage(map, name) {
  const size = 20;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext("2d");
  context.strokeStyle = "#ffffff";
  context.lineWidth = 3.5;
  context.lineCap = "round";
  context.beginPath();
  context.moveTo(5, 5);
  context.lineTo(15, 15);
  context.moveTo(15, 5);
  context.lineTo(5, 15);
  context.stroke();
  map.addImage(name, context.getImageData(0, 0, size, size), { pixelRatio: 2 });
}

/**
 * A filter keeping features whose `source_key` is in `keys`.
 *
 * @param {Set<string>} keys
 * @returns {Array} a MapLibre filter expression
 */
function sourceKeyIn(keys) {
  return ["in", ["get", "source_key"], ["literal", [...keys]]];
}

/**
 * A setter that puts feature-state `name` on one detour at a time: its
 * start dot, skipped stretch, path and rejoin dot (`DETOUR_SOURCES`).
 *
 * Each call clears it from the previous detour. A key with no dot or no
 * stretch just clears: feature-state on a missing id is ignored.
 *
 * @param {maplibregl.Map} map
 * @param {string} name the feature-state key ("hover", "selected")
 * @returns {(sourceKey: string | null) => void}
 */
function dotStateSetter(map, name) {
  let current = null;
  return (sourceKey) => {
    for (const source of DETOUR_SOURCES) {
      if (current !== null) {
        map.setFeatureState({ source, id: current }, { [name]: false });
      }
      if (sourceKey !== null) {
        map.setFeatureState({ source, id: sourceKey }, { [name]: true });
      }
    }
    current = sourceKey;
  };
}

/** Room left around fitted lines, in CSS pixels. */
const FIT_PADDING_PX = 40;

/**
 * fitBounds padding that also clears `coverBottom` pixels at the bottom
 * (the mobile sheet over the map; 0 on wide screens).
 *
 * @param {number} coverBottom
 * @returns {{top: number, right: number, bottom: number, left: number}}
 */
export function fitPadding(coverBottom) {
  const p = FIT_PADDING_PX;
  return { top: p, right: p, bottom: p + coverBottom, left: p };
}

/** The locate button's tooltip and label: says where the location goes. */
const LOCATE_LABEL = "Show my location (it stays on this device)";

/** How close the camera comes to a found location: a few blocks around. */
const LOCATION_ZOOM = 15;

/**
 * Add the locate button: MapLibre's `GeolocateControl`, under the zoom
 * buttons, one reading per tap (no tracking: lighter on the battery; tap
 * again to update), with a dot and an accuracy circle.
 * The browser asks for permission first; the location goes only to
 * `onLocate` (the site has no server). When it fails (denied, no fix),
 * the control shows it on its button; nothing else changes.
 *
 * The control never moves the camera itself: its move ignores the sheet,
 * and a location found on load mustn't always move it. `onLocate`
 * decides (`showLocation`). That's done by replacing the control's
 * private `_updateCamera` (MapLibre 5.24 has no option for it); after a
 * MapLibre update, check it's still there (a console warning if not).
 *
 * Returns `locate`, which asks once as a tap would; that fix reaches
 * `onLocate` with `fromLoad: true`, a tap's with false. It returns false
 * (and asks nothing) if the control isn't set up yet: its setup is
 * async, but done by the map's "load".
 *
 * @param {maplibregl.Map} map
 * @param {(point: {lon: number, lat: number}, how: {fromLoad: boolean}) => void} onLocate
 * @returns {() => boolean} locate
 */
export function addLocate(map, onLocate) {
  const control = new maplibregl.GeolocateControl({
    // maximumAge: a reading up to 10 s old will do (a second tap after
    // walking a few blocks must not get the old one).
    positionOptions: { enableHighAccuracy: true, timeout: 15_000, maximumAge: 10_000 },
    trackUserLocation: false,
  });
  if (typeof control._updateCamera === "function") {
    control._updateCamera = () => {};
  } else {
    console.warn("GeolocateControl._updateCamera is gone: the control moves the camera itself");
  }
  map.addControl(control);
  // Whether the reading being waited for was asked by `locate`. A tap
  // while it's pending shares its fate (the first answer clears it).
  let fromLoad = false;
  control.on("geolocate", (position) => {
    const how = { fromLoad };
    fromLoad = false;
    onLocate({ lon: position.coords.longitude, lat: position.coords.latitude }, how);
  });
  control.on("error", (error) => {
    fromLoad = false;
    console.warn("Couldn't find your location:", error.message);
  });
  return () => {
    fromLoad = true;
    if (control.trigger()) {
      return true;
    }
    fromLoad = false;
    return false;
  };
}

/**
 * Move the camera to a location (animated), clear of the sheet: zoomed to
 * `LOCATION_ZOOM`, or kept if already closer.
 *
 * `offset`, not `padding`: padding on a camera move stays on the map and
 * would shift every later move.
 *
 * @param {maplibregl.Map} map
 * @param {{lon: number, lat: number}} point
 * @param {number} [coverBottom] pixels hidden at the map's bottom
 */
export function showLocation(map, point, coverBottom = 0) {
  map.easeTo({
    center: [point.lon, point.lat],
    zoom: Math.max(map.getZoom(), LOCATION_ZOOM),
    offset: [0, -coverBottom / 2],
  });
}

/** The closest the camera zooms when framing detours: a short detour
 * (or one point) would otherwise fill the screen. */
const DETOUR_MAX_ZOOM = 16;

/**
 * Move the camera to some detours (animated), clear of the sheet, no
 * closer than `DETOUR_MAX_ZOOM`.
 *
 * @param {maplibregl.Map} map
 * @param {[[number, number], [number, number]]} bounds from `detourBounds`
 * @param {number} [coverBottom] pixels hidden at the map's bottom
 */
export function fitDetours(map, bounds, coverBottom = 0) {
  map.fitBounds(bounds, { padding: fitPadding(coverBottom), maxZoom: DETOUR_MAX_ZOOM });
}

/**
 * The map key, top left (a MapLibre control, so the map places it on
 * every screen size): only rows for what the current view draws
 * (`legendRows`), redrawn as the map zooms and when a route is focused.
 * A `<details>`: its "Map key" summary opens and closes it; `open` says
 * how it starts (open on wide screens, closed on phones, where it would
 * cover much of the map).
 *
 * @param {maplibregl.Map} map
 * @param {{open: boolean}} options
 * @returns {{showLegendFor: (route: object | null) => void}}
 *   `showLegendFor`: the focused route's routes.json entry, or null
 */
export function addLegend(map, { open }) {
  const legend = element("details", "maplibregl-ctrl legend");
  legend.open = open;
  legend.append(element("summary", undefined, "Map key"));
  const rows = element("div", "legend-rows");
  legend.append(rows);
  let focused = null;
  let closures = false;
  const render = () => {
    const view = {
      focused: focused !== null,
      zoom: map.getZoom(),
      detailZoom: MARKER_ZOOM,
      stopZoom: STOP_ZOOM,
      closures,
    };
    rows.replaceChildren(
      ...legendRows(view).map(({ kind, text }) => {
        const item = element("div", "legend-row");
        const swatch = element("span", `legend-swatch legend-${kind}`);
        swatch.setAttribute("aria-hidden", "true");
        item.append(swatch, element("span", undefined, text));
        return item;
      }),
    );
    // The focused route's swatches take its color (app.css).
    legend.style.setProperty("--route-color", focused?.color ?? FALLBACK_COLOR);
  };
  // Only when the rows can change: crossing a zoom threshold.
  let band = null;
  map.on("zoom", () => {
    const zoom = map.getZoom();
    const now = [MARKER_ZOOM, STOP_ZOOM].filter((threshold) => zoom >= threshold).length;
    if (now !== band) {
      band = now;
      render();
    }
  });
  render();
  map.addControl(
    {
      onAdd: () => legend,
      onRemove: () => legend.remove(),
    },
    "top-left",
  );
  return {
    /**
     * The rows for a view: the overview (`route` null) or a focused route,
     * and whether the map draws a closed stop there (`showsClosure`).
     *
     * @param {object | null} route
     * @param {boolean} [shown] a closed stop is drawn
     */
    showLegendFor(route, shown = false) {
      focused = route;
      closures = shown;
      render();
    },
  };
}

/**
 * Move the camera to a route's lines (animated), clear of the sheet. A
 * route without shapes (`bounds` null) leaves the camera where it is.
 *
 * @param {maplibregl.Map} map
 * @param {object} route a routes.json entry
 * @param {number} [coverBottom] pixels hidden at the map's bottom
 */
export function fitRoute(map, route, coverBottom = 0) {
  if (route.bounds !== null) {
    map.fitBounds(route.bounds, { padding: fitPadding(coverBottom) });
  }
}

/**
 * The chooser's content: one button per choice (route badge + text).
 *
 * Route choices are labelled at once; detour choices say "Loading…"
 * until their route's detail file arrives (one fetch per route, cached by
 * `loadDetail`), then show the card headline.
 *
 * @param {{key: string, detour: string | null}[]} choices from `clickChoices`
 * @param {Map<string, object>} routesByKey routes.json by key
 * @param {(key: string) => Promise<object>} loadDetail
 * @param {(choice: {key: string, detour: string | null}) => void} onPick
 * @returns {HTMLElement}
 */
function chooserContent(choices, routesByKey, loadDetail, onPick) {
  const list = element("div", "chooser");
  for (const choice of choices) {
    const route = routesByKey.get(choice.key);
    const text = element("span", "name", choiceText(choice, route, null));
    const button = element("button", "chooser-choice");
    button.type = "button";
    button.append(routeBadge(route), text);
    button.addEventListener("click", () => onPick(choice));
    list.append(button);
    if (choice.detour !== null) {
      loadDetail(choice.key)
        .then((detail) => {
          text.textContent = choiceText(choice, route, detail);
        })
        .catch((err) => {
          console.error(err);
          text.textContent = loadErrorText(err, "This route's detours");
        });
    }
  }
  return list;
}

/**
 * A stop's popup (`stopText`): its name, then a line each for its ID and
 * wheelchair access.
 *
 * @param {object} properties a stop feature's (`stopCollection`)
 * @returns {HTMLElement}
 */
function stopContent(properties) {
  const { title, lines } = stopText(properties);
  const content = element("div", "stop-popup");
  content.append(
    element("div", "stop-name", title),
    ...lines.map((line) => element("div", "stop-detail", line)),
  );
  return content;
}

/**
 * Clicks on the map: focus the route clicked, or offer a chooser.
 *
 * One handler for the whole map instead of one per layer: a start dot
 * usually sits on its route line, and per-layer handlers would fire twice
 * for one click. `queryRenderedFeatures` returns every drawn feature
 * under the click; `clickChoices` turns them into choices (dots win over
 * lines). When every choice is on one route, that route is focused
 * directly (with the first choice's detour, if dots were hit). Several
 * routes get a chooser popup instead of a guess: one button per detour
 * (dots) or per route (lines). A focused route's stop, with no detour
 * dot or marker under the click (a skipped stretch or path may be),
 * opens its own popup instead. Also a pointer cursor over anything
 * clickable.
 *
 * @param {maplibregl.Map} map
 * @param {object[]} routes routes.json
 * @param {(key: string) => Promise<object>} loadDetail
 * @param {(key: string, detour: string | null) => void} onFocus
 */
export function addClickHandler(map, routes, loadDetail, onFocus) {
  const routesByKey = new Map(routes.map((route) => [route.key, route]));
  let popup = null;

  map.on("click", (event) => {
    popup?.remove();
    // A skipped stretch or a path is a detour too (key + source_key): it
    // counts as a dot, selecting its detour.
    const dots = map.queryRenderedFeatures(event.point, {
      layers: [
        MARKER_LAYER,
        STARTS_LAYER,
        CLOSURES_LAYER,
        REJOIN_LAYER,
        SKIPPED_LAYER,
        PATH_LAYER,
      ],
    });
    // A stop (focused only) shows its popup unless a detour's own dot is
    // under the click: a tap on it means the stop, not the line beneath,
    // and a bypassed stop always sits on its detour's skipped stretch.
    const onDot = dots.some((dot) => !DETOUR_LINE_LAYERS.has(dot.layer.id));
    const [stop] = onDot ? [] : map.queryRenderedFeatures(event.point, { layers: [STOPS_LAYER] });
    if (stop !== undefined) {
      popup = new maplibregl.Popup({ maxWidth: "260px" })
        .setLngLat(stop.geometry.coordinates)
        .setDOMContent(stopContent(stop.properties))
        .addTo(map);
      return;
    }
    const lines =
      dots.length > 0
        ? []
        : map.queryRenderedFeatures(event.point, { layers: [DETOURED_LAYER, NETWORK_LAYER] });
    const choices = clickChoices(dots, lines);
    if (choices.length === 0) {
      return;
    }
    if (new Set(choices.map((choice) => choice.key)).size === 1) {
      onFocus(choices[0].key, choices[0].detour);
      return;
    }
    const pick = (choice) => {
      popup.remove();
      onFocus(choice.key, choice.detour);
    };
    popup = new maplibregl.Popup({ maxWidth: "320px" })
      .setLngLat(event.lngLat)
      .setDOMContent(chooserContent(choices, routesByKey, loadDetail, pick))
      .addTo(map);
  });

  for (const layerId of [
    NETWORK_LAYER,
    DETOURED_LAYER,
    STOPS_LAYER,
    SKIPPED_LAYER,
    PATH_LAYER,
    REJOIN_LAYER,
    STARTS_LAYER,
    CLOSURES_LAYER,
    MARKER_LAYER,
  ]) {
    map.on("mouseenter", layerId, () => {
      map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", layerId, () => {
      map.getCanvas().style.cursor = "";
    });
  }
}
