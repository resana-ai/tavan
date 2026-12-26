import "fake-indexeddb/auto";
import { act, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Recovery } from "@/app/[locale]/offline/recovery";
import { ServiceWorker } from "@/components/service-worker";
import en from "@/i18n/messages/en.json";
import type { AttemptView, Item } from "@/lib/types";
import {
  currentPractice,
  forgetPractice,
  pendingPractice,
  rememberPractice,
  watchReconnection,
} from "./practice-recovery";
import { openStore } from "./store";
import type { LocalAnswer, Store } from "./types";

const path = "/en/a/att_private/s/0/q/0";
const test = {
  id: "att_private",
  locale: "en",
  status: "in_progress",
  mode: "practice",
  deadline_at: null,
  signals: ["paste", "tab_hidden", "fullscreen_exit"],
  time_remaining_s: null,
  sections: [{ index: 0 }],
} as AttemptView;
const item = {
  id: "itm_first",
  type: "mcq_single",
  options: [{ id: "x" }, { id: "y" }],
  body_md: "private prompt",
} as Item;
const local: LocalAnswer = {
  attemptId: test.id,
  itemId: item.id,
  section: 0,
  key: test.id + ":" + item.id,
  body: { answer: { choice_ids: ["y"] } },
  dirty: true,
  seq: 1,
  version: 0,
  clientSavedAt: "2026-12-23T12:00:00Z",
};
let store: Store;
beforeEach(async () => {
  window.history.replaceState(null, "", path);
  store = await openStore();
  await store.putAnswer(local);
});
afterEach(async () => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  await store.clear(test.id);
  sessionStorage.clear();
  localStorage.clear();
  window.history.replaceState(null, "", "/");
});

it.each([
  { mode: "employer" },
  { mode: "preview" },
  { mode: "badge" },
  { simulate: true },
  { status: "scored" },
  { status: "paused" },
  { deadline_at: "2027-01-01T12:00:00Z" },
  { time_remaining_s: 0 },
  { signals: ["similarity"] },
  { sections: [{ timed: true }] },
  { sections: [{ coding: true }] },
  { sections: [{ closed: true }] },
  { locale: "fa" },
])("does not enable a recovery preview for %j", (changes) => {
  rememberPractice({ ...test, ...changes } as AttemptView, item, 0, 0);
  expect(currentPractice(path)).toBeNull();
});

it("limits the preview by tab, path and time without storing private copy, response content or a second answer", async () => {
  const typed = { answer: { text: "private response" } };
  await store.putAnswer({ ...local, body: typed });
  rememberPractice(test, { ...item, type: "short", options: [] }, 0, 0);
  const active = currentPractice(path)!;
  expect(JSON.stringify({ ...sessionStorage, ...localStorage })).not.toMatch(/private response|private prompt/);
  expect(currentPractice(path + "1")).toBeNull();
  expect(currentPractice(path, active.until)).toBeNull();
  expect(currentPractice(path, active.until - 601000)).toBeNull();
  expect((await pendingPractice(store, path))?.text).toBe("private response");
  forgetPractice();
  expect(await pendingPractice(store, path)).toBeNull();
  expect((await store.getAnswer(local.key))?.body).toEqual(typed);
});

it.each([{ dirty: false }, { rejected: "closed" }, { section: 1 }, { itemId: "other" }, { attemptId: "att_another" }])(
  "does not preview a stale or unrelated local record %j",
  async (row) => {
    rememberPractice(test, item, 0, 0);
    await store.putAnswer({ ...local, ...row });
    expect(await pendingPractice(store, path)).toBeNull();
    await store.putAnswer(local);
  },
);

it("revokes a preview during the database read if the activity changed in another tab", async () => {
  rememberPractice(test, item, 0, 0);
  vi.spyOn(store, "getAnswer").mockImplementation(async () => {
    localStorage.clear();
    return local;
  });
  expect(await pendingPractice(store, path)).toBeNull();
});

function show(children: React.ReactNode) {
  return render(
    <NextIntlClientProvider locale="en" timeZone="Asia/Tehran" messages={en}>
      {children}
    </NextIntlClientProvider>,
  );
}

it("shows the selected position read-only and withdraws it on account change without any request", async () => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
  rememberPractice(test, item, 0, 0);
  const send = vi.fn();
  vi.stubGlobal("fetch", send);
  show(<Recovery />);
  const chosen = await screen.findByRole("radio", { name: "Option 2" });
  expect(chosen).toBeChecked();
  expect(chosen).toBeDisabled();
  expect(screen.getByRole("status")).toHaveTextContent(en.recovery.pending);
  act(() => {
    localStorage.clear();
    window.dispatchEvent(new StorageEvent("storage"));
  });
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.getByText(en.recovery.resume)).toBeVisible();
  expect(send).not.toHaveBeenCalled();
});

it("catches a reconnect before hydration without looping if the server stays unreachable", () => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
  const resume = vi.fn();
  watchReconnection(resume)();
  expect(resume).toHaveBeenCalledOnce();
  watchReconnection(resume)();
  expect(resume).toHaveBeenCalledOnce();
  expect(JSON.stringify({ ...sessionStorage })).not.toContain(test.id);
  rememberPractice({ ...test, simulate: true }, item, 0, 0);
  watchReconnection(resume)();
  expect(resume).toHaveBeenCalledTimes(2);
});

it("keeps listening when storage is blocked and stops after unmounting", () => {
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(true);
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("denied");
  });
  const resume = vi.fn();
  const stop = watchReconnection(resume);
  expect(resume).not.toHaveBeenCalled();
  window.dispatchEvent(new Event("online"));
  expect(resume).toHaveBeenCalledOnce();
  stop();
  window.dispatchEvent(new Event("online"));
  expect(resume).toHaveBeenCalledOnce();
});

it("clears the interrupted preview at a new handoff and warms only the public shell in the chosen language", async () => {
  rememberPractice(test, item, 0, 0);
  window.history.replaceState(null, "", "/en/launch");
  const tell = vi.fn();
  const worker = { register: vi.fn().mockResolvedValue({}), ready: Promise.resolve({ active: { postMessage: tell } }) };
  vi.stubGlobal("navigator", { serviceWorker: worker, onLine: true });
  show(<ServiceWorker />);
  await waitFor(() => expect(tell).toHaveBeenCalledWith({ type: "prepare", locale: "en" }));
  expect(currentPractice(path)).toBeNull();
  expect((await store.getAnswer(local.key))?.dirty).toBe(true);
});
