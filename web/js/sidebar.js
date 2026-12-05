// The sidebar's DOM: the route list and the route panel.
//
// Only builds elements; what goes in them comes from the PURE modules
// (routes.js, format.js), which have the tests. Text always goes in through
// `textContent`, never `innerHTML`, so names from the data can't inject markup.

import { detourState, groupByTiming } from "./detours.js";
import { element, routeBadge } from "./dom.js";
import {
  TIMING_WORDS,
  detourHeadline,
  directionSummary,
  distanceText,
  formatTime,
  hoursText,
  modeLabel,
  modesSummary,
  rejoinText,
  routeLabel,
  savedText,
  stepText,
  timingHeading,
  timingSummary,
  unmatchedSummary,
} from "./format.js";
import { detouredNow, groupByMode, timingCounts } from "./routes.js";

/**
 * One route's row: badge, long name, detour count by timing, then a star
 * that saves it.
 *
 * Two `<button>`s side by side (a button can't hold another): the row,
 * which opens the route, and the star, a toggle (`aria-pressed`). Both
 * carry `data-key` for the click handlers (main.js listens on the whole
 * list). In "Near you", the distance goes under the name.
 *
 * @param {object} route a routes.json entry
 * @param {Date} now
 * @param {Set<string>} saved the saved routes' keys
 * @param {number | null} [metres] how far away (the "Near you" rows)
 * @returns {HTMLElement}
 */
function routeRow(route, now, saved, metres = null) {
  const row = element("button", "route-row");
  row.type = "button"; // not "submit", should it ever sit in a form
  row.dataset.key = route.key;
  if (!route.has_shapes) {
    row.classList.add("no-shapes");
    row.title = "No map lines for this route";
  }

  const name = element("span", "name", route.long_name ?? "");
  if (metres !== null) {
    name.append(element("span", "distance", distanceText(metres)));
  }
  row.append(
    routeBadge(route),
    name,
    element("span", "count", timingSummary(timingCounts(route, now))),
  );
  const star = element("button", "row-star", saved.has(route.key) ? "\u2605" : "\u2606");
  star.type = "button";
  star.dataset.key = route.key;
  star.setAttribute("aria-label", `Save route ${route.short_name}`);
  star.setAttribute("aria-pressed", String(saved.has(route.key)));
  star.title = saved.has(route.key) ? "Saved" : "Save";
  const item = element("div", "route-item");
  item.append(row, star);
  return item;
}

/** The "Near you" section's title (also its `data-section`). */
const NEAR_TITLE = "Near you";

/** "Near you" rows shown before "Show N more": downtown, dozens of routes
 * are within a mile, which would bury the rest of the list. */
export const NEAR_SHOWN = 10;

/**
 * The "Near you" section: the routes within a mile, nearest first, each
 * with its distance; a line saying so when none are.
 * Past `NEAR_SHOWN`, the rest wait behind a "Show N more" button (the
 * caller keeps whether it was pressed, across rebuilds).
 *
 * @param {{route: object, metres: number}[]} rows from near.js's `nearbyRows`
 * @param {Date} now
 * @param {boolean} all every row, not just the first `NEAR_SHOWN`
 * @param {Set<string>} saved the saved routes' keys
 * @returns {HTMLElement}
 */
function nearSection(rows, now, all, saved) {
  const section = element("section", "route-section");
  section.dataset.section = NEAR_TITLE;
  section.append(element("h2", undefined, NEAR_TITLE));
  if (rows.length === 0) {
    section.append(element("p", "route-list-empty", "No routes within a mile."));
  }
  const shown = all ? rows : rows.slice(0, NEAR_SHOWN);
  section.append(...shown.map(({ route, metres }) => routeRow(route, now, saved, metres)));
  if (shown.length < rows.length) {
    const more = element("button", "near-more", `Show ${rows.length - shown.length} more`);
    more.type = "button";
    section.append(more);
  }
  return section;
}

/**
 * A titled list of route rows.
 *
 * @param {string} title
 * @param {object[]} routes routes.json entries, in display order
 * @param {Date} now
 * @param {Set<string>} saved the saved routes' keys
 * @returns {HTMLElement}
 */
function routeSection(title, routes, now, saved) {
  const section = element("section", "route-section");
  section.dataset.section = title;
  section.append(
    element("h2", undefined, title),
    ...routes.map((route) => routeRow(route, now, saved)),
  );
  return section;
}

/**
 * The "Not on the map" section: detours whose route isn't in GTFS.
 *
 * Each is a `<details>`: one summary line plus its timing word, opening
 * to its times, reason and the raw message (no JS needed to toggle).
 *
 * @param {object[]} detours `status.unmatched`
 * @param {Date} now
 * @returns {HTMLElement}
 */
