import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";
import en from "./messages/en.json";
import fa from "./messages/fa.json";

const SRC = join(process.cwd(), "src");

it("regenerates the committed assessment messages in both languages", () => {
  execFileSync(process.execPath, ["scripts/messages.mjs", "--check"], { stdio: "pipe" });
});

function has(tree: unknown, path: string): boolean {
  return (
    path
      .split(".")
      .reduce<unknown>(
        (node, key) => (node && typeof node === "object" ? (node as Record<string, unknown>)[key] : undefined),
        tree,
      ) !== undefined
  );
}

// The JSON is generated from src/i18n/source: a text written only into the JSON is gone after the next run,
// and the page would then show the name of the key.
it("has every text that a page or component names, in both languages", () => {
  const files = readdirSync(SRC, { recursive: true, encoding: "utf8" }).filter(
    (f) => /\.tsx?$/.test(f) && !f.includes(".test."),
  );
  const missing: string[] = [];
  let seen = 0;
  for (const file of files) {
    const code = readFileSync(join(SRC, file), "utf8");
    const spaces = new Map<string, string[]>();
    for (const [, name = "", space = ""] of code.matchAll(
      /const (\w+) = (?:await )?(?:useTranslations|getTranslations)\((?:\{[^}]*namespace: )?"([\w.]+)"/g,
    ))
      spaces.set(name, [...(spaces.get(name) ?? []), space]);
    for (const [name, found] of spaces)
      for (const [, key = ""] of code.matchAll(new RegExp(`(?<![\\w.])${name}(?:\\.rich)?\\("([\\w.]+)"`, "g"))) {
        seen += 1;
        if (![fa, en].every((words) => found.some((space) => has(words, `${space}.${key}`))))
          missing.push(`${file}: ${key}`);
      }
  }
  expect(seen).toBeGreaterThan(300);
  expect(missing).toEqual([]);
});
