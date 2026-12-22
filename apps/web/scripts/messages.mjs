// Builds src/i18n/messages/{fa,en}.json from src/i18n/source/*.mjs, where every leaf is ["فارسی", "English"].
// One source means a key can never exist in one language only. `node scripts/messages.mjs --check` fails when
// the committed JSON is stale (CI), plain `node scripts/messages.mjs` rewrites it.
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "../src/i18n");

function split(node, lang, path) {
  if (Array.isArray(node)) {
    if (node.length !== 2 || node.some((s) => typeof s !== "string")) throw new Error(`${path}: a leaf is [fa, en]`);
    return node[lang];
  }
  return Object.fromEntries(Object.entries(node).map(([k, v]) => [k, split(v, lang, `${path}.${k}`)]));
}

const merged = {};
for (const file of readdirSync(join(root, "source"))
  .filter((f) => f.endsWith(".mjs"))
  .sort()) {
  const { default: tree } = await import(pathToFileURL(join(root, "source", file)).href);
  for (const [ns, value] of Object.entries(tree)) {
    if (ns in merged) throw new Error(`namespace ${ns} defined twice (${file})`);
    merged[ns] = value;
  }
}

let stale = false;
for (const [index, lang] of ["fa", "en"].entries()) {
  const out = `${JSON.stringify(split(merged, index, lang), null, 2)}\n`;
  const target = join(root, "messages", `${lang}.json`);
  if (process.argv.includes("--check")) {
    let current = "";
    try {
      current = readFileSync(target, "utf8");
    } catch {
      /* missing */
    }
    if (current !== out) {
      console.error(`${target} is stale: run node scripts/messages.mjs`);
      stale = true;
    }
  } else writeFileSync(target, out);
}
process.exit(stale ? 1 : 0);
