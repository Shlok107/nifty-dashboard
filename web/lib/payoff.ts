import type { ModuleOf } from "./types";

export interface Leg {
  strike: number;
  kind: "CE" | "PE";
  side: 1 | -1;
  lots: number;
  premium: number;
}

export interface PayoffSummary {
  breakevens: number[];
  maxProfit: number | null; // null = unlimited
  maxLoss: number | null;
}

export function payoffAt(legs: Leg[], price: number, lot: number): number {
  return legs.reduce((sum, g) => {
    const intrinsic = Math.max(0, g.kind === "CE" ? price - g.strike : g.strike - price);
    return sum + g.side * (intrinsic - g.premium) * g.lots * lot;
  }, 0);
}

/** Same rules as backend/app/analytics/options.py: linear between strikes, so only the corners matter. */
export function summarise(legs: Leg[], lot: number): PayoffSummary {
  const xs = [...new Set([0, ...legs.map((g) => g.strike)])].sort((a, b) => a - b);
  const ys = xs.map((x) => payoffAt(legs, x, lot));
  const slope = legs.filter((g) => g.kind === "CE").reduce((s, g) => s + g.side * g.lots * lot, 0);
  const breakevens = xs.filter((x, i) => x > 0 && ys[i] === 0);
  for (let i = 0; i + 1 < xs.length; i++) {
    if (ys[i] * ys[i + 1] < 0) breakevens.push(xs[i] + ((xs[i + 1] - xs[i]) * -ys[i]) / (ys[i + 1] - ys[i]));
  }
  const last = ys[ys.length - 1];
  if (slope && -last / slope > 0) breakevens.push(xs[xs.length - 1] - last / slope);
  return {
    breakevens: breakevens.sort((a, b) => a - b),
    maxProfit: slope > 0 ? null : Math.max(...ys),
    maxLoss: slope < 0 ? null : Math.min(...ys),
  };
}

type Chain = Pick<ModuleOf<"options">["data"], "strikes" | "atm_strike">;

export function premiumFor(chain: Chain, strike: number, kind: "CE" | "PE"): number {
  const row = chain.strikes.find((s) => s.strike === strike);
  return (kind === "CE" ? row?.ce_ltp : row?.pe_ltp) ?? 0;
}

export const PRESETS = ["Long straddle", "Short straddle", "Long strangle", "Short strangle", "Iron condor"] as const;
export type Preset = (typeof PRESETS)[number];

export function presetLegs(preset: Preset, chain: Chain): Leg[] {
  const atm = chain.atm_strike;
  const leg = (offset: number, kind: "CE" | "PE", side: 1 | -1): Leg => ({
    strike: atm + offset, kind, side, lots: 1, premium: premiumFor(chain, atm + offset, kind),
  });
  switch (preset) {
    case "Long straddle": return [leg(0, "CE", 1), leg(0, "PE", 1)];
    case "Short straddle": return [leg(0, "CE", -1), leg(0, "PE", -1)];
    case "Long strangle": return [leg(200, "CE", 1), leg(-200, "PE", 1)];
    case "Short strangle": return [leg(200, "CE", -1), leg(-200, "PE", -1)];
    case "Iron condor": return [leg(-400, "PE", 1), leg(-200, "PE", -1), leg(200, "CE", -1), leg(400, "CE", 1)];
  }
}
