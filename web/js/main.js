// Page bootstrap: build the map, load the data, then wire the state
// (state.js) to the map (mapview.js), the sidebar (sidebar.js) and the URL.
//
// Loaded by index.html as a module, after maplibre-gl.js (so the global
// `maplibregl` exists for mapview.js).

import { loadSite, routeDetailLoader } from "./data.js";
import {
  detourBounds,
  inEffectKeys,
  isInEffect,
  rejoinCollection,
  sameKeys,
  showsClosure,
  stopCollection,
} from "./detours.js";
import {
  focusAnnouncement,
  loadErrorText,
  shareData,
  statusLine,
} from "./format.js";
import { wireFreshness } from "./freshness.js";
import { wireHistory } from "./history.js";
import {
  addClickHandler,
  addLegend,
  addLocate,
  addOverviewLayers,
  createMap,
  fitPadding,
  fitDetours,
  fitRoute,
  mapLoaded,
  showLocation,
} from "./mapview.js";
import {
  detouredRoutes,
  groupByMode,
  routeMarkers,
  routesBounds,
  searchRoutes,
  timingCounts,
  visibleRoutes,
} from "./routes.js";
import { SHEET_STOPS, sheetPx } from "./sheet.js";
import { wireSheet } from "./sheetview.js";
import {
  autoLocateOutcome,
  mayAskForLocation,
  nearCache,
  nearbyRows,
  routesNear,
} from "./near.js";
import {
  NEAR_SHOWN,
  createModeChips,
  createModesButton,
  createSavedBar,
  renderRouteList,
  renderRoutePanel,
} from "./sidebar.js";
import { formatSaved, initialSaved, savedFilter, savedOnly } from "./saved.js";
import { share } from "./share.js";
import { createState, toggledDetour } from "./state.js";

/** How often `now` moves on, so detours become active/ended on screen. */
const NOW_REFRESH_MS = 60_000;

/** Where the sidebar becomes a bottom sheet; the same width as app.css. */
const NARROW = window.matchMedia("(max-width: 699px)");

/** A screen too short for the map key to start open (a phone sideways). */
const SHORT = window.matchMedia("(max-height: 500px)");

/**
 * Show a short status line on the page.
 *
 * @param {string} message
 */
function showStatus(message) {
  // textContent (not innerHTML) so the message can't inject markup.
  document.getElementById("status").textContent = message;
}

/**
 * Show why the page didn't load: a rider's line on the page, the details
 * in the console.
 *
 * @param {unknown} err
 * @param {string} [subject] what didn't load, as `loadErrorText` takes it
 */
function showError(err, subject) {
  console.error(err);
  document.getElementById("error").textContent = loadErrorText(err, subject);
}

/** Where the browser keeps the saved routes, as `formatSaved` writes them. */
const SAVED_STORAGE_KEY = "septa-detours:saved";

/**
 * The saved routes the browser kept, or null: none kept, or storage
 * blocked (private browsing, site data off), leaving the link their only
 * home.
 *
 * @returns {string | null}
 */
function readStoredSaved() {
  try {
    return window.localStorage.getItem(SAVED_STORAGE_KEY);
  } catch {
    return null;
  }
}

/**
 * Keep the saved routes in the browser; "" (none saved) removes them.
 * Blocked storage is skipped: the link still has them.
 *
 * @param {string} text `formatSaved`'s query string
 */
function storeSaved(text) {
  try {
    if (text === "") {
      window.localStorage.removeItem(SAVED_STORAGE_KEY);
    } else {
      window.localStorage.setItem(SAVED_STORAGE_KEY, text);
    }
  } catch {
    console.warn("Couldn't keep the saved routes in this browser");
  }
}

