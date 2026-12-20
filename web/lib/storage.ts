import { useCallback, useEffect, useState } from "react";

const PREFIX = "nmi:v1:";

export function load<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(PREFIX + key);
    return raw === null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback; // blocked storage or damaged value
  }
}

export function save(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(PREFIX + key, JSON.stringify(value));
  } catch {
    // private mode or full storage: the setting lasts for this visit only
  }
}

/** useState that survives reloads. Starts from the fallback so the static HTML and first render agree. */
export function useStored<T>(key: string, fallback: T): [T, (next: T | ((prev: T) => T)) => void] {
  const [value, setValue] = useState(fallback);
  useEffect(() => setValue((prev) => load(key, prev)), [key]);
  const update = useCallback(
    (next: T | ((prev: T) => T)) =>
      setValue((prev) => {
        const v = typeof next === "function" ? (next as (p: T) => T)(prev) : next;
        save(key, v);
        return v;
      }),
    [key],
  );
  return [value, update];
}
