import { describe, expect, it } from "vitest";
import fixture from "../fixtures/snapshot.json";
import { applyLive, parseQuote } from "@/lib/live";
import { getModule, type Snapshot } from "@/lib/types";

const body = { data: { pricecurrent: "25591.65", pricechange: "-136.9000", pricepercentchange: "-0.5373", LOW: "25551.10", HIGH: "25761.15", priceprevclose: "25728.55", lastupd: "2026-12-21 11:31:32" } };
const snap = fixture as unknown as Snapshot;

describe("live price", () => {
  it("reads the feed and rejects junk", () => {
    expect(parseQuote(body)).toMatchObject({ ltp: 25591.65, change: -136.9, at: "2026-12-21T11:31:32+05:30" });
    expect(() => parseQuote({ data: { ...body.data, pricecurrent: "-" } })).toThrow();
    expect(() => parseQuote(null)).toThrow();
  });

  it("updates the index only when the quote is newer", () => {
    const q = parseQuote(body);
    const at = Date.parse(q.at);
    const idx = getModule(applyLive(snap, q, at + 5_000), "index_stats");
    const old = getModule(snap, "index_stats");
    expect(idx.data.ltp).toBe(25591.65);
    expect(idx.meta).toMatchObject({ mode: "live", as_of_ist: q.at });
    expect(idx.data.day.position).toBeCloseTo((25591.65 - 25551.1) / (25761.15 - 25551.1));
    const older = applyLive(snap, { ...q, at: "2000-01-01T09:15:00+05:30" }, Date.parse("2000-01-01T09:15:05+05:30"));
    expect(getModule(older, "index_stats")).toBe(old);
    expect(applyLive(snap, q, at + 120_000)).toBe(snap); // a frozen feed is ignored

  });
});