function unmatchedSection(detours, now) {
  const section = element("section", "route-section");
  section.append(
    element("h2", undefined, "Not on the map"),
    element(
      "p",
      "unmatched-note",
      "Their route isn't in SEPTA's GTFS (often a pre-2025 route name).",
    ),
  );
  for (const detour of detours) {
    const item = element("details", "unmatched");
    item.dataset.sourceKey = detour.source_key;
    const summary = element("summary");
    summary.append(
      element("span", "name", unmatchedSummary(detour)),
      element(
        "span",
        "count",
        TIMING_WORDS[detourState(detour.start, detour.end, detour.hours, now)],
      ),
    );
    item.append(
      summary,
      element("p", undefined, `${formatTime(detour.start)} to ${formatTime(detour.end)}`),
      element("p", undefined, `Reason: ${detour.reason ?? "(none given)"}`),
      element("p", "message", detour.message),
    );
    section.append(item);
  }
  return section;
}

/**
 * A selector that finds `active` again in a rebuilt list, or null.
 *
 * A route row or its star by its section and route (a route can be in
 * two sections); a "Not on the map" item's summary by its detour.
 * Anything else isn't restored.
 *
 * @param {Element} active the focused element, inside the list
 * @returns {string | null}
 */
function focusSelector(active) {
  const button = active.closest(".route-row, .row-star");
  if (button !== null) {
    const section = button.closest(".route-section").dataset.section;
    const kind = button.classList.contains("row-star") ? "row-star" : "route-row";
    return (
      `.route-section[data-section="${CSS.escape(section)}"] ` +
      `.${kind}[data-key="${CSS.escape(button.dataset.key)}"]`
    );
  }
  const item = active.closest("details.unmatched");
  if (item !== null && active.tagName === "SUMMARY") {
    return `details.unmatched[data-source-key="${CSS.escape(item.dataset.sourceKey)}"] > summary`;
  }
  return null;
}

/**
 * Draw the route list into `container`, replacing what was there.
 *
 * "Near you" first once the rider's location is known (`near` not null),
 * then "Detoured now" (left out when no detour is active), then every
 * route grouped by mode, groups in `modeOrder`. A route in "Detoured now"
 * is also in its group. Rebuilt whole on every call: a few hundred rows
 * is cheap, and it avoids patching. Draws whatever routes it's given, in their
 * order: filtering and ranking are the caller's. No routes shows
 * `emptyText` instead. Unmatched detours, when any are given, come last
 * in "Not on the map" (the caller passes none while filtering).
 *
 * What the rebuild would lose is carried over: opened "Not on the map"
 * items stay open, and a focused row keeps keyboard focus (found again by
 * section and route, since a route can be in two sections).
 *
 * @param {HTMLElement} container
 * @param {object} view
 * @param {object[]} view.routes routes.json entries to show, in order
 * @param {Date} view.now
 * @param {string[]} view.modeOrder the catalog's mode order
 * @param {string} view.emptyText shown when `routes` is empty
 * @param {object[]} view.unmatched `status.unmatched` detours to list
 * @param {{route: object, metres: number}[] | null} view.near the "Near
 *   you" rows (near.js's `nearbyRows`), or null before the rider asks
 * @param {boolean} [view.nearAll] show every "Near you" row (its "Show N
 *   more" button, `.near-more`, was pressed: main.js listens)
 * @param {Set<string>} view.saved the saved routes' keys, for the rows'
 *   stars (`.row-star`: main.js listens)
 */
export function renderRouteList(
  container,
  { routes, now, modeOrder, emptyText, unmatched, near, nearAll = false, saved },
) {
  const opened = new Set(
    [...container.querySelectorAll("details.unmatched[open]")].map((d) => d.dataset.sourceKey),
  );
  const focused = container.contains(document.activeElement)
    ? focusSelector(document.activeElement)
    : null;

  if (routes.length === 0) {
    container.replaceChildren(element("p", "route-list-empty", emptyText));
    return;
  }
  const sections = [];
  if (near !== null) {
    sections.push(nearSection(near, now, nearAll, saved));
  }
  const active = detouredNow(routes, now);
  if (active.length > 0) {
    sections.push(routeSection("Detoured now", active.map((row) => row.route), now, saved));
  }
  for (const group of groupByMode(routes, modeOrder)) {
    sections.push(routeSection(modeLabel(group.mode), group.routes, now, saved));
  }
  if (unmatched.length > 0) {
    sections.push(unmatchedSection(unmatched, now));
  }
  container.replaceChildren(...sections);

  for (const item of container.querySelectorAll("details.unmatched")) {
    item.open = opened.has(item.dataset.sourceKey);
  }
  if (focused !== null) {
    // preventScroll: a refresh shouldn't move the list under the reader.
    container.querySelector(focused)?.focus({ preventScroll: true });
  }
}

