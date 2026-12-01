// The mobile bottom sheet's height (below 700 px the sidebar is a sheet
// over the map). It rests wherever a drag lets go; tapping its handle
// steps up through three stops (peek, half, full); some actions raise it.
//
// The height is a fraction of the viewport's height: a raise needs no
// viewport (`Math.max` with a stop), and a turned phone keeps the same
// share of the screen.
//
// PURE: no DOM, no `maplibregl`. main.js sets the sheet's height from
// `sheetPx` (a CSS variable), and uses the same number to keep the map's
// fit and pan clear of it: one source for both.

/**
 * The tap stops, as fractions of the viewport's height. Peek is 0: the
 * lowest height, which `sheetPx` lifts to the peek height in pixels.
 */
export const SHEET_STOPS = Object.freeze({ peek: 0, half: 0.5, full: 0.9 });

/** Where the sheet starts: half, so the list shows on first load. */
export const SHEET_START = SHEET_STOPS.half;

/** Peek: the handle and the status line (about three lines on a phone). */
export const SHEET_PEEK_PX = 112;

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
 * Never lower for a higher fraction, so comparing fractions compares
 * heights (state.js raises with `Math.max`).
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

/** How far a press on the sheet's header moves before it's a drag, not a tap. */
export const SHEET_DRAG_MIN_PX = 6;

/**
 * The sheet's height while a finger drags it, or null while the press is
 * still a tap (it hasn't moved `SHEET_DRAG_MIN_PX` yet).
 *
 * Once it's a drag, any move counts, even back near where it started.
 *
 * @param {{startY: number, startPx: number, dragging: boolean}} drag where
 *   the press started (clientY, the sheet's height then), and whether it
 *   is a drag already
 * @param {number} y the pointer's clientY now
 * @param {number} viewportHeight
 * @returns {number | null}
 */
export function draggedPx({ startY, startPx, dragging }, y, viewportHeight) {
  const rise = startY - y;
  if (!dragging && Math.abs(rise) < SHEET_DRAG_MIN_PX) {
    return null;
  }
  return sheetPx((startPx + rise) / viewportHeight, viewportHeight);
}

/** A release at least this fast (px per ms, about 500 px/s) is a flick. */
export const SHEET_FLICK_PX_PER_MS = 0.5;

/** How far back `dragVelocity` looks from the last sample (ms). */
export const SHEET_VELOCITY_WINDOW_MS = 100;

/**
 * The finger's speed at the end of a drag, in px per ms, positive upward
 * (the sheet rising).
 *
 * From the last sample back to the earliest one within
 * `SHEET_VELOCITY_WINDOW_MS` of it, so a drag that paused before letting
 * go has no speed left. Fewer than two samples there: 0.
 *
 * @param {{t: number, y: number}[]} samples pointer positions in time
 *   order: `t` in ms, `y` the pointer's clientY (down is larger)
 * @returns {number}
 */
export function dragVelocity(samples) {
  if (samples.length < 2) {
    return 0;
  }
  const last = samples.at(-1);
  const first = samples.find((sample) => last.t - sample.t <= SHEET_VELOCITY_WINDOW_MS);
  const elapsed = last.t - first.t;
  return elapsed > 0 ? (first.y - last.y) / elapsed : 0;
}

/**
 * Where the sheet rests after a drag let go at `px` tall, moving at
 * `velocity` (`dragVelocity`).
 *
 * A flick (at least `SHEET_FLICK_PX_PER_MS`) goes to the next stop at
 * least `SHEET_TAP_MIN_PX` that way: up to half or full, down to half or
 * peek; past the last stop, that last stop. Slower, it stays where it
 * was let go (`sheetFractionAt`).
 *
 * @param {number} px the sheet's height when let go
 * @param {number} velocity px per ms, positive upward
 * @param {number} viewportHeight
 * @returns {number} a fraction of the viewport's height
 */
export function releasedSheet(px, velocity, viewportHeight) {
  if (Math.abs(velocity) < SHEET_FLICK_PX_PER_MS) {
    return sheetFractionAt(px, viewportHeight);
  }
  const now = sheetPx(sheetFractionAt(px, viewportHeight), viewportHeight);
  const stops = [SHEET_STOPS.peek, SHEET_STOPS.half, SHEET_STOPS.full];
  if (velocity > 0) {
    const above = stops.find((stop) => sheetPx(stop, viewportHeight) - now >= SHEET_TAP_MIN_PX);
    return above ?? SHEET_STOPS.full;
  }
  const below = stops.findLast((stop) => now - sheetPx(stop, viewportHeight) >= SHEET_TAP_MIN_PX);
  return below ?? SHEET_STOPS.peek;
}
