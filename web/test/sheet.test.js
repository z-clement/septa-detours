// Tests for web/js/sheet.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  SHEET_DRAG_MIN_PX,
  SHEET_FLICK_PX_PER_MS,
  SHEET_PEEK_PX,
  SHEET_START,
  SHEET_STOPS,
  SHEET_TAP_MIN_PX,
  dragVelocity,
  draggedPx,
  nextStop,
  releasedSheet,
  sheetFractionAt,
  sheetPx,
} from "../js/sheet.js";

// A common phone viewport (iPhone 12-15: 390 x 844 CSS px), and a short
// landscape one where half is below the peek height.
const PHONE = 844;
const LANDSCAPE = 180;

const STOPS = [SHEET_STOPS.peek, SHEET_STOPS.half, SHEET_STOPS.full];

test("SHEET_STOPS: peek 0, half, full; frozen; the sheet starts at half", () => {
  assert.deepEqual(SHEET_STOPS, { peek: 0, half: 0.5, full: 0.9 });
  assert.ok(Object.isFrozen(SHEET_STOPS));
  assert.equal(SHEET_START, SHEET_STOPS.half);
  assert.equal(SHEET_PEEK_PX, 112);
  assert.equal(SHEET_TAP_MIN_PX, 24);
});

test("sheetPx: the stops in pixels; peek is the peek height", () => {
  assert.deepEqual(
    STOPS.map((stop) => sheetPx(stop, PHONE)),
    [SHEET_PEEK_PX, 422, 760],
  );
  // iPhone SE: 333.5 and 600.3 round to whole pixels.
  assert.deepEqual(
    STOPS.map((stop) => sheetPx(stop, 667)),
    [SHEET_PEEK_PX, 334, 600],
  );
});

test("sheetPx: any fraction between the limits, rounded", () => {
  assert.equal(sheetPx(0.6, PHONE), 506); // 506.4
  assert.equal(sheetPx(0.3, PHONE), 253); // 253.2
});

test("sheetPx: kept between peek and full", () => {
  assert.equal(sheetPx(0.05, PHONE), SHEET_PEEK_PX); // 42 px
  assert.equal(sheetPx(-1, PHONE), SHEET_PEEK_PX);
  assert.equal(sheetPx(1, PHONE), 760);
});

test("sheetPx: on a short landscape phone peek is never taller than half", () => {
  assert.deepEqual(
    STOPS.map((stop) => sheetPx(stop, LANDSCAPE)),
    [90, 90, 162],
  );
});

test("sheetFractionAt: a height between the limits, as a fraction", () => {
  assert.equal(sheetFractionAt(300, PHONE), 300 / 844);
  assert.equal(sheetFractionAt(300.5, PHONE), 300.5 / 844); // a pointer's px
  assert.equal(sheetFractionAt(113, PHONE), 113 / 844);
  assert.equal(sheetFractionAt(759, PHONE), 759 / 844);
  // And back to the same pixels.
  assert.equal(sheetPx(sheetFractionAt(300, PHONE), PHONE), 300);
});

test("sheetFractionAt: at or past a limit, that stop exactly", () => {
  assert.equal(sheetFractionAt(SHEET_PEEK_PX, PHONE), SHEET_STOPS.peek);
  assert.equal(sheetFractionAt(50, PHONE), SHEET_STOPS.peek);
  assert.equal(sheetFractionAt(-20, PHONE), SHEET_STOPS.peek);
  assert.equal(sheetFractionAt(760, PHONE), SHEET_STOPS.full);
  assert.equal(sheetFractionAt(900, PHONE), SHEET_STOPS.full);
});

test("sheetFractionAt: the landscape limits are its own", () => {
  assert.equal(sheetFractionAt(90, LANDSCAPE), SHEET_STOPS.peek);
  assert.equal(sheetFractionAt(120, LANDSCAPE), 120 / 180);
  assert.equal(sheetFractionAt(162, LANDSCAPE), SHEET_STOPS.full);
});

test("nextStop: from a stop, peek -> half -> full -> peek", () => {
  assert.deepEqual(
    STOPS.map((stop) => nextStop(stop, PHONE)),
    [SHEET_STOPS.half, SHEET_STOPS.full, SHEET_STOPS.peek],
  );
});

test("nextStop: from between stops, the next stop up", () => {
  assert.equal(nextStop(sheetFractionAt(200, PHONE), PHONE), SHEET_STOPS.half);
  assert.equal(nextStop(sheetFractionAt(506, PHONE), PHONE), SHEET_STOPS.full);
});

test("nextStop: skips a stop less than SHEET_TAP_MIN_PX above", () => {
  // Half is 422 px: 24 below it goes there, 23 below skips it.
  assert.equal(nextStop(sheetFractionAt(398, PHONE), PHONE), SHEET_STOPS.half);
  assert.equal(nextStop(sheetFractionAt(399, PHONE), PHONE), SHEET_STOPS.full);
  // Full is 760 px: just below it there's nothing left above, so peek.
  assert.equal(nextStop(sheetFractionAt(736, PHONE), PHONE), SHEET_STOPS.full);
  assert.equal(nextStop(sheetFractionAt(737, PHONE), PHONE), SHEET_STOPS.peek);
});

