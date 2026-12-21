// node --test relay/worker.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { nseTime, toQuote } from "./worker.js";

const body = { marketState: [
  { market: "Capital Market", index: "NIFTY 50", tradeDate: "21-Dec-2026 12:02", last: 25579.35, variation: -149.20000000000073, percentChange: -0.58 },
  { market: "Currency", index: "", tradeDate: "21-Dec-2026", last: "", variation: "" },
] };

test("reads NSE's IST minute", () => assert.equal(nseTime("21-Dec-2026 12:00"), Date.parse("2026-12-21T12:00:00+05:30")));

test("turns NSE's market status into a quote stamped with NSE's minute", () => {
  assert.deepEqual(toQuote(body), { ltp: 25579.35, change: -149.2, change_pct: -0.58, prev_close: 25728.55, at: "2026-12-21T12:02:00+05:30", source: "NSE" });
});

test("rejects junk", () => {
  assert.throws(() => toQuote({ marketState: [{ ...body.marketState[0], tradeDate: "21-Dec-2026" }] }));
  assert.throws(() => toQuote({}));
});
