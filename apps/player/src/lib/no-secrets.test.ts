import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

/** The player never names an answer key or a hidden test: it has no way to show what it was never sent. */
const FORBIDDEN = ["answer_key", "hidden_tests", "key_enc", "answer_key_enc", "rubric"];

function* sources(dir: string): Generator<string> {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* sources(path);
    else if (/\.(ts|tsx)$/.test(name) && !name.endsWith(".test.ts") && !name.endsWith(".test.tsx")) yield path;
  }
}

describe("player sources", () => {
  it("contain no answer key, hidden test or rubric identifier", () => {
    const hits: string[] = [];
    for (const path of sources(join(import.meta.dirname, ".."))) {
      const text = readFileSync(path, "utf8");
      for (const word of FORBIDDEN) if (text.includes(word)) hits.push(`${path}: ${word}`);
    }
    expect(hits).toEqual([]);
  });

  it("only reaches the API through the allow-listed proxy routes", () => {
    const route = readFileSync(join(import.meta.dirname, "../app/api/tv/[...path]/route.ts"), "utf8");
    expect(route).toContain("ALLOWED");
    expect(route).not.toMatch(/internal\/v1|\/v1\/(items|ops|org|assessments)/);
  });
});
