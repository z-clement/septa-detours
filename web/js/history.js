// The URL hash and the browser's history: the open route (and detour) is
// in the URL, so a link can be shared, and Back closes a route opened from
// the overview. Parsing the hash and choosing push or replace are
// state.js's.

import { formatHash, historyStep, parseHash } from "./state.js";

/** The history entry of a route opened from the overview (`historyStep`). */
const OPENED_HERE = Object.freeze({ openedHere: true });

/**
 * Keep the store and the URL in step, from the hash's events on.
 *
 * Returns `readHash` (hash -> store: call it once the page is ready),
 * `writeHash` (store -> hash: call it on each change of focus or selected
 * detour, with the changed keys) and `leaveRoute` (the panel's "All
 * routes" and Escape).
 *
 * @param {ReturnType<import("./state.js").createState>} store
 * @param {(key: string | null) => boolean} isRoute whether the catalog has
 *   this route
 * @returns {{readHash: () => void,
 *   writeHash: (state: object, changed: Set<string>) => void,
 *   leaveRoute: () => void}}
 */
export function wireHistory(store, isRoute) {
  // Hash -> state, on load and on Back/Forward. A route this catalog
  // doesn't have (an old link) is the overview. Both events can fire for
  // one step; the second changes nothing, so it notifies no one.
  const readHash = () => {
    const { focus, selectedDetour } = parseHash(window.location.hash);
    store.focus(isRoute(focus) ? focus : null, selectedDetour);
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
  // The panel's "All routes" and Escape. A route the page opened has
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
  return { readHash, writeHash, leaveRoute };
}
