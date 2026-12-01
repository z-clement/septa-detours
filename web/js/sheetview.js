// The mobile bottom sheet's DOM: its height, the handle's tap, and
// dragging it from the header. What a height means is sheet.js's; where it
// rests is the store's (state.js).

import {
  SHEET_STOPS,
  dragVelocity,
  draggedPx,
  nextStop,
  releasedSheet,
  sheetPx,
} from "./sheet.js";

/**
 * Wire the sheet to the store: tapping the handle, dragging the header,
 * and a resized viewport. Sets the sheet from the store's state now, and
 * returns the function that does it, for each later change.
 *
 * @param {ReturnType<import("./state.js").createState>} store
 * @param {object} elements
 * @param {HTMLElement} elements.sidebar the sheet
 * @param {HTMLElement} elements.handle its handle (a button)
 * @param {HTMLElement[]} elements.grips where a drag may start: the handle
 *   and the status line, not the search box (a drag there would fight
 *   typing)
 * @param {MediaQueryList} elements.narrow whether the sidebar is a sheet
 * @returns {(state: {sheet: number}) => void}
 */
export function wireSheet(store, { sidebar, handle, grips, narrow }) {
  const applySheet = ({ sheet }) => {
    const viewportHeight = window.innerHeight;
    const px = sheetPx(sheet, viewportHeight);
    const peeking = px === sheetPx(SHEET_STOPS.peek, viewportHeight);
    // app.css hides all but the status at peek.
    sidebar.dataset.sheet = peeking ? "peek" : "open";
    // On <html>: the sheet and MapLibre's bottom controls both read it.
    document.documentElement.style.setProperty("--sheet-height", `${px}px`);
    // Whether the next tap raises or lowers it.
    const raises = sheetPx(nextStop(sheet, viewportHeight), viewportHeight) > px;
    handle.setAttribute("aria-label", raises ? "Show more of the panel" : "Show less of the panel");
    handle.setAttribute("aria-expanded", String(!peeking));
  };
  handle.addEventListener("click", () => {
    // A drag that started on the handle ends in a click too: not a tap.
    if (!dragJustEnded) {
      store.cycleSheet(window.innerHeight);
    }
  });

  // Dragging: the sheet follows the finger through `--sheet-height`
  // alone, with no store update until it's let go (sheet.js's `releasedSheet`: a flick goes to the next
  // stop, otherwise it stays). The map's fit and pan read the store, so
  // they only change then.
  let drag = null;
  let dragJustEnded = false;
  const startDrag = (event) => {
    if (!narrow.matches || !event.isPrimary || event.button !== 0) {
      return;
    }
    drag = {
      startY: event.clientY,
      startPx: sheetPx(store.get().sheet, window.innerHeight),
      px: null, // null until it moves far enough to be a drag
      samples: [{ t: event.timeStamp, y: event.clientY }],
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const moveDrag = (event) => {
    if (drag === null) {
      return;
    }
    const px = draggedPx(
      { startY: drag.startY, startPx: drag.startPx, dragging: drag.px !== null },
      event.clientY,
      window.innerHeight,
    );
    if (px === null) {
      return; // still a tap
    }
    if (drag.px === null) {
      document.documentElement.classList.add("sheet-dragging"); // no transition
    }
    drag.px = px;
    drag.samples.push({ t: event.timeStamp, y: event.clientY });
    document.documentElement.style.setProperty("--sheet-height", `${drag.px}px`);
  };
  const endDrag = (event) => {
    if (drag === null) {
      return;
    }
    const { px, samples } = drag;
    drag = null;
    if (px === null) {
      return; // a tap: the click handler has it
    }
    document.documentElement.classList.remove("sheet-dragging");
    dragJustEnded = true;
    setTimeout(() => {
      dragJustEnded = false;
    }, 0);
    // A cancelled pointer (the browser took over) has no flick.
    const velocity = event.type === "pointercancel" ? 0 : dragVelocity(samples);
    store.setSheet(releasedSheet(px, velocity, window.innerHeight));
    applySheet(store.get()); // also when it lands on the same height
  };
  for (const grip of grips) {
    grip.addEventListener("pointerdown", startDrag);
    grip.addEventListener("pointermove", moveDrag);
    grip.addEventListener("pointerup", endDrag);
    grip.addEventListener("pointercancel", endDrag);
  }
  // Heights are fractions of the viewport (rotation, the URL bar).
  window.addEventListener("resize", () => applySheet(store.get()));
  applySheet(store.get());
  return applySheet;
}