/**
 * Build the mode chips once; returns the function that updates them.
 *
 * One toggle `<button>` per mode, in `modeOrder`. Built once and then
 * only updated (not rebuilt) so a chip toggled from the keyboard keeps
 * its focus. `aria-pressed` says whether a chip is on; an "unavailable"
 * chip (the search has no routes of that mode) is greyed but still
 * toggles.
 *
 * @param {HTMLElement} container
 * @param {string[]} modeOrder
 * @param {(mode: string) => void} onToggle called with the clicked chip's mode
 * @returns {(on: Set<string>, available: Set<string>) => void}
 */
export function createModeChips(container, modeOrder, onToggle) {
  const chips = modeOrder.map((mode) => {
    const chip = element("button", "chip", modeLabel(mode));
    chip.type = "button";
    chip.addEventListener("click", () => onToggle(mode));
    return { mode, chip };
  });
  container.replaceChildren(...chips.map(({ chip }) => chip));
  return (on, available) => {
    for (const { mode, chip } of chips) {
      chip.setAttribute("aria-pressed", String(on.has(mode)));
      chip.classList.toggle("unavailable", !available.has(mode));
    }
  };
}

/**
 * Build the saved routes' bar once; returns the function that updates it.
 *
 * A line saying what the list shows and a button switching between the
 * saved routes and all of them (`savedText`). Hidden while none are saved.
 * Updated, not rebuilt, so the button keeps keyboard focus when pressed.
 *
 * @param {HTMLElement} container
 * @param {() => void} onToggle called when the button is pressed
 * @returns {(count: number, showAll: boolean) => void}
 */
export function createSavedBar(container, onToggle) {
  const text = element("span", "saved-text");
  const button = element("button", "saved-toggle");
  button.type = "button";
  button.addEventListener("click", onToggle);
  container.replaceChildren(text, button);
  return (count, showAll) => {
    container.hidden = count === 0;
    if (count > 0) {
      const said = savedText(count, showAll);
      text.textContent = said.text;
      button.textContent = said.button;
    }
  };
}

/**
 * Wire the phones' "Modes" button, which opens and closes the chips;
 * returns the function that updates its text from the modes shown.
 *
 * app.css shows the button below 700 px only, and there hides the chips
 * unless `chips` has the `open` class; wide screens ignore both.
 * `aria-expanded` tells screen readers whether the chips are open.
 * While some modes are off it says how many are on (`modesSummary`) and
 * takes a chip's "on" look, so a filter shows with the chips closed.
 *
 * @param {HTMLButtonElement} button
 * @param {HTMLElement} chips the chips' container (`aria-controls`)
 * @param {() => void} onOpen called when the chips open (e.g. to raise
 *   the sheet so they're seen)
 * @returns {(onCount: number, total: number) => void}
 */
export function createModesButton(button, chips, onOpen) {
  button.addEventListener("click", () => {
    const open = button.getAttribute("aria-expanded") !== "true";
    button.setAttribute("aria-expanded", String(open));
    chips.classList.toggle("open", open);
    if (open) {
      onOpen();
    }
  });
  return (onCount, total) => {
    const { text, label } = modesSummary(onCount, total);
    button.textContent = text;
    button.setAttribute("aria-label", label);
    button.classList.toggle("filtering", onCount < total);
  };
}

/**
 * One detour's card: where, when, why, the turns (when the message gives
 * them), where it's back on route (when known), then the raw message:
 * collapsed under "Original alert" when the turns are listed, shown
 * when it's the only description.
 *
 * The headline is a `<button>` (the keyboard's way to select the card;
 * main.js handles clicks on the whole card through the panel).
 * An unplaced detour (no `start_point`) stays in its timing group, with a
 * muted note. Parse issues are debugging text, so they sit in a closed
 * `<details>`.
 *
 * @param {object} detour a detour object
 * @param {object[]} directions the route detail's `directions`
 * @param {boolean} selected
 * @param {boolean} originalOpen whether its "Original alert" was open
 * @param {Date} now for "not running now"
 * @returns {HTMLElement}
 */