test("nextStop: on a short landscape phone, peek goes straight to full", () => {
  // Peek and half are both 90 px there.
  assert.equal(nextStop(SHEET_STOPS.peek, LANDSCAPE), SHEET_STOPS.full);
  assert.equal(nextStop(SHEET_STOPS.full, LANDSCAPE), SHEET_STOPS.peek);
});

test("dragVelocity: px per ms over the last 100 ms, positive upward", () => {
  // Moving up 300 px in the last 100 ms (y falls): 3 px/ms. The first
  // sample is older than the window and is left out.
  const samples = [
    { t: 0, y: 900 },
    { t: 400, y: 700 },
    { t: 450, y: 550 },
    { t: 500, y: 400 },
  ];
  assert.equal(dragVelocity(samples), 3);
  // Moving down: negative.
  assert.equal(dragVelocity([{ t: 10, y: 100 }, { t: 60, y: 200 }]), -2);
});

test("dragVelocity: a sample exactly 100 ms back still counts", () => {
  assert.equal(dragVelocity([{ t: 0, y: 500 }, { t: 100, y: 400 }]), 1);
});

test("dragVelocity: a pause before letting go leaves no speed", () => {
  assert.equal(dragVelocity([{ t: 0, y: 800 }, { t: 50, y: 400 }, { t: 400, y: 400 }]), 0);
});

test("dragVelocity: too few samples, or no time between them, is 0", () => {
  assert.equal(dragVelocity([]), 0);
  assert.equal(dragVelocity([{ t: 5, y: 300 }]), 0);
  assert.equal(dragVelocity([{ t: 5, y: 300 }, { t: 5, y: 200 }]), 0);
});

test("releasedSheet: slower than a flick, it stays where it was let go", () => {
  assert.equal(releasedSheet(300, 0, PHONE), 300 / 844);
  assert.equal(releasedSheet(300, 0.49, PHONE), 300 / 844);
  assert.equal(releasedSheet(300, -0.49, PHONE), 300 / 844);
  assert.equal(releasedSheet(50, 0, PHONE), SHEET_STOPS.peek);
});

test("releasedSheet: a flick up goes to the next stop up", () => {
  assert.equal(SHEET_FLICK_PX_PER_MS, 0.5);
  assert.equal(releasedSheet(300, 0.5, PHONE), SHEET_STOPS.half);
  assert.equal(releasedSheet(506, 2, PHONE), SHEET_STOPS.full);
  // Less than SHEET_TAP_MIN_PX below half (422 px): on to full.
  assert.equal(releasedSheet(410, 2, PHONE), SHEET_STOPS.full);
  // Let go below peek (the height is clamped first): half, not peek.
  assert.equal(releasedSheet(40, 2, PHONE), SHEET_STOPS.half);
  // Already full, or past it: stays full.
  assert.equal(releasedSheet(760, 2, PHONE), SHEET_STOPS.full);
  assert.equal(releasedSheet(800, 2, PHONE), SHEET_STOPS.full);
});

test("releasedSheet: a flick down goes to the next stop down", () => {
  assert.equal(releasedSheet(600, -0.5, PHONE), SHEET_STOPS.half);
  assert.equal(releasedSheet(300, -2, PHONE), SHEET_STOPS.peek);
  // Less than SHEET_TAP_MIN_PX above half: on to peek.
  assert.equal(releasedSheet(440, -2, PHONE), SHEET_STOPS.peek);
  assert.equal(releasedSheet(446, -2, PHONE), SHEET_STOPS.half);
  // At peek, or below it: stays peek.
  assert.equal(releasedSheet(112, -2, PHONE), SHEET_STOPS.peek);
  assert.equal(releasedSheet(40, -2, PHONE), SHEET_STOPS.peek);
});

test("releasedSheet: on a short landscape phone peek and half are one", () => {
  assert.equal(releasedSheet(90, 2, LANDSCAPE), SHEET_STOPS.full);
  // Down from full: half, the next stop down (90 px, as tall as peek).
  assert.equal(releasedSheet(162, -2, LANDSCAPE), SHEET_STOPS.half);
  assert.equal(sheetPx(SHEET_STOPS.half, LANDSCAPE), sheetPx(SHEET_STOPS.peek, LANDSCAPE));
});

// --- draggedPx: at 844 px, half is 422, the limits 112 and 760 ---

test("draggedPx: a press that hasn't moved SHEET_DRAG_MIN_PX is still a tap", () => {
  const press = { startY: 430, startPx: 422, dragging: false };
  assert.equal(draggedPx(press, 430 - (SHEET_DRAG_MIN_PX - 1), 844), null);
  assert.equal(draggedPx(press, 430 + (SHEET_DRAG_MIN_PX - 1), 844), null);
  assert.equal(draggedPx(press, 430 - SHEET_DRAG_MIN_PX, 844), 422 + SHEET_DRAG_MIN_PX);
});

test("draggedPx: the sheet follows the finger, up and down", () => {
  const press = { startY: 430, startPx: 422, dragging: false };
  assert.equal(draggedPx(press, 330, 844), 522);
  assert.equal(draggedPx(press, 530, 844), 322);
});

test("draggedPx: once dragging, any move counts", () => {
  assert.equal(draggedPx({ startY: 430, startPx: 422, dragging: true }, 428, 844), 424);
});

test("draggedPx: kept between the lowest and highest heights", () => {
  const press = { startY: 430, startPx: 422, dragging: true };
  assert.equal(draggedPx(press, 0, 844), 760);
  assert.equal(draggedPx(press, 844, 844), 112);
});
