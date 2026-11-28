// A Cloudflare Worker that starts the publish workflow every 15 minutes.
//
// GitHub's own schedule drops most runs (docs/backlog.md, "A reliable
// 15-minute trigger"), so this calls the workflow_dispatch API instead,
// as the "Run workflow" button does. GitHub's schedule stays on as a
// backup: publish.yml's concurrency group queues runs that overlap.
//
// Deployed by pasting into the Cloudflare dashboard (docs/operating.md),
// so this file is the source of truth: paste it again after a change.
// Needs one secret, GITHUB_TOKEN: a fine-grained token for this repo
// only, with "Actions: read and write".
//
// The default export is the only export: Cloudflare reads named exports
// as entrypoints (classes or handlers), so a plain constant or function
// there can make the upload fail. The tests drive `scheduled` instead.

/** The workflow to start: publish.yml on main. */
const DISPATCH_URL =
  "https://api.github.com/repos/z-clement/septa-detours/actions/workflows/publish.yml/dispatches";

/** GitHub rejects requests without a User-Agent. */
const USER_AGENT = "septa-detours-trigger/0.1";

/**
 * Start the publish workflow once.
 *
 * GitHub answers 204 (no body) when the run is queued. Anything else is
 * thrown with GitHub's own message, so Cloudflare marks the cron run as
 * failed and logs why (e.g. 401 "Bad credentials" once the token expires).
 *
 * @param {string} token the fine-grained GitHub token
 * @returns {Promise<void>}
 */
async function dispatchPublish(token) {
  const response = await fetch(DISPATCH_URL, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "User-Agent": USER_AGENT,
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (response.status !== 204) {
    const detail = await response.text();
    throw new Error(`GitHub answered ${response.status}: ${detail}`);
  }
}

export default {
  /** Cloudflare's Cron Trigger calls this, every 15 minutes (the
   * schedule is set in the dashboard, see docs/operating.md). */
  async scheduled(_controller, env, _ctx) {
    await dispatchPublish(env.GITHUB_TOKEN);
  },
};