function detourCard(detour, directions, selected, originalOpen, now) {
  const card = element("article", "detour-card");
  card.dataset.sourceKey = detour.source_key;
  card.classList.toggle("selected", selected);
  if (detour.kind === "stop_closure") {
    // Says so before anything else, as the map's own mark does.
    card.append(element("p", "kind-tag", "Stop closed"));
  }
  const headline = element("h3");
  const select = element("button", "card-select", detourHeadline(detour, directions));
  select.type = "button";
  select.setAttribute("aria-pressed", String(selected));
  select.dataset.focusId = `card:${detour.source_key}`;
  headline.append(select);
  card.append(
    headline,
    element("p", "when", `${formatTime(detour.start)} to ${formatTime(detour.end)}`),
    element("p", undefined, `Reason: ${detour.reason ?? "(none given)"}`),
  );
  if (detour.hours !== null) {
    // Within its dates but outside its hours: the map hides it.
    const resting = detourState(detour.start, detour.end, detour.hours, now) === "resting";
    const text = `Hours: ${hoursText(detour.hours)}`;
    card.append(element("p", "hours", resting ? `${text} \u00b7 not running now` : text));
  }
  const steps = detour.route_steps;
  if (steps.length > 0) {
    const list = element("ol", "steps");
    list.append(...steps.map((step) => element("li", undefined, stepText(step))));
    card.append(list);
  }
  const rejoin = rejoinText(detour);
  if (rejoin !== null) {
    card.append(element("p", "rejoin", rejoin));
  }
  if (detour.start_point === null) {
    card.append(element("p", "unplaced", "Location not found on the map"));
  }
  const message = element("p", "message", detour.message);
  if (steps.length > 0) {
    const original = element("details", "original");
    original.open = originalOpen;
    const summary = element("summary", undefined, "Original alert");
    summary.dataset.focusId = `original:${detour.source_key}`;
    original.append(summary, message);
    card.append(original);
  } else {
    card.append(message);
  }
  if (detour.issues.length > 0) {
    const notes = element("details", "issues");
    const list = element("ul");
    list.append(...detour.issues.map((issue) => element("li", undefined, issue)));
    const summary = element("summary", undefined, `Parser notes (${detour.issues.length})`);
    summary.dataset.focusId = `issues:${detour.source_key}`;
    notes.append(summary, list);
    card.append(notes);
  }
  return card;
}

/**
 * The panel's header: Back and "Whole route" buttons, badge and names,
 * directions. "Whole route" only for a route with map lines.
 *
 * @param {object} route a routes.json entry
 * @param {object | null} detail its route detail, once loaded
 * @param {() => void} onBack
 * @param {() => void} onWholeRoute
 * @param {() => Promise<string | null>} onShare see `shareButton`
 * @param {boolean} saved whether the route is saved
 * @param {() => void} onSave saves or unsaves it
 * @returns {HTMLElement}
 */
function panelHeader(route, detail, onBack, onWholeRoute, onShare, saved, onSave) {
  const header = element("header", "panel-header");
  const back = element("button", "back", "\u2190 All routes");
  back.type = "button";
  back.dataset.focusId = "back";
  back.addEventListener("click", onBack);
  const actions = element("div", "panel-actions");
  actions.append(back);
  const tools = element("div", "panel-tools");
  if (route.has_shapes) {
    // The camera frames the route's detours; this shows all of it.
    const whole = element("button", "whole-route", "Whole route");
    whole.type = "button";
    whole.dataset.focusId = "whole-route";
    whole.addEventListener("click", onWholeRoute);
    tools.append(whole);
  }
  tools.append(saveButton(saved, onSave), shareButton(onShare));
  actions.append(tools);
  // The panel's label (index.html's aria-labelledby), and where keyboard
  // focus lands when a route is focused (tabindex -1: focusable from
  // script, not a Tab stop).
  const title = element("h2");
  title.id = "route-panel-title";
  title.tabIndex = -1;
  title.dataset.focusId = "title";
  title.append(routeBadge(route), element("span", "name", route.long_name ?? ""));
  title.title = routeLabel(route);
  header.append(actions, title);
  if (detail !== null && detail.directions.length > 0) {
    const directions = element("ul", "directions");
    directions.append(
      ...detail.directions.map((d) => element("li", undefined, directionSummary(d))),
    );
    header.append(directions);
  }
  if (!route.has_shapes) {
    header.append(element("p", "panel-note", "No map lines for this route."));
  }
  if (saved) {
    // Where it's kept, and that the link carries it to another browser.
    header.append(
      element("p", "panel-note", "Saved in this browser. This page's link has your saved routes too."),
    );
  }
  return header;
}

/**
 * The route panel's Save toggle: a star, empty or filled, and
 * `aria-pressed` for screen readers (the star is decoration).
 *
 * @param {boolean} saved
 * @param {() => void} onSave
 * @returns {HTMLButtonElement}
 */
