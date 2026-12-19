import { useCallback, useSyncExternalStore } from "react";

/** What was typed on this page: it wins over the storage, which private mode or a full disk may refuse. */
const typed = new Map<string, string>();
const listeners = new Set<() => void>();
const key = (attemptId: string) => `tavan.scratch.${attemptId}`;

function read(attemptId: string): string {
  const mine = typed.get(attemptId);
  if (mine !== undefined) return mine;
  try {
    return localStorage.getItem(key(attemptId)) ?? "";
  } catch {
    return "";
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** The scratchpad of one attempt. It stays on this device; the server renders it empty. */
export function useScratch(attemptId: string): [string, (text: string) => void] {
  const text = useSyncExternalStore(
    subscribe,
    () => read(attemptId),
    () => "",
  );
  const write = useCallback(
    (next: string) => {
      typed.set(attemptId, next);
      try {
        localStorage.setItem(key(attemptId), next);
      } catch {
        /* kept in memory until the page is closed */
      }
      listeners.forEach((listener) => listener());
    },
    [attemptId],
  );
  return [text, write];
}
