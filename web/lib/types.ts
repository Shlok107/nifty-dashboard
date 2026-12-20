import type { components } from "./types.gen";

type S = components["schemas"];
export type Snapshot = S["Snapshot"];
export type AnyModule = Snapshot["modules"][number];
export type ModuleKey = AnyModule["key"];
export type ModuleOf<K extends ModuleKey> = Extract<AnyModule, { key: K }>;
export type Meta = S["Meta"];
export type Mode = Meta["mode"];
export type ChartData = S["ChartData"];
export type Timeframe = ChartData["timeframe"];
export type OptionsModule = S["OptionsModule"];
export type NewsItem = S["NewsItem"];
export type CalendarEvent = S["CalendarEvent"];
export type Range = S["Range"];
export type Zone = S["Zone"];

export function getModule<K extends ModuleKey>(snap: Snapshot, key: K): ModuleOf<K> {
  return snap.modules.find((m) => m.key === key) as ModuleOf<K>;
}
