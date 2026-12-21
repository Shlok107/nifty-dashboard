import { describe, expect, it } from "vitest";
import fixture from "../fixtures/snapshot.json";
import { applyLive, parseQuote } from "@/lib/live";
import { getModule, type Snapshot } from "@/lib/types";

const body = { ltp: 25591.65, change: -136.9, change_pct: -0.53, prev_close: 25728.55, at: "2026-12-21T11:31:00+05:30", source: "NSE" };
const snap = fixture as unknown as Snapshot;

describe("live price", () => {
  it("reads the feed and rejects junk", () => {
    expect(parseQuote(body)).toMatchObject({ ltp: 25591.65, change: -136.9, at: "2026-12-21T11:31:00+05:30" });
    expect(() => parseQuote({ ...body, ltp: "25591" })).toThrow();
    expect(() => parseQuote({ error: "NSE answered 403" })).toThrow();
    expect(() => parseQuote(null)).toThrow();
  });

  it("updates the index only when the quote is newer", () => {
    const q = parseQuote(body);
    const at = Date.parse(q.at);
    const idx = getModule(applyLive(snap, q, at + 5_000), "index_stats");
    const old = getModule(snap, "index_stats");
    expect(idx.data.ltp).toBe(25591.65);
    expect(idx.meta).toMatchObject({ mode: "live", as_of_ist: q.at });
    const { low, high } = idx.data.day; // the published range, widened to take in the live price
    expect(low).toBeLessThanOrEqual(Math.min(old.data.day.low, 25591.65));
    expect(high).toBeGreaterThanOrEqual(Math.max(old.data.day.high, 25591.65));
    expect(idx.data.day.position).toBeCloseTo((25591.65 - low) / (high - low));
    const older = applyLive(snap, { ...q, at: "2000-01-01T09:15:00+05:30" }, Date.parse("2000-01-01T09:15:05+05:30"));
    expect(getModule(older, "index_stats")).toBe(old);
    expect(applyLive(snap, q, at + 6 * 60_000)).toBe(snap); // NSE stopped updating: ignored

  });
});
