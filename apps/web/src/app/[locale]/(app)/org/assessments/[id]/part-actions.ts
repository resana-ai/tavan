"use server";

import { getLocale } from "next-intl/server";
import { ifMatch } from "@/lib/api/server";
import { settle } from "@/lib/actions";
import { call, type Page } from "@/lib/call";
import type { Assessment, Component, TestSummary } from "@/lib/types";

export type DraftPart = { key: string; title: string; minutes: number; test?: string };
export type Choices = { items: (DraftPart & { unavailable: boolean; questions: number })[]; next: string | null };

export async function findTests(query: string, cursor?: string): Promise<Choices | null> {
  if (
    typeof query !== "string" ||
    query.length > 100 ||
    (cursor !== undefined && (typeof cursor !== "string" || cursor.length > 2048))
  )
    return null;
  const en = (await getLocale()) === "en";
  const result = await call<Page<TestSummary>>("GET", "/v1/tests", {
    anonymous: true,
    query: { q: query.trim(), cursor, sort: "title", limit: 8 },
  });
  if (!result.response.ok || !result.data) return null;
  return {
    items: result.data.items.map((test) => ({
      key: "add:" + test.id + ":" + test.version,
      test: test.id,
      title: en ? test.title_en : test.title_fa,
      minutes: test.duration_min,
      unavailable: !!test.code_off,
      questions: test.question_count,
    })),
    next: result.data.next_cursor ?? null,
  };
}

// Browser choices are references. Resolve complete parts from the authenticated draft
// and the public catalogue. Never accept scoring metadata from a form field.
export async function saveParts(id: string, version: number, keys: string[]): Promise<number> {
  if (
    typeof id !== "string" ||
    !/^asm_[0-9A-HJKMNP-TV-Z]{26}$/.test(id) ||
    !Number.isSafeInteger(version) ||
    version <= 0 ||
    !Array.isArray(keys) ||
    keys.length < 1 ||
    keys.length > 10 ||
    new Set(keys).size !== keys.length ||
    keys.some((key) => typeof key !== "string" || key.length > 72)
  )
    return 422;
  const path = "/v1/assessments/" + id;
  const found = await call<Assessment>("GET", path);
  if (!found.response.ok || !found.data) return found.response.status;
  const current = found.data;
  if (current.status !== "draft" || current.version !== version) return 412;
  const components: Component[] = [];
  const used = new Set(current.components.map((part) => part.id));
  for (const key of keys) {
    const kept = current.components.find((part) => "keep:" + part.id === key);
    if (kept) {
      components.push(kept);
      continue;
    }
    const selected = /^add:(tst_[0-9A-HJKMNP-TV-Z]{26}):([1-9][0-9]*)$/.exec(key);
    if (!selected) return 422;
    if (
      keys.some((name) => current.components.some((part) => name === "keep:" + part.id && part.test_id === selected[1]))
    )
      return 422;
    const result = await call<TestSummary>("GET", "/v1/tests/" + selected[1], { anonymous: true });
    if (!result.response.ok || !result.data) return result.response.status;
    const test = result.data;
    if (test.id !== selected[1] || test.version !== Number(selected[2])) return 412;
    if (test.code_off || components.some((part) => part.test_id === test.id)) return 422;
    let n = 1;
    while (used.has("c" + n)) n++;
    const next = "c" + n;
    used.add(next);
    components.push({
      id: next,
      kind: "library",
      test_id: test.id,
      test_version: test.version,
      title: test.title_fa,
      title_en: test.title_en,
      minutes: test.duration_min,
      skill_id: test.skill_id,
      weight: 1,
      has_coding: test.has_coding,
    });
  }
  if (components.reduce((sum, item) => sum + item.minutes, 0) > 180) return 422;
  const result = await call<Assessment>("PATCH", path, { headers: ifMatch(version), body: { components } });
  if (!result.response.ok) return result.response.status;
  await settle(result);
  return 200;
}
