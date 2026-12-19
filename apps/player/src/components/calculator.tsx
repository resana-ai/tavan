"use client";

import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { useState } from "react";

/** A plain four-function calculator (only when the exam's blueprint allows one, e.g. accounting). No eval: a tiny parser. */
export function evaluate(expression: string): number | null {
  const tokens = expression
    .replace(/[×x]/gi, "*")
    .replace(/÷/g, "/")
    .replace(/٫/g, ".")
    .replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d)))
    .match(/\d+(?:\.\d+)?|[()+\-*/]/g);
  if (!tokens || tokens.join("").length < expression.replace(/\s/g, "").length) return null;
  let pos = 0;
  const peek = () => tokens[pos];
  const factor = (): number => {
    const token = tokens[pos++];
    if (token === "-") return -factor();
    if (token === "(") {
      const value = sum();
      if (tokens[pos++] !== ")") throw new Error("paren");
      return value;
    }
    const n = Number(token);
    if (!Number.isFinite(n)) throw new Error("number");
    return n;
  };
  const product = (): number => {
    let value = factor();
    while (peek() === "*" || peek() === "/") value = tokens[pos++] === "*" ? value * factor() : value / factor();
    return value;
  };
  const sum = (): number => {
    let value = product();
    while (peek() === "+" || peek() === "-") value = tokens[pos++] === "+" ? value + product() : value - product();
    return value;
  };
  try {
    const value = sum();
    return pos === tokens.length && Number.isFinite(value) ? Math.round(value * 1e8) / 1e8 : null;
  } catch {
    return null;
  }
}

export function Calculator() {
  const t = useTranslations("exam");
  const [expression, setExpression] = useState("");
  const result = expression.trim() ? evaluate(expression) : null;
  return (
    <section aria-label={t("calculator")} className="rounded-md border border-line p-3">
      <h3 className="mb-2 text-sm font-semibold">{t("calculator")}</h3>
      <Input
        dir="ltr"
        inputMode="decimal"
        value={expression}
        onChange={(e) => setExpression(e.target.value)}
        aria-label={t("calculator")}
        placeholder="(1200 + 300) × 12 / 4"
      />
      <p className="mt-2 flex items-center justify-between text-sm" dir="ltr" aria-live="polite">
        <span className="font-mono text-lg">{result === null ? "" : `= ${result}`}</span>
        <Button size="sm" variant="ghost" onClick={() => setExpression("")}>
          C
        </Button>
      </p>
    </section>
  );
}
