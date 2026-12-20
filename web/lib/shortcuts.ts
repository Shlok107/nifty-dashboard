import { useEffect, useRef } from "react";

export const SHORTCUTS: [string, string][] = [
  ["1 – 9, 0", "Go to module 1 – 9, 10"],
  ["r", "Refresh the snapshot"],
  ["/", "Search news and the watchlist"],
  ["w", "Open the watchlist and alerts"],
  ["h", "Open the heavyweights table"],
  ["t", "Switch between dark and light"],
  ["?", "Show this list"],
  ["Esc", "Close what is open"],
];

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
}

/** Calls the handler for a plain key press. Ignores keys typed into fields and browser shortcuts. */
export function useShortcuts(onKey: (key: string) => boolean | void) {
  const handler = useRef(onKey);
  useEffect(() => {
    handler.current = onKey;
  });
  useEffect(() => {
    const listen = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
      if (isTyping(e.target)) {
        if (e.key === "Escape") (e.target as HTMLElement).blur();
        return;
      }
      if (handler.current(e.key)) e.preventDefault();
    };
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
}
