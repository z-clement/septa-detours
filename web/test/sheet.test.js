// Tests for web/js/sheet.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  SHEET_HEIGHTS,
  SHEET_PEEK_PX,
  SHEET_START,
  SHEET_STOPS,
  SHEET_TAP_MIN_PX,
  nextSheet,
  nextStop,
  raisedSheet,
  sheetFractionAt,
  sheetHeightPx,
  sheetPx,
} from "../js/sheet.js";

// A common phone viewport (iPhone 12-15: 390 x 844 CSS px), and a short
// landscape one where half is below the peek height.
const PHONE = 844;
const LANDSCAPE = 180;

test("SHEET_HEIGHTS: lowest first, frozen; the sheet starts at half", () => {
  assert.deepEqual(SHEET_HEIGHTS, ["peek", "half", "full"]);
  assert.ok(Object.isFrozen(SHEET_HEIGHTS));
  assert.equal(SHEET_START, "half");
});

test("nextSheet: peek -> half -> full -> peek", () => {
  assert.deepEqual(
    SHEET_HEIGHTS.map((sheet) => nextSheet(sheet)),
    ["half", "full", "peek"],
  );
});

test("raisedSheet: raises to at least the given height, never lowers", () => {
  assert.equal(raisedSheet("peek", "half"), "half");
  assert.equal(raisedSheet("peek", "full"), "full");
  assert.equal(raisedSheet("half", "half"), "half");
  assert.equal(raisedSheet("full", "half"), "full");
  assert.equal(raisedSheet("half", "peek"), "half");
});

test("sheetHeightPx: peek in pixels, half and full as fractions", () => {
  assert.deepEqual(
    SHEET_HEIGHTS.map((sheet) => sheetHeightPx(sheet, PHONE)),
    [SHEET_PEEK_PX, 422, 760], // 844 * 0.9 = 759.6, rounded
  );
  assert.equal(SHEET_PEEK_PX, 112);
});

test("sheetHeightPx: an odd viewport rounds half and full to whole pixels", () => {
  // iPhone SE: 667 CSS px tall; 333.5 and 600.3.
  assert.deepEqual(
    SHEET_HEIGHTS.map((sheet) => sheetHeightPx(sheet, 667)),
    [SHEET_PEEK_PX, 334, 600],
  );
});

test("sheetHeightPx: peek is never taller than half", () => {
  assert.deepEqual(
    SHEET_HEIGHTS.map((sheet) => sheetHeightPx(sheet, LANDSCAPE)),
    [90, 90, 162],
  );
});

test("unknown heights throw (a bug, not data)", () => {
  assert.throws(() => nextSheet("tall"), RangeError);
  assert.throws(() => raisedSheet("half", "tall"), RangeError);
  assert.throws(() => raisedSheet("tall", "half"), RangeError);
  assert.throws(() => sheetHeightPx("tall", PHONE), RangeError);
});

// --- Free heights -----------------------------------------------------------

const STOPS = [SHEET_STOPS.peek, SHEET_STOPS.half, SHEET_STOPS.full];

test("SHEET_STOPS: peek 0, half, full; frozen", () => {
  assert.deepEqual(SHEET_STOPS, { peek: 0, half: 0.5, full: 0.9 });
  assert.ok(Object.isFrozen(SHEET_STOPS));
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
