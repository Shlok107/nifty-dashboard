const cache = new Map<number, Intl.NumberFormat>();

function nf(digits: number) {
  let f = cache.get(digits);
  if (!f) {
    f = new Intl.NumberFormat("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
    cache.set(digits, f);
  }
  return f;
}

export const DASH = "–";

export function num(v: number | null | undefined, digits = 2): string {
  return v == null ? DASH : nf(digits).format(v).replace("-", "−");
}

export function signed(v: number | null | undefined, digits = 2, suffix = ""): string {
  if (v == null) return DASH;
  return `${v > 0 ? "+" : ""}${num(v, digits)}${suffix}`;
}

/** 12,34,567 -> 12.3L, the unit Indian option chains use. */
export function lakh(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e7) return `${num(v / 1e7, 1)}Cr`;
  return a >= 1e5 ? `${num(v / 1e5, 1)}L` : a >= 1e3 ? `${num(v / 1e3, 0)}K` : num(v, 0);
}

const IST = "Asia/Kolkata";
const clock = new Intl.DateTimeFormat("en-GB", { timeZone: IST, hour: "2-digit", minute: "2-digit", second: "2-digit" });
const short = new Intl.DateTimeFormat("en-GB", { timeZone: IST, day: "numeric", month: "short" });
const dayKey = new Intl.DateTimeFormat("en-CA", { timeZone: IST });

/** "10:42:15 IST", with the date in front when it is not today. */
export function asOf(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const time = `${clock.format(d)} IST`;
  return dayKey.format(d) === dayKey.format(now) ? time : `${short.format(d)}, ${time}`;
}

export function newsTime(iso: string, dateOnly: boolean): string {
  const d = new Date(iso);
  return dateOnly ? short.format(d) : `${short.format(d)}, ${clock.format(d).slice(0, 5)}`;
}

/** "2026-12-22" -> "Tue 22 Dec" */
export function day(iso: string): string {
  return new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
    timeZone: "UTC", weekday: "short", day: "numeric", month: "short",
  });
}

export function ago(iso: string, now: number): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  return s < 86400 ? `${Math.floor(s / 3600)} h ago` : `${Math.floor(s / 86400)} d ago`;
}