function saveButton(saved, onSave) {
  const button = element("button", "save");
  button.type = "button";
  button.dataset.focusId = "save";
  button.setAttribute("aria-pressed", String(saved));
  const star = element("span", undefined, saved ? "\u2605" : "\u2606");
  star.setAttribute("aria-hidden", "true");
  button.append(star, ` ${saved ? "Saved" : "Save"}`);
  button.addEventListener("click", onSave);
  return button;
}

/** How long the Share button shows what happened ("Link copied"). */
const SHARE_FEEDBACK_MS = 2000;

/**
 * The route panel's Share button. `onShare` does the sharing and
 * resolves to a word for the button ("Link copied"), or null when
 * there's nothing to say (the share sheet closed); the word shows for
 * `SHARE_FEEDBACK_MS`, and is read out (`aria-live`).
 *
 * @param {() => Promise<string | null>} onShare
 * @returns {HTMLButtonElement}
 */
function shareButton(onShare) {
  const button = element("button", "share", "Share");
  button.type = "button";
  button.dataset.focusId = "share";
  button.setAttribute("aria-live", "polite");
  button.addEventListener("click", async () => {
    const said = await onShare();
    if (said !== null) {
      button.textContent = said;
      setTimeout(() => {
        button.textContent = "Share";
      }, SHARE_FEEDBACK_MS);
    }
  });
  return button;
}

/**
 * Draw one route's panel into `container`, replacing what was there.
 *
 * Its detours grouped by timing (in effect, not running now, upcoming,
 * dates unknown, ended); "Ended" is a closed `<details>`. Re-rendering the
 * same route (the per-minute refresh) keeps "Ended" open if it was, and keeps
 * keyboard focus on the same control (`data-focus-id`). Before the
 * detail file arrives, `detail` is null and the panel says it's loading;
 * a failed load shows `error` instead.
 *
 * @param {HTMLElement} container
 * @param {object} view
 * @param {object} view.route the focused route's routes.json entry
 * @param {object | null} view.detail its routes/<key>.json, or null while loading
 * @param {string | null} view.error why the detail didn't load
 * @param {Date} view.now
 * @param {string | null} view.selectedDetour a detour's `source_key`
 * @param {() => void} view.onBack
 * @param {() => void} view.onWholeRoute show the whole route on the map
 * @param {() => Promise<string | null>} view.onShare share the page's link
 * @param {boolean} view.saved whether the route is saved
 * @param {() => void} view.onSave save or unsave the route
 */
export function renderRoutePanel(
  container,
  { route, detail, error, now, selectedDetour, onBack, onWholeRoute, onShare, saved, onSave },
) {
  const endedWasOpen =
    container.dataset.key === route.key &&
    container.querySelector("details.timing-ended")?.open === true;
  // Cards whose "Original alert" is open stay open across re-renders of
  // the same route (the clock re-renders every minute).
  const openOriginals = new Set(
    container.dataset.key === route.key
      ? [...container.querySelectorAll(".detour-card:has(details.original[open])")].map(
          (card) => card.dataset.sourceKey,
        )
      : [],
  );
  const focusId =
    container.dataset.key === route.key && container.contains(document.activeElement)
      ? document.activeElement.dataset.focusId
      : undefined;
  container.dataset.key = route.key;

  const body = element("div", "panel-body");
  if (error !== null) {
    body.append(element("p", "panel-note error", error));
  } else if (detail === null) {
    body.append(element("p", "panel-note", "Loading\u2026"));
  } else if (detail.detours.length === 0) {
    body.append(element("p", "panel-note", "No detours on this route."));
  } else {
    for (const { timing, detours } of groupByTiming(detail.detours, now)) {
      const ended = timing === "ended";
      const group = element(ended ? "details" : "section", `timing-group timing-${timing}`);
      const heading = timingHeading(timing, detours.length);
      const summary = element("summary", undefined, heading);
      summary.dataset.focusId = "ended";
      group.append(
        ended ? summary : element("h3", "group-heading", heading),
        ...detours.map((d) =>
          detourCard(
            d,
            detail.directions,
            d.source_key === selectedDetour,
            openOriginals.has(d.source_key),
            now,
          ),
        ),
      );
      if (ended) {
        group.open = endedWasOpen;
      }
      body.append(group);
    }
  }
  container.replaceChildren(
    panelHeader(route, detail, onBack, onWholeRoute, onShare, saved, onSave),
    body,
  );
  if (focusId !== undefined) {
    container
      .querySelector(`[data-focus-id="${CSS.escape(focusId)}"]`)
      ?.focus({ preventScroll: true });
  }
}
