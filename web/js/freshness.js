// The banners about the data's age: detours getting old (format.js's
// `staleNotice`), and newer ones published since the page loaded.

import { isNewerExport, latestVersion } from "./data.js";
import { staleNotice } from "./format.js";

/** How often an open page asks whether newer detours are out (the job
 * publishes every 15 minutes; a 304 when nothing changed). */
const UPDATE_CHECK_MS = 5 * 60_000;

/**
 * Show the old-data banner now, and from then on offer a reload when a
 * newer export is out. Returns `showStale`, for each tick of the clock.
 *
 * @param {object} status status.json
 * @param {{stale: HTMLElement, update: HTMLElement}} banners
 * @param {() => Date} clock the page's time now (the store's `now`)
 * @returns {(now: Date) => void}
 */
export function wireFreshness(status, { stale, update }, clock) {
  let updateOffered = false;
  /** The old-data banner at `now` (empty, so hidden, while fresh, or once
   * a reload to newer detours is offered). Only rewritten when the text
   * changes: the clock ticks every minute, and a screen reader may
   * announce a rewritten role="status" again. */
  const showStale = (now) => {
    const text = updateOffered ? "" : (staleNotice(status, now) ?? "");
    if (stale.textContent !== text) {
      stale.textContent = text;
    }
  };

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
        if (!updateOffered && isNewerExport(status.generated_at, latest)) {
          updateOffered = true;
          const reload = document.createElement("button");
          reload.type = "button";
          reload.textContent = "Reload";
          reload.addEventListener("click", () => window.location.reload());
          update.replaceChildren("Newer detours are available. ", reload);
          showStale(clock());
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
  showStale(clock());
  return showStale;
}
