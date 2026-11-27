// The mobile bottom sheet's heights (below 700 px the sidebar is a sheet
// over the map). Tapping its handle steps through them; some actions
// raise it.
//
// PURE: no DOM, no `maplibregl`. main.js sets the sheet's height from
// `sheetHeightPx` (a CSS variable), and uses the same number to keep the
// map's fit and pan clear of it: one source for both.

/** The sheet's heights, lowest first; also the tap order. */
export const SHEET_HEIGHTS = Object.freeze(["peek", "half", "full"]);

/** Where the sheet starts (decided: the list shows on first load). */
export const SHEET_START = "half";

/** Peek: the handle and the status line (about three lines on a phone). */
export const SHEET_PEEK_PX = 112;

/** Half and full, as fractions of the viewport's height. */
const SHEET_FRACTIONS = Object.freeze({ half: 0.5, full: 0.9 });

/**
 * The sheet's position in `SHEET_HEIGHTS`.
 *
 * @param {string} sheet
 * @returns {number}
 * @throws {RangeError} not a sheet height (a bug, not bad data)
 */
function sheetIndex(sheet) {
  const index = SHEET_HEIGHTS.indexOf(sheet);
  if (index === -1) {
    throw new RangeError(`not a sheet height: ${sheet}`);
  }
  return index;
}

/**
 * The height a tap on the handle moves to: peek -> half -> full -> peek.
 *
 * @param {string} sheet
 * @returns {string}
 */
export function nextSheet(sheet) {
  return SHEET_HEIGHTS[(sheetIndex(sheet) + 1) % SHEET_HEIGHTS.length];
}

/**
 * The sheet raised to at least `atLeast`; never lowered.
 *
 * @param {string} sheet
 * @param {string} atLeast
 * @returns {string}
 */
export function raisedSheet(sheet, atLeast) {
  return SHEET_HEIGHTS[Math.max(sheetIndex(sheet), sheetIndex(atLeast))];
}

/**
 * The sheet's height in CSS pixels for a viewport `viewportHeight` tall.
 *
 * Half and full are fractions, rounded to whole pixels. Peek is
 * `SHEET_PEEK_PX`, but never taller than half (a short landscape phone),
 * so the heights always rise in tap order.
 *
 * @param {string} sheet
 * @param {number} viewportHeight
 * @returns {number}
 */
export function sheetHeightPx(sheet, viewportHeight) {
  sheetIndex(sheet);
  const half = Math.round(viewportHeight * SHEET_FRACTIONS.half);
  if (sheet === "peek") {
    return Math.min(SHEET_PEEK_PX, half);
  }
  return sheet === "half" ? half : Math.round(viewportHeight * SHEET_FRACTIONS.full);
}

// --- Free heights (mobile plan M1) ------------------------------------------
//
// The sheet rests wherever a drag lets go, stored as a fraction of the
// viewport's height: a raise needs no viewport (`Math.max` with a stop),
// and a turned phone keeps the same share of the screen. These replace
// the named heights above once state.js and main.js move over.

/**
 * The tap stops, as fractions of the viewport's height. Peek is 0: the
 * lowest height, which `sheetPx` lifts to the peek height in pixels.
 */
export const SHEET_STOPS = Object.freeze({ peek: 0, half: 0.5, full: 0.9 });

/**
 * A tap skips any stop less than this far above the sheet, so a sheet
 * dragged to just below a stop doesn't move a pixel or two and look stuck.
 */
export const SHEET_TAP_MIN_PX = 24;

/**
 * The sheet's lowest and highest heights in pixels.
 *
 * The lowest is `SHEET_PEEK_PX`, but never taller than half (a short
 * landscape phone).
 *
 * @param {number} viewportHeight
 * @returns {{lowest: number, highest: number}}
 */
function sheetLimitsPx(viewportHeight) {
  const half = Math.round(viewportHeight * SHEET_STOPS.half);
  return {
    lowest: Math.min(SHEET_PEEK_PX, half),
    highest: Math.round(viewportHeight * SHEET_STOPS.full),
  };
}

/**
 * The sheet's height in CSS pixels: `fraction` of the viewport, rounded,
 * kept between the lowest and highest heights.
 *
 * @param {number} fraction of the viewport's height (0 is peek)
 * @param {number} viewportHeight
 * @returns {number}
 */
export function sheetPx(fraction, viewportHeight) {
  const { lowest, highest } = sheetLimitsPx(viewportHeight);
  return Math.min(Math.max(Math.round(fraction * viewportHeight), lowest), highest);
}

/**
 * The fraction a drag leaves the sheet at, `px` tall.
 *
 * At or past a limit it snaps to that stop exactly (0 or
 * `SHEET_STOPS.full`), so a sheet dragged right down stays at peek, and
 * one dragged right up stays full, when the viewport changes.
 *
 * @param {number} px the dragged height (may be fractional, or past a limit)
 * @param {number} viewportHeight
 * @returns {number}
 */
export function sheetFractionAt(px, viewportHeight) {
  const { lowest, highest } = sheetLimitsPx(viewportHeight);
  if (px <= lowest) {
    return SHEET_STOPS.peek;
  }
  if (px >= highest) {
    return SHEET_STOPS.full;
  }
  return px / viewportHeight;
}

/**
 * Where a tap on the handle takes the sheet: the lowest stop at least
 * `SHEET_TAP_MIN_PX` above it, or peek when there's none (from full).
 *
 * Compared in pixels, since peek's height is in pixels: on a short
 * landscape phone peek and half are the same height, so a tap at peek
 * goes straight to full.
 *
 * @param {number} fraction the sheet now
 * @param {number} viewportHeight
 * @returns {number} a value of `SHEET_STOPS`
 */
export function nextStop(fraction, viewportHeight) {
  const now = sheetPx(fraction, viewportHeight);
  const stops = [SHEET_STOPS.peek, SHEET_STOPS.half, SHEET_STOPS.full];
  const above = stops.find(
    (stop) => sheetPx(stop, viewportHeight) - now >= SHEET_TAP_MIN_PX,
  );
  return above ?? SHEET_STOPS.peek;
}
