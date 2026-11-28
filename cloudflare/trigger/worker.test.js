// Tests for cloudflare/trigger/worker.js. Run:
// node --test cloudflare/trigger/*.test.js
//
// No test touches the network: `fetch` is a stand-in that records the
// request and answers as GitHub does (status codes and error bodies from
// GitHub's REST docs for "Create a workflow dispatch event").

import assert from "node:assert/strict";
import { test } from "node:test";

import worker, { DISPATCH_URL, dispatchPublish } from "./worker.js";

/** A `fetch` that records its calls and answers `status` with `body`. */
function fakeFetch(status, body = "") {
  const calls = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return new Response(status === 204 ? null : body, { status });
  };
  return { fetchImpl, calls };
}

test("dispatchPublish posts ref main to publish.yml's dispatches", async () => {
  const { fetchImpl, calls } = fakeFetch(204);
  await dispatchPublish("github_pat_test", fetchImpl);

  assert.equal(calls.length, 1);
  const [{ url, init }] = calls;
  assert.equal(
    url,
    "https://api.github.com/repos/z-clement/septa-detours/actions/workflows/publish.yml/dispatches",
  );
  assert.equal(DISPATCH_URL, url);
  assert.deepEqual(init, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: "Bearer github_pat_test",
      "User-Agent": "septa-detours-trigger/0.1",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: '{"ref":"main"}',
  });
});

test("dispatchPublish throws GitHub's status and message on a bad token", async () => {
  const body =
    '{"message":"Bad credentials","documentation_url":"https://docs.github.com/rest","status":"401"}';
  const { fetchImpl } = fakeFetch(401, body);
  await assert.rejects(dispatchPublish("expired", fetchImpl), {
    message: `GitHub answered 401: ${body}`,
  });
});

test("dispatchPublish throws on a 200: only 204 means queued", async () => {
  // A success code, but not the one dispatches returns: a sign the URL
  // points somewhere else, so it must not pass silently.
  const { fetchImpl } = fakeFetch(200, "{}");
  await assert.rejects(dispatchPublish("t", fetchImpl), {
    message: "GitHub answered 200: {}",
  });
});

test("dispatchPublish throws on a wrong workflow or ref (404, 422)", async () => {
  for (const [status, message] of [
    [404, "Not Found"],
    [422, "No ref found for: main"],
  ]) {
    const body = JSON.stringify({ message, status: String(status) });
    const { fetchImpl } = fakeFetch(status, body);
    await assert.rejects(dispatchPublish("t", fetchImpl), {
      message: `GitHub answered ${status}: ${body}`,
    });
  }
});

test("scheduled reads the token from env and uses the global fetch", async (t) => {
  const { fetchImpl, calls } = fakeFetch(204);
  t.mock.method(globalThis, "fetch", fetchImpl);
  await worker.scheduled({}, { GITHUB_TOKEN: "from_env" }, {});

  assert.equal(calls.length, 1);
  assert.equal(calls[0].init.headers.Authorization, "Bearer from_env");
});

test("scheduled rejects when the dispatch fails, so Cloudflare logs it", async (t) => {
  const { fetchImpl } = fakeFetch(401, '{"message":"Bad credentials"}');
  t.mock.method(globalThis, "fetch", fetchImpl);
  await assert.rejects(worker.scheduled({}, { GITHUB_TOKEN: "expired" }, {}), {
    message: 'GitHub answered 401: {"message":"Bad credentials"}',
  });
});
