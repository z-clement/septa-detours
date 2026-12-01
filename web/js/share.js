// Sharing the page's link: the device's share sheet where there is one,
// else the link copied.
//
// No DOM: the browser's `navigator` comes in as an argument, so
// `node --test` can run it with a stand-in.

/**
 * Share `data` and say how it went, for the Share button.
 *
 * The share sheet where there is one; otherwise, or when it fails, the
 * link copied. A closed share sheet (AbortError) is the rider's choice:
 * nothing to say.
 *
 * @param {{title: string, text: string, url: string}} data format.js's `shareData`
 * @param {{share?: (data: object) => Promise<void>,
 *   clipboard?: {writeText: (text: string) => Promise<void>}}} nav `navigator`
 * @returns {Promise<string | null>} the button's word, or null for none
 */
export async function share(data, nav) {
  if (typeof nav.share === "function") {
    try {
      await nav.share(data);
      return null;
    } catch (err) {
      if (err.name === "AbortError") {
        return null;
      }
    }
  }
  try {
    await nav.clipboard.writeText(data.url);
    return "Link copied";
  } catch {
    return "Couldn't copy the link";
  }
}
