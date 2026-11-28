// Tests for cloudflare/trigger/worker.js. Run:
// node --test cloudflare/trigger/*.test.js
//
// No test touches the network: the global `fetch` is replaced by a
// stand-in that records the request and answers as GitHub does (status
// codes and error bodies from GitHub's REST docs for "Create a workflow
// dispatch event"). Only the default export is tested: it's the only one
// (see worker.js).

import assert from "node:assert/strict";
import { test } from "node:test";

import worker from "./worker.js";

/** Replace `fetch` for test `t` with one that records its calls and
 * answers `status` with `body`; returns the calls. */
function fakeFetch(t, status, body = "") {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push({ url, init });
    return new Response(status === 204 ? null : body, { status });
  });
  return calls;
}

/** Run the cron handler as Cloudflare does, with `token` as the secret. */
function runCron(token) {
  return worker.scheduled({ cron: "*/15 * * * *" }, { GITHUB_TOKEN: token }, {});
}

test("the module exports only the default handler", async () => {
  const module = await import("./worker.js");
  assert.deepEqual(Object.keys(module), ["default"]);
  assert.deepEqual(Object.keys(worker), ["scheduled"]);
});

test("scheduled posts ref main to publish.yml's dispatches, with the env token", async (t) => {
  const calls = fakeFetch(t, 204);
  await runCron("github_pat_test");

  assert.deepEqual(calls, [
    {
      url: "https://api.github.com/repos/z-clement/septa-detours/actions/workflows/publish.yml/dispatches",
      init: {
        method: "POST",
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: "Bearer github_pat_test",
          "User-Agent": "septa-detours-trigger/0.1",
          "X-GitHub-Api-Version": "2022-11-28",
        },
        body: '{"ref":"main"}',
      },
    },
  ]);
});

test("scheduled rejects with GitHub's status and message on a bad token", async (t) => {
  const body =
    '{"message":"Bad credentials","documentation_url":"https://docs.github.com/rest","status":"401"}';
  fakeFetch(t, 401, body);
  await assert.rejects(runCron("expired"), { message: `GitHub answered 401: ${body}` });
});

test("scheduled rejects a 200: only 204 means queued", async (t) => {
  // A success code, but not the one dispatches returns: a sign the URL
  // points somewhere else, so it must not pass silently.
  fakeFetch(t, 200, "{}");
  await assert.rejects(runCron("t"), { message: "GitHub answered 200: {}" });
});

test("scheduled rejects a token without access or a wrong ref (403, 404, 422)", async (t) => {
  for (const [status, message] of [
    [403, "Resource not accessible by personal access token"],
    [404, "Not Found"],
    [422, "No ref found for: main"],
  ]) {
    const body = JSON.stringify({ message, status: String(status) });
    fakeFetch(t, status, body);
    await assert.rejects(runCron("t"), { message: `GitHub answered ${status}: ${body}` });
    t.mock.restoreAll();
  }
});
