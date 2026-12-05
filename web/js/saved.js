// Saved routes: a rider's own routes, kept in the URL's query string
// (`?routes=21,47,L1`), so a bookmark opens on just those, and in the
// browser's storage in the same form, so a visit without the link (a
// home screen icon) has them too. The query string, not the hash: the
// hash changes with every route opened.
//
// PURE: no DOM, no `location` (main.js reads and writes the URL).

/** The query parameter that holds the saved routes. */
export const SAVED_PARAM = "routes";

/**
 * The saved routes' keys, from a URL query string.
 *
 * Names are short names separated by commas, matched ignoring case and
 * surrounding spaces. A name the catalog doesn't have (a route renamed
 * since the bookmark) is ignored, so a link with none left saves nothing.
 *
 * @param {string} search `location.search`, with or without the "?"
 * @param {object[]} routes routes.json
 * @returns {Set<string>} keys, in catalog order
 */
export function parseSaved(search, routes) {
  const value = new URLSearchParams(search).get(SAVED_PARAM);
  if (value === null) {
    return new Set();
  }
  const names = new Set(value.split(",").map((name) => name.trim().toLowerCase()));
  return new Set(
    routes.filter((route) => names.has(route.short_name.toLowerCase())).map((r) => r.key),
  );
}

/**
 * The saved routes on load: the link's when it has the parameter (even
 * empty: a link that says none means none), else the ones stored in the
 * browser.
 *
 * @param {string} search `location.search`
 * @param {string | null} stored what `formatSaved` wrote to storage, or
 *   null when there's nothing (or storage is blocked)
 * @param {object[]} routes routes.json
 * @returns {Set<string>} keys, in catalog order
 */
export function initialSaved(search, stored, routes) {
  if (new URLSearchParams(search).has(SAVED_PARAM)) {
    return parseSaved(search, routes);
  }
  return parseSaved(stored ?? "", routes);
}

/**
 * The query string with `saved` as its routes; any other parameters kept.
 *
 * Names go in catalog order, so the same routes always give the same
 * link. Commas are left unencoded (they're legal in a query), so the link
 * stays readable: "?routes=21,47,L1".
 *
 * @param {string} search the current `location.search`
 * @param {Set<string>} saved route keys
 * @param {object[]} routes routes.json
 * @returns {string} "?..." or "" when nothing is left
 */
export function formatSaved(search, saved, routes) {
  const params = new URLSearchParams(search);
  params.delete(SAVED_PARAM);
  const names = routes
    .filter((route) => saved.has(route.key))
    .map((route) => encodeURIComponent(route.short_name));
  const parts = [params.toString()];
  if (names.length > 0) {
    parts.push(`${SAVED_PARAM}=${names.join(",")}`);
  }
  const query = parts.filter((part) => part !== "").join("&");
  return query === "" ? "" : `?${query}`;
}

/**
 * The query string to write for `saved`, or null when `search` already
 * names exactly those routes, so a bookmark the rider hasn't changed
 * keeps its own spelling and order ("?routes=l1,47").
 *
 * @param {string} search the current `location.search`
 * @param {Set<string>} saved route keys
 * @param {object[]} routes routes.json
 * @returns {string | null} as `formatSaved`, or null for no change
 */
export function updatedSearch(search, saved, routes) {
  const named = parseSaved(search, routes);
  if (named.size === saved.size && [...saved].every((key) => named.has(key))) {
    return null;
  }
  return formatSaved(search, saved, routes);
}

/**
 * The saved routes' keys while they filter the list and the map (some are
 * saved and the rider hasn't pressed "Show all"), else null.
 *
 * @param {Set<string>} saved route keys
 * @param {boolean} showAll
 * @returns {Set<string> | null}
 */
export function savedOnly(saved, showAll) {
  return saved.size === 0 || showAll ? null : saved;
}

/**
 * The routes the list starts from: the saved ones while they filter it
 * (`savedOnly`), else all.
 *
 * @param {object[]} routes routes.json
 * @param {Set<string>} saved route keys
 * @param {boolean} showAll
 * @returns {object[]} in the order given; `routes` itself when not filtering
 */
export function savedFilter(routes, saved, showAll) {
  const only = savedOnly(saved, showAll);
  return only === null ? routes : routes.filter((route) => only.has(route.key));
}
