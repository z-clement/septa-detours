// The page's state: one object, changed only through the actions here,
// which then tell subscribers what changed. Plus the URL hash that
// mirrors the focused route and selected detour.
//
// PURE: no DOM, no `maplibregl`, no fetch (main.js reads and writes
// `location.hash`; this module only parses and formats it).

import { SHEET_START, SHEET_STOPS, nextStop } from "./sheet.js";

/**
 * @typedef {object} State
 * @property {string | null} focus the focused route's key, or null (overview)
 * @property {string | null} selectedDetour a detour's `source_key`; only
 *   with a focused route
 * @property {string} search the search box's text
 * @property {ReadonlySet<string>} modes the modes switched on
 * @property {Date} now the time detour timing is computed at
 * @property {{lon: number, lat: number} | null} location where the rider
 *   is, once they've asked (the locate button); null until then
 * @property {ReadonlySet<string>} saved the saved routes' keys (saved.js)
 * @property {boolean} showAll the list shows every route, not only the
 *   saved ones
 * @property {number} sheet the mobile bottom sheet's height, a fraction of
 *   the viewport's (sheet.js); kept on wide screens too, where it does
 *   nothing
 */

/**
 * Create the page's state store.
 *
 * Each snapshot from `get()` is frozen and never changed afterwards (an
 * action builds a new one; `modes` is a new Set each time), so a
 * subscriber can keep the previous snapshot to compare. Listeners get the
 * new state and the set of keys that changed; an action that changes
 * nothing notifies no one.
 *
 * @param {{modes: Iterable<string>, now: Date, saved?: Iterable<string>}} initial
 *   every mode starts on, and the saved routes (none by default) filter
 *   the list; no route focused, blank search, no location, the sheet at
 *   `SHEET_START`. With none saved, `showAll` starts on: routes saved
 *   during the visit don't shrink the list the rider is picking them from
 * @returns {{
 *   get: () => State,
 *   subscribe: (listener: (state: State, changed: Set<string>) => void) => () => void,
 *   focus: (key: string | null, detour?: string | null) => void,
 *   setSearch: (text: string) => void,
 *   toggleMode: (mode: string) => void,
 *   setNow: (now: Date) => void,
 *   setLocation: (point: {lon: number, lat: number}) => void,
 *   toggleSaved: (key: string) => void,
 *   setShowAll: (on: boolean) => void,
 *   cycleSheet: (viewportHeight: number) => void,
 *   raiseSheet: (atLeast: number) => void,
 *   setSheet: (fraction: number) => void,
 * }}
 */
