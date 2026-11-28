// Page bootstrap: build the map, load the data, then wire the state
// (state.js) to the map (mapview.js), the sidebar (sidebar.js) and the URL.
//
// Loaded by index.html as a module, after maplibre-gl.js (so the global
// `maplibregl` exists for mapview.js).

import { isNewerExport, latestVersion, loadSite, routeDetailLoader } from "./data.js";
import {
  detourBounds,
  inEffectKeys,
  isInEffect,
  rejoinCollection,
  showsClosure,
} from "./detours.js";
import {
  focusAnnouncement,
  loadErrorText,
  shareData,
  staleNotice,
  statusLine,
} from "./format.js";
import {
  addClickHandler,
  addLegend,
  addLocate,
  addOverviewLayers,
  createMap,
  fitPadding,
  fitDetours,
  fitRoute,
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
import {
  SHEET_STOPS,
  dragVelocity,
  nextStop,
  releasedSheet,
  sheetPx,
} from "./sheet.js";
import { autoLocateOutcome, mayAskForLocation, nearbyRows, routesNear } from "./near.js";
import {
  NEAR_SHOWN,
  createModeChips,
  createModesButton,
  renderRouteList,
  renderRoutePanel,
} from "./sidebar.js";
import { createState, formatHash, historyStep, parseHash, toggledDetour } from "./state.js";

/** How often `now` moves on, so detours become active/ended on screen. */
const NOW_REFRESH_MS = 60_000;

/** How often an open page asks whether newer detours are out (the job
 * publishes every 15 minutes; a 304 when nothing changed). */
const UPDATE_CHECK_MS = 5 * 60_000;

/** Where the sidebar becomes a bottom sheet; the same width as app.css. */
const NARROW = window.matchMedia("(max-width: 699px)");

/** A screen too short for the map key to start open (a phone sideways). */
const SHORT = window.matchMedia("(max-height: 500px)");

/** The history entry of a route opened from the overview (`historyStep`). */
const OPENED_HERE = Object.freeze({ openedHere: true });

/** How far a press on the sheet's header moves before it's a drag, not a tap. */
const DRAG_MIN_PX = 6;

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
 */
function showError(err) {
  console.error(err);
  document.getElementById("error").textContent = loadErrorText(err);
}

/** Build the map, load the data, draw it, and wire up the page. */
async function main() {
  const map = createMap("map"); // the id of the <div>

  // The style loading and our data download are independent, so start both
  // and wait for both. `map.once("load")` with no callback returns a Promise.
  // Promise.all resolves to an array of results, in the order given; the
  // `[, site]` skips the first (the load event, which we don't need).
  const [, site] = await Promise.all([map.once("load"), loadSite()]);
  const routesByKey = new Map(site.routes.map((route) => [route.key, route]));
  const loadDetail = routeDetailLoader(site.status.generated_at);

  const { showFocus, setInEffect, setMarkers, setHoveredDot, setSelectedDot } =
    addOverviewLayers(map, site);
  // Open on wide screens; a closed "Map key" button on phones (U6).
  // Open where there's room for it: not on phones (the sheet), nor on a
  // short screen (a phone turned sideways), where it hides a third of
  // the map.
  // The locate button (M4): the location goes to the store (the "Near
  // you" group reads it), and the camera, clear of the sheet. One found
  // on load (`locate`, at the end) only where `autoLocateOutcome` says.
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
  const { showLegendFor } = addLegend(map, { open: !NARROW.matches && !SHORT.matches });
  showStatus(statusLine(site.status));
  const staleElement = document.getElementById("stale");
  const updateElement = document.getElementById("update");
  let updateOffered = false;
  /** The old-data banner at `now` (empty, so hidden, while fresh, or once
   * a reload to newer detours is offered). Only rewritten when the text
   * changes: the clock ticks every minute, and a screen reader may
   * announce a rewritten role="status" again. */
  const showStale = (now) => {
    const text = updateOffered ? "" : (staleNotice(site.status, now) ?? "");
    if (staleElement.textContent !== text) {
      staleElement.textContent = text;
    }
  };

  // The catalog's mode order (D8, as Python wrote it), for the chips and
  // the list's groups: search ranking must not reorder the groups.
  const modeOrder = groupByMode(site.routes).map((group) => group.mode);
  const store = createState({ modes: modeOrder, now: new Date() });
  showStale(store.get().now);

  // The map draws only detours in effect, by the page's clock (U1): every
  // detour feature carries its start and end.
  const detourFeatures = [
    ...site.starts.features,
    ...site.skipped.features,
    ...site.paths.features,
  ];
  // The map key follows what's drawn: "Stop closed" only when a closed
  // stop is (M8), so it's redone when the focus or the clock changes it.
  let effectKeys = new Set();
  const updateLegend = (focus) => {
    showLegendFor(
      focus === null ? null : routesByKey.get(focus),
      showsClosure(site.starts.features, effectKeys, focus),
    );
  };
  const showInEffect = (now) => {
    effectKeys = inEffectKeys(detourFeatures, now);
    setInEffect(effectKeys);
    setMarkers(routeMarkers(site.starts.features, effectKeys, site.routes));
    updateLegend(store.get().focus);
  };
  showInEffect(store.get().now);

  // --- The mobile sheet -----------------------------------------------------

  // Pixels the sheet hides at the map's bottom: 0 on wide screens.
  const coverBottom = () =>
    NARROW.matches ? sheetPx(store.get().sheet, window.innerHeight) : 0;
  const handle = document.getElementById("sheet-handle");
  const sidebar = document.getElementById("sidebar");
  const applySheet = ({ sheet }) => {
    const viewportHeight = window.innerHeight;
    const px = sheetPx(sheet, viewportHeight);
    const peeking = px === sheetPx(SHEET_STOPS.peek, viewportHeight);
    // app.css hides all but the status at peek.
    sidebar.dataset.sheet = peeking ? "peek" : "open";
    // On <html>: the sheet and MapLibre's bottom controls both read it.
    document.documentElement.style.setProperty("--sheet-height", `${px}px`);
    // Whether the next tap raises or lowers it.
    const raises = sheetPx(nextStop(sheet, viewportHeight), viewportHeight) > px;
    handle.setAttribute("aria-label", raises ? "Show more of the panel" : "Show less of the panel");
    handle.setAttribute("aria-expanded", String(!peeking));
  };
  applySheet(store.get());
  handle.addEventListener("click", () => {
    // A drag that started on the handle ends in a click too: not a tap.
    if (!dragJustEnded) {
      store.cycleSheet(window.innerHeight);
    }
  });

  // Dragging the sheet (mobile plan M1): from the handle or the status
  // line, not the search box (a drag there would fight typing). The sheet
  // follows the finger through `--sheet-height` alone, with no store
  // update until it's let go (sheet.js's `releasedSheet`: a flick goes
  // to the next stop, otherwise it stays). The map's fit and pan read the
  // store, so they only change then.
  let drag = null;
  let dragJustEnded = false;
  const startDrag = (event) => {
    if (!NARROW.matches || !event.isPrimary || event.button !== 0) {
      return;
    }
    drag = {
      startY: event.clientY,
      startPx: sheetPx(store.get().sheet, window.innerHeight),
      px: null, // null until it moves far enough to be a drag
      samples: [{ t: event.timeStamp, y: event.clientY }],
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const moveDrag = (event) => {
    if (drag === null) {
      return;
    }
    const rise = drag.startY - event.clientY;
    if (drag.px === null && Math.abs(rise) < DRAG_MIN_PX) {
      return; // still a tap
    }
    if (drag.px === null) {
      document.documentElement.classList.add("sheet-dragging"); // no transition
    }
    const viewportHeight = window.innerHeight;
    drag.px = sheetPx((drag.startPx + rise) / viewportHeight, viewportHeight);
    drag.samples.push({ t: event.timeStamp, y: event.clientY });
    document.documentElement.style.setProperty("--sheet-height", `${drag.px}px`);
  };
  const endDrag = (event) => {
    if (drag === null) {
      return;
    }
    const { px, samples } = drag;
    drag = null;
    if (px === null) {
      return; // a tap: the click handler has it
    }
    document.documentElement.classList.remove("sheet-dragging");
    dragJustEnded = true;
    setTimeout(() => {
      dragJustEnded = false;
    }, 0);
    // A cancelled pointer (the browser took over) has no flick.
    const velocity = event.type === "pointercancel" ? 0 : dragVelocity(samples);
    store.setSheet(releasedSheet(px, velocity, window.innerHeight));
    applySheet(store.get()); // also when it lands on the same height
  };
  for (const grip of [handle, document.getElementById("status")]) {
    grip.addEventListener("pointerdown", startDrag);
    grip.addEventListener("pointermove", moveDrag);
    grip.addEventListener("pointerup", endDrag);
    grip.addEventListener("pointercancel", endDrag);
  }
  // Heights are fractions of the viewport (rotation, the URL bar).
  window.addEventListener("resize", () => applySheet(store.get()));

  // Zoom to the detoured routes; with none, to the whole network. No
  // bounds at all (no shapes) leaves the map on Philadelphia. Before the
  // hash is read, so a shared route link then moves on to its route.
  const bounds = routesBounds(detouredRoutes(site.routes)) ?? routesBounds(site.routes);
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
  // "Near you" (M5): measured once per location, not on every render.
  let nearCache = { location: null, near: [] };
  // Whether "Show N more" was pressed; a new location starts short again.
  let nearAll = false;
  const nearFor = (location) => {
    if (nearCache.location !== location) {
      nearCache = { location, near: routesNear(site.network, location) };
    }
    return nearCache.near;
  };
  const renderList = ({ search, modes, now, location }) => {
    // A chip is greyed when the search alone has none of its mode (the
    // other chips don't count, or switching one off would grey it).
    const searched = searchRoutes(site.routes, search);
    updateChips(modes, new Set(searched.map((route) => route.mode)));
    updateModesButton(modes.size, modeOrder.length);
    // "Not on the map" only in the unfiltered list (decided): its detours
    // have no mode, and a search for "21" shouldn't end with route L's.
    const filtered = search.trim() !== "" || modes.size < modeOrder.length;
    const shown = visibleRoutes(site.routes, search, modes);
    renderRouteList(listElement, {
      routes: shown,
      near: location === null ? null : nearbyRows(nearFor(location), shown),
      nearAll,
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
  // goes full (decided). Harmless on wide screens (no sheet there).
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
    const row = event.target.closest(".route-row");
    if (row !== null) {
      store.focus(row.dataset.key);
    }
  });

  // --- The focused route ---------------------------------------------------

  const panelElement = document.getElementById("route-panel");
  // The focused route's detail file as it loads: `detail` and `error`
  // stay null while loading. Kept outside the store: it's data, not a
  // choice the page's user made.
  let loaded = { key: null, detail: null, error: null };
  const renderFocus = (state) => {
    const detail = loaded.key === state.focus ? loaded.detail : null;
    const rejoins =
      detail === null
        ? null
        : rejoinCollection(detail, routesByKey.get(state.focus)?.color ?? null, state.now);
    showFocus(state.focus === null ? null : { key: state.focus, detail, rejoins });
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
      });
    }
  };
  // The Share button (M6): the phone's share sheet where there is one;
  // otherwise, or when it fails, the link copied. A closed share sheet
  // (AbortError) is the rider's choice: nothing to say.
  const shareRoute = async () => {
    const data = shareData(routesByKey.get(store.get().focus), window.location.href);
    if (typeof navigator.share === "function") {
      try {
        await navigator.share(data);
        return null;
      } catch (err) {
        if (err.name === "AbortError") {
          return null;
        }
      }
    }
    try {
      await navigator.clipboard.writeText(data.url);
      return "Link copied";
    } catch {
      return "Couldn't copy the link";
    }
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
        // Dropped if the user has moved on to another route meanwhile.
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
  // The camera when a route's detail arrives (UI plan C1): the selected
  // detour (a shared link), else the detours in effect, else the whole
  // route (none in effect, none placed, or the detail didn't load).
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

  // --- Newer detours --------------------------------------------------------

  // The page loads its data once. An open tab asks every few minutes, and
  // whenever it's shown again (a phone's tab from yesterday), whether a
  // newer export is out, then offers a reload. Never reloads by itself:
  // the rider may be reading a card. Reloading keeps the URL hash, so the
  // focused route and detour stay.
  const checkForUpdate = () => {
    if (updateOffered) {
      return;
    }
    latestVersion()
      .then((latest) => {
        if (!updateOffered && isNewerExport(site.status.generated_at, latest)) {
          updateOffered = true;
          const reload = document.createElement("button");
          reload.type = "button";
          reload.textContent = "Reload";
          reload.addEventListener("click", () => window.location.reload());
          updateElement.replaceChildren("Newer detours are available. ", reload);
          showStale(store.get().now);
        }
      })
      // Offline, or between deploys: just ask again next time.
      .catch((err) => console.warn("Couldn't check for newer detours:", err));
  };
  setInterval(checkForUpdate, UPDATE_CHECK_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      checkForUpdate();
    }
  });

  // --- The URL hash ---------------------------------------------------------

  // Hash -> state, on load and on Back/Forward. A route this catalog
  // doesn't have (an old link) is the overview. Both events can fire for
  // one step; the second changes nothing, so it notifies no one.
  const readHash = () => {
    const { focus, selectedDetour } = parseHash(window.location.hash);
    store.focus(routesByKey.has(focus) ? focus : null, selectedDetour);
  };
  window.addEventListener("hashchange", readHash);
  window.addEventListener("popstate", readHash);
  // State -> hash (`historyStep`): a route opened from the overview is a
  // new history entry, marked `OPENED_HERE`, so Back closes it; anything
  // else replaces the current entry (keeping the mark while a route is
  // open). pushState/replaceState don't fire hashchange, so this doesn't
  // loop.
  let hashFocus = null; // the focus the history entry was last written for
  const writeHash = (state, changed) => {
    const from = hashFocus;
    hashFocus = state.focus;
    const hash = formatHash(state);
    if (hash === window.location.hash) {
      return; // Back/Forward or the first load: the entry is already there
    }
    // "" would keep the old hash; the bare path drops it.
    const url = hash === "" ? window.location.pathname + window.location.search : hash;
    if (changed.has("focus") && historyStep(from, state.focus) === "push") {
      window.history.pushState(OPENED_HERE, "", url);
    } else {
      const mark = state.focus === null ? null : window.history.state;
      window.history.replaceState(mark, "", url);
    }
  };
  // The panel's "All routes" and Escape (M2). A route the page opened has
  // the overview's entry behind it: go Back to it, so the phone's Back
  // button never reopens the route. A route the page was opened on (a
  // shared link) has none: show the overview in its place.
  const leaveRoute = () => {
    if (window.history.state?.openedHere === true) {
      window.history.back(); // popstate -> readHash -> the overview
    } else {
      store.focus(null);
    }
  };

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
    if (changed.has("focus")) {
      browseElement.hidden = state.focus !== null;
      panelElement.hidden = state.focus === null;
      // The hovered card is gone (removed cards fire no mouseleave).
      setHoveredDot(null);
      updateLegend(state.focus);
      if (state.focus !== null) {
        // The camera moves when the detail arrives (frameFocus).
        startLoading(state.focus);
      }
    }
    // The list only while it's shown; returning to it redraws it.
    if (
      state.focus === null &&
      ["focus", "search", "modes", "now", "location"].some((key) => changed.has(key))
    ) {
      if (changed.has("location")) {
        nearAll = false;
      }
      renderList(state);
      if (changed.has("location")) {
        listElement.scrollTop = 0; // "Near you" is at the top
      }
    }
    if (["focus", "selectedDetour", "now"].some((key) => changed.has(key))) {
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

  // Ask for the location on every load (decided 2026-11-28), unless it
  // was refused: then the browser wouldn't ask, only fail. Last, so a
  // shared route link is open before the answer is weighed.
  if ((await mayAskForLocation(navigator.permissions)) && !locate()) {
    console.warn("The locate button wasn't ready; no location asked on load");
  }
}

// An async function returns a Promise; an error thrown inside it becomes a
// rejection, which `.catch` turns into a visible message instead of a
// silent console-only failure.
main().catch(showError);
