import { act, renderHook } from "@testing-library/react";
import { fireEvent } from "@testing-library/dom";
import { describe, expect, it, vi } from "vitest";
import { freshen } from "@/lib/api";
import type { Snapshot } from "@/lib/types";
import { asOf, lakh, num, signed } from "@/lib/format";
import { payoffAt, presetLegs, summarise, type Leg } from "@/lib/payoff";
import { place } from "@/components/modules/M02Levels";
import { useShortcuts } from "@/lib/shortcuts";
import { load, save, useStored } from "@/lib/storage";
import { triggered, type Alert } from "@/lib/watch";

const leg = (strike: number, kind: "CE" | "PE", side: 1 | -1, premium: number): Leg => ({ strike, kind, side, premium, lots: 1 });

describe("payoff (same cases as the backend tests)", () => {
  it("straddles", () => {
    const long = summarise([leg(100, "CE", 1, 5), leg(100, "PE", 1, 4)], 65);
    expect(long).toEqual({ breakevens: [91, 109], maxProfit: null, maxLoss: -585 });
    const short = summarise([leg(100, "CE", -1, 5), leg(100, "PE", -1, 4)], 65);
    expect(short).toEqual({ breakevens: [91, 109], maxProfit: 585, maxLoss: null });
  });
  it("iron condor", () => {
    const legs = [leg(90, "PE", 1, 1), leg(95, "PE", -1, 2), leg(105, "CE", -1, 2), leg(110, "CE", 1, 1)];
    expect(summarise(legs, 1)).toEqual({ breakevens: [93, 107], maxProfit: 2, maxLoss: -3 });
    expect(payoffAt(legs, 100, 1)).toBe(2);
  });
  it("presets prefill premiums from the chain", () => {
    const row = { ce_oi: 0, ce_oi_change: 0, ce_volume: 0, ce_iv: null, pe_oi: 0, pe_oi_change: 0, pe_volume: 0, pe_iv: null };
    const chain = { atm_strike: 100, strikes: [{ ...row, strike: 100, ce_ltp: 7, pe_ltp: 6 }] };
    expect(presetLegs("Short straddle", chain).map((g) => [g.side, g.premium])).toEqual([[-1, 7], [-1, 6]]);
  });
});

describe("format", () => {
  it("groups and signs the Indian way", () => {
    expect(num(1234567.891)).toBe("12,34,567.89");
    expect(signed(-3.2)).toBe("−3.20");
    expect(signed(3.2, 1, "%")).toBe("+3.2%");
    expect(num(null)).toBe("–");
    expect([lakh(202119), lakh(-41817), lakh(950)]).toEqual(["2.0L", "−42K", "950"]);
  });
  it("shows IST whatever the machine's zone is", () => {
    expect(asOf("2026-12-18T10:00:00Z", new Date("2026-12-18T12:00:00Z"))).toBe("15:30:00 IST");
    expect(asOf("2026-12-18T10:00:00Z", new Date("2026-12-20T12:00:00Z"))).toBe("18 Dec, 15:30:00 IST");
  });
});

describe("storage", () => {
  it("uses versioned keys and survives damage", () => {
    save("x", [1]);
    expect(localStorage.getItem("nmi:v1:x")).toBe("[1]");
    localStorage.setItem("nmi:v1:x", "{bad");
    expect(load("x", "fallback")).toBe("fallback");
  });
  it("useStored reloads what was saved", () => {
    const first = renderHook(() => useStored("list", ["a"]));
    act(() => first.result.current[1]((p) => [...p, "b"]));
    first.unmount();
    expect(renderHook(() => useStored<string[]>("list", [])).result.current[0]).toEqual(["a", "b"]);
  });
});

describe("shortcuts", () => {
  it("ignores typing, modifiers and unknown keys", () => {
    const seen = vi.fn((key: string) => key === "r");
    renderHook(() => useShortcuts(seen));
    const input = document.body.appendChild(document.createElement("input"));
    fireEvent.keyDown(input, { key: "r" });
    fireEvent.keyDown(window, { key: "r", ctrlKey: true });
    expect(seen).not.toHaveBeenCalled();
    expect(fireEvent.keyDown(window, { key: "r" })).toBe(false); // handled, so the default is prevented
    expect(fireEvent.keyDown(window, { key: "x" })).toBe(true);
    input.remove();
  });
});

describe("alerts", () => {
  it("fires only armed alerts whose condition holds", () => {
    const a = (id: string, op: Alert["op"], value: number, armed = true): Alert => ({ id, key: "nifty", op, value, armed });
    const list = [{ key: "nifty", name: "Nifty 50", value: 26000, change: 0 }];
    const all = [a("1", "above", 25900), a("2", "below", 25900), a("3", "above", 25900, false), { ...a("4", "above", 1), key: "gone" }];
    expect(triggered(all, list).map((x) => x.id)).toEqual(["1"]);
  });
});

describe("price ladder", () => {
  const zone = (mid: number) => ({ low: mid, high: mid, mid, distance_pct: (mid - 25000) / 250, strength: 1, labels: ["x"], significant: true });
  it("always shows the nearest support and resistance, on the correct side and without overlap", () => {
    const zones = [25400, 25012, 25005, 24995, 24600, 10000].map(zone);
    const near = (z: { mid: number }) => z.mid === 25005 || z.mid === 24995;
    const out = place(zones, 25000, 0.025, near);
    const top = (mid: number) => out.find((r) => r.zone.mid === mid)!.top;
    expect(top(25005)).toBeLessThan(216);
    expect(top(24995)).toBeGreaterThan(216);
    expect(out.map((r) => r.zone.mid).sort()).toEqual([24600, 24995, 25005, 25400]);
    const tops = [216, ...out.map((r) => r.top)].sort((a, b) => a - b);
    expect(tops.slice(1).every((t, i) => t - tops[i] >= 19)).toBe(true);
  });
});

describe("published page without a server", () => {
  const snap = (at: string, status: string, wait = 900) => ({
    generated_at_ist: at, market_status: status, next_poll_seconds: wait, modules: [{ meta: { mode: "live" } }, { meta: { mode: "seeded" } }],
  }) as unknown as Snapshot;
  const view = (s: Snapshot, now: string) => {
    const f = freshen(s, Date.parse(now));
    return [f.market_status, ...f.modules.map((m) => m.meta.mode)];
  };
  it("stops saying live when updates stop, and never upgrades simulated data", () => {
    const s = snap("2026-12-21T10:00:00+05:30", "open");
    expect(view(s, "2026-12-21T10:44:00+05:30")).toEqual(["open", "live", "seeded"]);
    expect(view(s, "2026-12-21T10:46:00+05:30")).toEqual(["open", "cached", "seeded"]);
  });
  it("moves the market badge between updates", () => {
    const s = snap("2026-12-21T08:48:00+05:30", "closed", 1800);
    expect(view(s, "2026-12-21T09:05:00+05:30")[0]).toBe("pre_open");
    expect(view(s, "2026-12-21T09:15:00+05:30")[0]).toBe("open");
    expect(view(snap("2026-12-25T10:00:00+05:30", "holiday"), "2026-12-25T10:20:00+05:30")[0]).toBe("holiday");
    expect(view(snap("2026-12-18T23:48:00+05:30", "closed", 1800), "2026-12-19T00:10:00+05:30")[0]).toBe("weekend");
  });
});