export function createState({ modes, now, saved = [] }) {
  const savedSet = new Set(saved);
  let state = Object.freeze({
    focus: null,
    selectedDetour: null,
    search: "",
    modes: new Set(modes),
    now,
    location: null,
    saved: savedSet,
    showAll: savedSet.size === 0,
    sheet: SHEET_START,
  });
  const listeners = new Set();

  /** Apply `changes`, then notify with the keys whose values differ. */
  const update = (changes) => {
    const changed = new Set(
      Object.keys(changes).filter((key) => !Object.is(changes[key], state[key])),
    );
    if (changed.size === 0) {
      return;
    }
    state = Object.freeze({ ...state, ...changes });
    for (const listener of listeners) {
      listener(state, changed);
    }
  };

  return {
    get: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    // Focus a route (null: back to the overview), optionally selecting one
    // of its detours. No route means no detour: a detour is only ever
    // selected on its focused route. A route raises the mobile sheet to
    // at least half, so its panel shows; in the same update, so no
    // listener ever sees the focus without the sheet. Back leaves the
    // sheet as it is.
    focus(key, detour = null) {
      if (key === null) {
        update({ focus: null, selectedDetour: null });
      } else {
        update({
          focus: key,
          selectedDetour: detour,
          sheet: Math.max(state.sheet, SHEET_STOPS.half),
        });
      }
    },
    setSearch(text) {
      update({ search: text });
    },
    toggleMode(mode) {
      const modes = new Set(state.modes);
      if (modes.has(mode)) {
        modes.delete(mode);
      } else {
        modes.add(mode);
      }
      update({ modes });
    },
    // Compared by time, not identity: a new Date for the same instant is
    // no change.
    setNow(date) {
      if (date.getTime() !== state.now.getTime()) {
        update({ now: date });
      }
    },
    // Compared by coordinates: the same place again (a second tap that
    // didn't move) is no change. Kept frozen, like the state.
    setLocation({ lon, lat }) {
      const now = state.location;
      if (now === null || now.lon !== lon || now.lat !== lat) {
        update({ location: Object.freeze({ lon, lat }) });
      }
    },
    // The route panel's Save button: a new Set each time, like `modes`.
    toggleSaved(key) {
      const saved = new Set(state.saved);
      if (saved.has(key)) {
        saved.delete(key);
      } else {
        saved.add(key);
      }
      update({ saved });
    },
    // The saved routes' bar: every route, or back to the saved ones.
    setShowAll(on) {
      update({ showAll: on });
    },
    // The sheet's handle: the next stop up (sheet.js's `nextStop`, which
    // compares in pixels, hence the viewport).
    cycleSheet(viewportHeight) {
      update({ sheet: nextStop(state.sheet, viewportHeight) });
    },
    // Make room for something (the search box): at least `atLeast`, a
    // `SHEET_STOPS` value; never lowers. A higher fraction is never a
    // lower height (sheet.js's `sheetPx`), so fractions compare.
    raiseSheet(atLeast) {
      update({ sheet: Math.max(state.sheet, atLeast) });
    },
    // Where a drag let go (sheet.js's `sheetFractionAt`).
    setSheet(fraction) {
      update({ sheet: fraction });
    },
  };
}

/**
 * Read the focused route and selected detour from a URL hash.
 *
 * `"#route=bus-21&detour=5d0d22dfe7d86935"`. Anything missing or empty is
 * null, and a detour without a route is ignored (it can't be selected on
 * the overview). Whether the route exists is the caller's to check.
 *
 * @param {string} hash `location.hash`, with or without the leading "#"
 * @returns {{focus: string | null, selectedDetour: string | null}}
 */
export function parseHash(hash) {
  const params = new URLSearchParams(hash.startsWith("#") ? hash.slice(1) : hash);
  // `|| null`: get() gives null when absent and "" for "route=".
  const focus = params.get("route") || null;
  const selectedDetour = focus === null ? null : params.get("detour") || null;
  return { focus, selectedDetour };
}

/**
 * The URL hash for a focused route and selected detour; "" on the overview.
 *
 * The inverse of `parseHash`, values URL-encoded.
 *
 * @param {{focus: string | null, selectedDetour: string | null}} state
 * @returns {string} e.g. "#route=bus-21&detour=5d0d22dfe7d86935", or ""
 */
export function formatHash({ focus, selectedDetour }) {
  if (focus === null) {
    return "";
  }
  const params = new URLSearchParams({ route: focus });
  if (selectedDetour !== null) {
    params.set("detour", selectedDetour);
  }
  return `#${params}`;
}

/**
 * How a change of focused route goes into the browser's history: a new
 * entry only when a route opens from the overview, so Back closes it.
 *
 * Route to route replaces the entry (Back still goes to the overview, not
 * through every route looked at), and so does closing a route: a closed
 * route is never an entry Back returns to.
 *
 * @param {string | null} from the focused route before
 * @param {string | null} to the focused route now
 * @returns {"push" | "replace"}
 */
export function historyStep(from, to) {
  return from === null && to !== null ? "push" : "replace";
}

/**
 * The detour selected after a card is clicked: the clicked one, or none
 * when it was already selected (a second click unselects it; main.js
 * then shows the whole route). The card's headline is a toggle button
 * (`aria-pressed`), so this is what it says it does.
 *
 * @param {string | null} selected the selected detour's `source_key`
 * @param {string} clicked the clicked card's `source_key`
 * @returns {string | null}
 */
export function toggledDetour(selected, clicked) {
  return clicked === selected ? null : clicked;
}
