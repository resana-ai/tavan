import type { AttemptView, Item } from "@/lib/types";
import type { Store } from "./types";

// This is a receipt for one interrupted tab, not permission to read or write an
// attempt. Store neither the question text nor a second copy of the answer.
const TAB = "tavan.practice.v1";
const ACTIVE = "tavan.practice.active";
const WINDOW = 10 * 60_000;
const LAST_REJOIN = "tavan.rejoin.at";

/** A quick reconnect can happen while the cached public shell is hydrating.
 * Reload once for that missed event. An online network can still have an
 * unreachable origin, so keep a per-tab timestamp to bound reloads. */
export function watchReconnection(resume: () => void) {
  const rejoin = (missed: boolean) => {
    try {
      const now = Date.now();
      const previous = Number(sessionStorage.getItem(LAST_REJOIN));
      if (missed && now >= previous && now - previous < 30_000) return;
      sessionStorage.setItem(LAST_REJOIN, String(now));
    } catch {
      if (missed) return;
    }
    resume();
  };
  const online = () => rejoin(false);
  window.addEventListener("online", online);
  if (navigator.onLine) rejoin(true);
  return () => window.removeEventListener("online", online);
}

interface Bookmark {
  generation: string;
  until: number;
  attempt: string;
  item: string;
  section: number;
  n: number;
  kind: Item["type"];
  options: string[];
  path: string;
}

export function forgetPractice() {
  try {
    sessionStorage.removeItem(TAB);
    localStorage.removeItem(ACTIVE);
  } catch {
    /* Disabled storage must not block the normal player. */
  }
}

export function rememberPractice(attempt: AttemptView, item: Item, section: number, n: number) {
  // A real question is loaded again. A future outage can rejoin immediately.
  try {
    sessionStorage.removeItem(LAST_REJOIN);
  } catch {
    /* Storage is optional. */
  }
  const part = attempt.sections[section];
  const path = `${attempt.locale === "en" ? "/en" : ""}/a/${attempt.id}/s/${section}/q/${n}`;
  if (
    attempt.mode !== "practice" ||
    attempt.status !== "in_progress" ||
    attempt.simulate ||
    attempt.deadline_at !== null ||
    attempt.time_remaining_s !== null ||
    attempt.signals?.some((signal) => !["paste", "tab_hidden", "fullscreen_exit"].includes(signal)) ||
    !part ||
    part.timed ||
    part.closed ||
    part.coding ||
    item.coding ||
    location.pathname !== path ||
    location.search ||
    location.hash
  )
    return;
  try {
    const active = currentPractice(path);
    if (active?.item === item.id && active.until - Date.now() > WINDOW - 60_000) return;
    const bookmark: Bookmark = {
      path,
      generation: crypto.randomUUID(),
      until: Date.now() + WINDOW,
      attempt: attempt.id,
      section,
      n,
      item: item.id,
      kind: item.type,
      options: item.options.map((o) => o.id),
    };
    localStorage.setItem(ACTIVE, bookmark.generation);
    sessionStorage.setItem(TAB, JSON.stringify(bookmark));
  } catch {
    /* The normal answer queue does not depend on the receipt. */
  }
}

export function currentPractice(path: string, now = Date.now()): Bookmark | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(TAB) ?? "null") as Bookmark | null;
    if (
      saved &&
      saved.path === path &&
      saved.until > now &&
      saved.until <= now + WINDOW &&
      saved.generation === localStorage.getItem(ACTIVE)
    )
      return saved;
  } catch {
    /* A missing or corrupt bookmark has no recovery preview. */
  }
  return null;
}

export async function pendingPractice(store: Store, path: string) {
  const bookmark = currentPractice(path);
  if (!bookmark) return null;
  const local = await store.getAnswer(`${bookmark.attempt}:${bookmark.item}`);
  if (
    !local?.dirty ||
    local.rejected ||
    local.attemptId !== bookmark.attempt ||
    local.section !== bookmark.section ||
    local.itemId !== bookmark.item ||
    currentPractice(path)?.generation !== bookmark.generation
  )
    return null;
  const value = local.body.answer as { choice_ids?: unknown; text?: unknown; value?: unknown } | undefined;
  const selected = Array.isArray(value?.choice_ids) ? value.choice_ids : [];
  return {
    generation: bookmark.generation,
    until: bookmark.until,
    question: bookmark.n + 1,
    single: bookmark.kind === "mcq_single",
    options: bookmark.options.map((id) => selected.includes(id)),
    text: typeof value?.text === "string" ? value.text : typeof value?.value === "string" ? value.value : null,
  };
}