/** Build the map, load the data, draw it, and wire up the page. */
async function main() {
  const map = createMap("map"); // the id of the <div>

  // The style and the data load in parallel. Everything below draws on
  // the map or is wired to it, so a basemap that fails stops the page at
  // its banner.
  const [mapReady, site] = await Promise.all([
    mapLoaded(map).then(
      () => true,
      (err) => {
        showError(err, "The map");
        return false;
      },
    ),
    loadSite(),
  ]);
  if (!mapReady) {
    return;
  }
  const routesByKey = new Map(site.routes.map((route) => [route.key, route]));
  const loadDetail = routeDetailLoader(site.status.generated_at);

  const { showFocus, setInEffect, setSavedRoutes, setMarkers, setHoveredDot, setSelectedDot } =
    addOverviewLayers(map, site);
  // The locate button: the location goes to the store (the "Near you"
  // group reads it), and the camera, clear of the sheet. One found on load
  // (`locate`, at the end) only where `autoLocateOutcome` says.
  const locate = addLocate(map, (point, { fromLoad }) => {
    const { keep, move } = fromLoad
      ? autoLocateOutcome({
          nearCount: routesNear(site.network, point).length,
          focus: store.get().focus,
        })
      : { keep: true, move: true };
    if (keep) {
      store.setLocation(point);
    }
    if (move) {
      showLocation(map, point, coverBottom());
    }
  });
  // The map key starts open only where there's room for it: not on phones
  // (the sheet), nor on a short screen (a phone turned sideways), where it
  // hides a third of the map.
  const { showLegendFor } = addLegend(map, { open: !NARROW.matches && !SHORT.matches });
  showStatus(statusLine(site.status));

  // The catalog's mode order (as the export wrote it), for the chips and
  // the list's groups: search ranking must not reorder the groups.
  const modeOrder = groupByMode(site.routes).map((group) => group.mode);
  const store = createState({
    modes: modeOrder,
    now: new Date(),
    saved: initialSaved(window.location.search, readStoredSaved(), site.routes),
  });
  // The browser keeps the last saved routes used, a bookmark's included,
  // so a visit without the link opens on them.
  const keepSaved = ({ saved }) => {
    const text = formatSaved("", saved, site.routes);
    if (text !== (readStoredSaved() ?? "")) {
      storeSaved(text);
    }
  };
  keepSaved(store.get());
  const showStale = wireFreshness(
    site.status,
    { stale: document.getElementById("stale"), update: document.getElementById("update") },
    () => store.get().now,
  );

  // The map draws only detours in effect, by the page's clock: every
  // detour feature carries its dates and hours.
  const detourFeatures = [
    ...site.starts.features,
    ...site.skipped.features,
    ...site.paths.features,
  ];
  // The map key follows what's drawn: "Stop closed" only when a closed
  // stop is, so it's redone when the focus, the saved routes or the clock
  // changes it. `effectKeys`: the detours in effect as drawn, null until
  // the first draw.
  let effectKeys = null;
  const updateLegend = ({ focus, saved, showAll }) => {
    showLegendFor(
      focus === null ? null : routesByKey.get(focus),
      showsClosure(
        site.starts.features,
        effectKeys,
        focus === null ? savedOnly(saved, showAll) : new Set([focus]),
      ),
    );
  };
  // Redrawn only when a detour starts or stops being in effect: the clock
  // moves every minute, the set rarely.
  const showInEffect = (now) => {
    const keys = inEffectKeys(detourFeatures, now);
    if (effectKeys !== null && sameKeys(keys, effectKeys)) {
      return;
    }
    effectKeys = keys;
    setInEffect(effectKeys);
    setMarkers(routeMarkers(site.starts.features, effectKeys, site.routes));
    updateLegend(store.get());
  };
  // The overview draws only the saved routes while they filter the list.
  const showSaved = (state) => {
    setSavedRoutes(savedOnly(state.saved, state.showAll));
    updateLegend(state);
  };
  // In this order: the legend reads `effectKeys`.
  showInEffect(store.get().now);
  showSaved(store.get());

  // --- The mobile sheet -----------------------------------------------------

  // Pixels the sheet hides at the map's bottom: 0 on wide screens.
  const coverBottom = () =>
    NARROW.matches ? sheetPx(store.get().sheet, window.innerHeight) : 0;
  const applySheet = wireSheet(store, {
    sidebar: document.getElementById("sidebar"),
    handle: document.getElementById("sheet-handle"),
    grips: [document.getElementById("sheet-handle"), document.getElementById("status")],
    narrow: NARROW,
  });

  // Zoom to the detoured routes (of the saved ones, while they filter);
  // with none, to all those routes. No bounds at all (no shapes) leaves
  // the map on Philadelphia. Before the hash is read, so a shared route
  // link then moves on to its route.
  const listed = savedFilter(site.routes, store.get().saved, store.get().showAll);
  const bounds = routesBounds(detouredRoutes(listed)) ?? routesBounds(listed);
  if (bounds !== null) {
    map.fitBounds(bounds, { padding: fitPadding(coverBottom()), duration: 0 });
  }

  // --- The overview's list -------------------------------------------------

  const browseElement = document.getElementById("browse");
  const listElement = document.getElementById("route-list");
  const updateChips = createModeChips(
    document.getElementById("mode-chips"),
    modeOrder,
    store.toggleMode,
  );
  // Phones: the chips sit behind a "Modes" button; opening them from
  // peek raises the sheet so they show.
  const updateModesButton = createModesButton(
    document.getElementById("modes-toggle"),
    document.getElementById("mode-chips"),
    () => store.raiseSheet(SHEET_STOPS.half),
  );
  const updateSavedBar = createSavedBar(document.getElementById("saved-bar"), () =>
    store.setShowAll(!store.get().showAll),
  );
  const nearFor = nearCache(site.network);
  // Whether "Show N more" was pressed; a new location starts short again.
  let nearAll = false;
  const renderList = ({ search, modes, now, location, saved, showAll }) => {
    updateSavedBar(saved.size, showAll);
    // The saved routes, while they filter the list, are all it searches.
    const pool = savedFilter(site.routes, saved, showAll);
    // A chip is greyed when the search alone has none of its mode (the
    // other chips don't count, or switching one off would grey it).
    const searched = searchRoutes(pool, search);
    updateChips(modes, new Set(searched.map((route) => route.mode)));
    updateModesButton(modes.size, modeOrder.length);
    // "Not on the map" only in the unfiltered list: its detours have no
    // mode, and a search for "21" (or saved routes) shouldn't end with
    // route L's.
    const filtered =
      search.trim() !== "" || modes.size < modeOrder.length || pool !== site.routes;
    const shown = visibleRoutes(pool, search, modes);
    renderRouteList(listElement, {
      routes: shown,
      near: location === null ? null : nearbyRows(nearFor(location), shown),
      nearAll,
      saved,
      now,
      modeOrder,
      emptyText: modes.size === 0 ? "No modes selected." : "No routes match.",
      unmatched: filtered ? [] : site.status.unmatched,
    });
  };
  // "input" fires on every keystroke, and on the clear button / Escape.
  const searchElement = document.getElementById("search");
  searchElement.addEventListener("input", (event) => {
    store.setSearch(event.target.value);
  });
  // Typing on a phone: the keyboard takes half the screen, so the sheet
  // goes full. Harmless on wide screens (no sheet there).
  searchElement.addEventListener("focus", () => store.raiseSheet(SHEET_STOPS.full));
  // One listener for every row (rows are rebuilt on each render).
  listElement.addEventListener("click", (event) => {
    if (event.target.closest(".near-more") !== null) {
      nearAll = true;
      renderList(store.get());
      // The button is gone: keep the keyboard in the list, on the next row.
      listElement
        .querySelectorAll('.route-section[data-section="Near you"] .route-row')
        [NEAR_SHOWN]?.focus({ preventScroll: true });
      return;
    }
    const star = event.target.closest(".row-star");
    if (star !== null) {
      store.toggleSaved(star.dataset.key);
      return;
    }
    const row = event.target.closest(".route-row");
    if (row !== null) {
      store.focus(row.dataset.key);
    }
  });

  // --- The focused route ---------------------------------------------------

  const panelElement = document.getElementById("route-panel");
  // The focused route's detail file as it loads: `detail` and `error`
  // stay null while loading. Kept outside the store: it's data, not a
  // choice the rider made.
  let loaded = { key: null, detail: null, error: null };
  const renderFocus = (state) => {
    const detail = loaded.key === state.focus ? loaded.detail : null;
    const color = routesByKey.get(state.focus)?.color ?? null;
    const rejoins = detail === null ? null : rejoinCollection(detail, color, state.now);
    const stops = detail === null ? null : stopCollection(detail, color, state.now);
    showFocus(state.focus === null ? null : { key: state.focus, detail, rejoins, stops });
    if (state.focus !== null) {
      renderRoutePanel(panelElement, {
        route: routesByKey.get(state.focus),
        detail,
        error: loaded.key === state.focus ? loaded.error : null,
        now: state.now,
        selectedDetour: state.selectedDetour,
        onBack: () => leaveRoute(),
        onWholeRoute: () => fitRoute(map, routesByKey.get(store.get().focus), coverBottom()),
        onShare: shareRoute,
        saved: state.saved.has(state.focus),
        onSave: () => store.toggleSaved(store.get().focus),
      });
    }
  };
  // The route's link without the rider's saved routes: they're the
  // sharer's own, not the route's.
  const shareRoute = () => {
    const url = new URL(window.location.href);
    url.search = formatSaved(url.search, new Set(), site.routes);
    return share(shareData(routesByKey.get(store.get().focus), url.href), navigator);
  };
  const startLoading = (key) => {
    loaded = { key, detail: null, error: null };
    loadDetail(key)
      .then((detail) => {
        loaded = { key, detail, error: null };
      })
      .catch((err) => {
        console.error(err);
        loaded = { key, detail: null, error: loadErrorText(err, "This route's detours") };
      })
      .finally(() => {
        // Dropped if the rider has moved on to another route meanwhile.
        if (store.get().focus === key) {
          renderFocus(store.get());
          frameFocus(store.get());
          scrollToSelected(store.get()); // a shared link's detour
        }
      });
  };
  // The selected detour's card, scrolled into view only as far as needed
  // ("nearest": a card already in view, e.g. the one clicked, stays put).
  // Twins share a source_key; the first is enough.
  const scrollToSelected = ({ selectedDetour }) => {
    if (selectedDetour !== null) {
      panelElement
        .querySelector(`.detour-card[data-source-key="${CSS.escape(selectedDetour)}"]`)
        ?.scrollIntoView({ block: "nearest" });
    }
  };
  // The focused route's detours, from its detail file (dots carry no
  // detour data); [] while it loads. Twins share a source_key: both count.
  const focusedDetours = (focus) => (loaded.key === focus ? loaded.detail : null)?.detours ?? [];
  const selectedDetours = ({ focus, selectedDetour }) =>
    focusedDetours(focus).filter((d) => d.source_key === selectedDetour);
  // The camera when a route's detail arrives: the selected detour (a
  // shared link), else the detours in effect, else the whole route (none
  // in effect, none placed, or the detail didn't load).
  const frameFocus = (state) => {
    const inEffect = focusedDetours(state.focus).filter((d) =>
      isInEffect(d.start, d.end, state.now, d.hours),
    );
    const bounds = detourBounds(selectedDetours(state)) ?? detourBounds(inEffect);
    if (bounds !== null) {
      fitDetours(map, bounds, coverBottom());
    } else {
      fitRoute(map, routesByKey.get(state.focus), coverBottom());
    }
  };
  // A new selection on the same route: the camera to that detour. An
  // unplaced one (no geometry) leaves the camera where it is.
  const zoomToSelected = (state) => {
    const bounds = detourBounds(selectedDetours(state));
    if (bounds !== null) {
      fitDetours(map, bounds, coverBottom());
    }
  };
  // Cards: one listener each for the whole panel (cards are rebuilt on
  // each render). A click anywhere on a card selects it, except inside
  // its "Parser notes", which only opens and closes them. On the
  // selected card it unselects it, and the camera goes back to the whole
  // route (only here: other ways of clearing a selection leave it).
  // Inside "Original alert" a click only selects: opening it, or a tap
  // on its text, mustn't unselect the card being read.
  panelElement.addEventListener("click", (event) => {
    const card = event.target.closest(".detour-card");
    if (card !== null && event.target.closest(".issues") === null) {
      const { focus, selectedDetour } = store.get();
      const key = card.dataset.sourceKey;
      const next =
        event.target.closest(".original") === null ? toggledDetour(selectedDetour, key) : key;
      store.focus(focus, next);
      if (next === null) {
        fitRoute(map, routesByKey.get(focus), coverBottom());
      }
    }
  });
  panelElement.addEventListener("mouseover", (event) => {
    setHoveredDot(event.target.closest(".detour-card")?.dataset.sourceKey ?? null);
  });
  panelElement.addEventListener("mouseleave", () => setHoveredDot(null));
  addClickHandler(map, site.routes, loadDetail, store.focus);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && store.get().focus !== null) {
      leaveRoute();
    }
  });

  // --- The URL hash ---------------------------------------------------------

  const { readHash, writeHash, writeSearch, leaveRoute } = wireHistory(store, site.routes);

  // --- State -> everything --------------------------------------------------

  const announceElement = document.getElementById("announce");
  // The route the panel showed before this change, to return keyboard
  // focus to its row when leaving it.
  let shownFocus = null;

  store.subscribe((state, changed) => {
    // Before the panel is hidden: was the keyboard in it?
    const keyboardInPanel = panelElement.contains(document.activeElement);
    if (changed.has("sheet")) {
      applySheet(state);
    }
    if (changed.has("focus") || changed.has("selectedDetour")) {
      writeHash(state, changed);
    }
    if (changed.has("saved")) {
      writeSearch();
      keepSaved(state);
    }
    if (changed.has("saved") || changed.has("showAll")) {
      showSaved(state);
    }
    if (changed.has("focus")) {
      browseElement.hidden = state.focus !== null;
      panelElement.hidden = state.focus === null;
      // The hovered card is gone (removed cards fire no mouseleave).
      setHoveredDot(null);
      updateLegend(state);
      if (state.focus !== null) {
        // The camera moves when the detail arrives (frameFocus).
        startLoading(state.focus);
      }
    }
    // The list only while it's shown; returning to it redraws it.
    if (
      state.focus === null &&
      ["focus", "search", "modes", "now", "location", "saved", "showAll"].some((key) =>
        changed.has(key),
      )
    ) {
      if (changed.has("location")) {
        nearAll = false;
      }
      renderList(state);
      if (changed.has("location")) {
        listElement.scrollTop = 0; // "Near you" is at the top
      }
    }
    // The clock moves only a focused route's timings, rejoin dots and
    // bypassed stops: on
    // the overview a tick leaves this alone (`showInEffect` redraws what
    // the clock changes there).
    if (
      ["focus", "selectedDetour", "saved"].some((key) => changed.has(key)) ||
      (changed.has("now") && state.focus !== null)
    ) {
      renderFocus(state);
    }
    if (changed.has("now")) {
      showInEffect(state.now);
      showStale(state.now);
    }
    if (changed.has("focus")) {
      const route = state.focus === null ? null : routesByKey.get(state.focus);
      announceElement.textContent = focusAnnouncement(
        route,
        route === null ? undefined : timingCounts(route, state.now),
      );
      if (state.focus !== null) {
        // Keyboard users land at the panel's start; the title isn't a
        // Tab stop, so Tab then reaches Back and the cards.
        document.getElementById("route-panel-title").focus({ preventScroll: true });
      } else if (keyboardInPanel) {
        // Back (button, Escape, or browser): to the route's row, or the
        // search box when the filters hide it. Not the search box on a
        // phone: focusing it raises the sheet to full.
        const row = listElement.querySelector(
          `.route-row[data-key="${CSS.escape(shownFocus)}"]`,
        );
        if (row !== null) {
          row.focus();
        } else if (!NARROW.matches) {
          searchElement.focus();
        }
      }
      shownFocus = state.focus;
    }
    if (changed.has("selectedDetour")) {
      setSelectedDot(state.selectedDetour);
      scrollToSelected(state);
      // A new route frames itself when its detail arrives (frameFocus).
      if (!changed.has("focus") && state.selectedDetour !== null) {
        zoomToSelected(state);
      }
    }
  });

  renderList(store.get());
  readHash();
  setInterval(() => store.setNow(new Date()), NOW_REFRESH_MS);

  // Ask for the location on every load, unless it was refused: then the
  // browser wouldn't ask, only fail. Last, so a shared route link is open
  // before the answer is weighed.
  if ((await mayAskForLocation(navigator.permissions)) && !locate()) {
    console.warn("The locate button wasn't ready; no location asked on load");
  }
}

// Any failure shows on the page, not only in the console.
main().catch(showError);
