// Tests for web/js/share.js. Run: node --test web/test/*.test.js

import assert from "node:assert/strict";
import { test } from "node:test";

import { share } from "../js/share.js";

const DATA = {
  title: "Route 21 detours",
  text: "Detours on Route 21 Chestnut-Walnut, on a map (unofficial):",
  url: "https://example.org/septa-detours/#route=bus-21",
};

/**
 * A stand-in `navigator` that records what it was asked to do. `share`:
 * absent, "ok", or the error name it throws; `clipboard`: "ok", "none",
 * or the message it throws.
 */
function fakeNavigator({ share: shareResult, clipboard = "ok" } = {}) {
  const calls = [];
  const nav = {};
  if (shareResult !== undefined) {
    nav.share = async (data) => {
      calls.push(["share", data]);
      if (shareResult !== "ok") {
        throw Object.assign(new Error(shareResult), { name: shareResult });
      }
    };
  }
  if (clipboard !== "none") {
    nav.clipboard = {
      writeText: async (text) => {
        calls.push(["copy", text]);
        if (clipboard !== "ok") {
          throw new Error(clipboard);
        }
      },
    };
  }
  return { nav, calls };
}

test("share: the share sheet when there is one; nothing to say", async () => {
  const { nav, calls } = fakeNavigator({ share: "ok" });
  assert.equal(await share(DATA, nav), null);
  assert.deepEqual(calls, [["share", DATA]]);
});

test("share: a closed share sheet is the rider's choice: no copy, nothing said", async () => {
  const { nav, calls } = fakeNavigator({ share: "AbortError" });
  assert.equal(await share(DATA, nav), null);
  assert.deepEqual(calls, [["share", DATA]]);
});

test("share: a failed share sheet falls back to copying the link", async () => {
  const { nav, calls } = fakeNavigator({ share: "NotAllowedError" });
  assert.equal(await share(DATA, nav), "Link copied");
  assert.deepEqual(calls, [
    ["share", DATA],
    ["copy", DATA.url],
  ]);
});

test("share: no share sheet copies the link", async () => {
  const { nav, calls } = fakeNavigator();
  assert.equal(await share(DATA, nav), "Link copied");
  assert.deepEqual(calls, [["copy", DATA.url]]);
});

test("share: a refused copy, or no clipboard, says so", async () => {
  assert.equal(await share(DATA, fakeNavigator({ clipboard: "denied" }).nav), "Couldn't copy the link");
  assert.equal(await share(DATA, fakeNavigator({ clipboard: "none" }).nav), "Couldn't copy the link");
});
