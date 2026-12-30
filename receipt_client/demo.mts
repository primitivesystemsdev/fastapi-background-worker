import assert from "node:assert/strict";
import createClient from "openapi-fetch";
import type { paths } from "./payment.d.ts";
import { readMatch, route } from "./read-match.mts";
import fixture from "./trace.json" with { type: "json" };

const { approval, exchanges } = fixture;
const lost = new Error("Lost reply after acceptance");
let posts = 0;

// Replay the real app's responses. No network, login or browser.
function client(owner: number) {
  return createClient<paths>({
    baseUrl: "http://synthetic.invalid",
    async fetch(request) {
      const next = exchanges.shift();
      assert(next);
      assert.equal(request.url, next.url);
      assert.equal(request.method, next.method);
      assert.equal(owner, next.owner);
      assert.equal(request.body, null);
      if (request.method === "POST") {
        assert.equal(++posts, 1);
        assert.equal(next.status, 202);
        throw lost;
      }
      assert.equal(request.cache, "no-store");
      assert.equal(request.redirect, "error");
      return new Response(next.body, {
        status: next.status,
        headers: { "Content-Type": next.mime },
      });
    },
  });
}

const params = { path: { key: approval.id } };
await assert.rejects(client(1).POST(route, { params }), (error: unknown) => error === lost);
const pending = await readMatch(client(1), approval);
assert.equal(pending.state, "pending");

// The capture ran the worker here. A different owner cannot read this report.
await assert.rejects(readMatch(client(2), approval), /Receipt unavailable 404/);
const done = await readMatch(client(1), approval);
if (done.state !== "succeeded") throw Error("Still pending");
assert.equal(done.result.minimumInvoices, 2);
assert.equal(posts, 1);
assert.equal(exchanges.length, 0);
console.log("One POST, lost 202, pending GET, other owner 404, succeeded GET, minimumInvoices=2");
