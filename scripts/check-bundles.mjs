#!/usr/bin/env node
// After `next build`: the answer key, hidden tests and rubric must not appear in anything the browser downloads
// (spec §11, "کلید پاسخ و تست‌های پنهان در هیچ پاسخ API یا بسته‌ی player وجود ندارند").
// usage: node scripts/check-bundles.mjs [apps/player apps/web]
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const FORBIDDEN = [
  "answer_key",
  "answer_key_enc",
  "hidden_tests",
  "hidden_tests_enc",
  "key_enc",
  "ANSWER_KEY_SECRET",
  "BADGE_SIGNING_KEY",
  "sample_expected_hidden",
];
const apps = process.argv.slice(2).length ? process.argv.slice(2) : ["apps/player", "apps/web"];

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) yield* files(path);
    else yield path;
  }
}

let bad = 0;
let scanned = 0;
for (const app of apps) {
  for (const root of [join(app, ".next/static"), join(app, ".next/standalone", app, ".next/static")]) {
    try {
      statSync(root);
    } catch {
      continue;
    }
    for (const path of files(root)) {
      if (!/\.(js|css|html|json|txt|map)$/.test(path)) continue;
      const text = readFileSync(path, "utf8");
      scanned += 1;
      for (const word of FORBIDDEN) {
        if (text.includes(word)) {
          console.error(`${path}: contains ${word}`);
          bad += 1;
        }
      }
    }
  }
}
console.log(`${scanned} client files scanned, ${bad} problems`);
process.exit(bad ? 1 : 0);
