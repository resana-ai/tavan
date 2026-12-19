"use client";

import { RefreshCw } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import type { RunResult, SavedAnswer, Item } from "@/lib/types";
import { useAttempt } from "./attempt-provider";
import { CodeEditor } from "./code-editor";
import { digits } from "./exam-chrome";

/** One coding question: a language switcher that keeps each language's code apart, sample runs and a custom-input run. */
export function CodePanel({
  item,
  section,
  saved,
  readOnly,
}: {
  item: Item;
  section: number;
  saved: Partial<SavedAnswer>;
  readOnly: boolean;
}) {
  const t = useTranslations("code");
  const locale = useLocale();
  const { attempt, net, save, signal, sandboxUp, runsOff } = useAttempt();
  const spec = item.coding;
  const languages = spec?.languages ?? ["python"];
  const [language, setLanguage] = useState(saved.language ?? languages[0] ?? "python");
  const [codes, setCodes] = useState<Record<string, string>>(() => ({
    ...(spec?.starter_code ?? {}),
    ...(saved.codes ?? {}),
    ...(saved.code && saved.language ? { [saved.language]: saved.code } : {}),
  }));
  const [stdin, setStdin] = useState("");
  const [result, setResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [used, setUsed] = useState(attempt.runs_used ?? 0);
  const version = useRef(saved.version ?? 0);
  const operation = useRef(0);
  const [pendingId, setPendingId] = useState<string | null>(null);
  useEffect(
    () => () => {
      operation.current += 1;
    },
    [],
  );
  const limit = attempt.run_limit ?? 60;
  const code = codes[language] ?? "";

  const persist = (nextCodes: Record<string, string>, lang: string) => {
    // A result from an earlier edit or language must not be shown against this revision.
    operation.current += 1;
    setResult(null);
    setMessage(null);
    setPendingId(null);
    setRunning(false);
    void save(item.id, section, { code: nextCodes[lang] ?? "", language: lang, codes: nextCodes }, version.current);
  };

  const run = async (custom: boolean, existing?: string) => {
    if (running || readOnly || !sandboxUp || runsOff || (!existing && used >= limit)) return;
    const op = ++operation.current;
    setRunning(true);
    setMessage(null);
    setResult(null);
    try {
      const start = existing
        ? { status: 202, json: { id: existing, status: "queued" } }
        : await net({
            method: "POST",
            path: `/v1/attempts/${attempt.id}/runs`,
            body: { item_id: item.id, language, source: code, stdin: custom ? stdin : null },
          });
      if (op !== operation.current) return;
      if (start.status === 503)
        return setMessage(
          t((start.json as { code?: string } | null)?.code === "code_runs_off" ? "off" : "unavailable"),
        );
      if (start.status === 429) {
        if ((start.json as { code?: string } | null)?.code === "run_limit_exceeded") {
          setUsed(limit);
          return setMessage(t("limit"));
        }
        return setMessage(t("throttled"));
      }
      if (start.status !== 202 && start.status !== 200)
        return setMessage((start.json as { title?: string } | null)?.title ?? String(start.status));
      if (!existing) setUsed((n) => n + 1);
      const runId = (start.json as { run_id?: string; id?: string }).run_id ?? (start.json as { id?: string }).id;
      let current = start.json as RunResult;
      setPendingId(runId ?? null);
      for (
        let i = 0;
        i < 40 && runId && current.status !== "done" && current.status !== "failed" && current.status !== "error";
        i++
      ) {
        await new Promise((r) => setTimeout(r, 500));
        if (op !== operation.current) return;
        const poll = await net({ method: "GET", path: `/v1/attempts/${attempt.id}/runs/${encodeURIComponent(runId)}` });
        if (op !== operation.current) return;
        if (poll.status !== 200) {
          if ([401, 403, 404, 410].includes(poll.status)) setPendingId(null);
          return setMessage(t(poll.status === 429 ? "throttled" : "unavailable"));
        }
        current = poll.json as RunResult;
      }
      if (!["done", "failed", "error"].includes(current.status)) return setMessage(t(runId ? "slow" : "unavailable"));
      setPendingId(null);
      setResult(current);
    } catch {
      if (op === operation.current) setMessage(t("unavailable"));
    } finally {
      if (op === operation.current) setRunning(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <Field label={t("language")}>
          <NativeSelect
            value={language}
            disabled={readOnly}
            onChange={(e) => {
              setLanguage(e.target.value);
              persist(codes, e.target.value);
            }}
          >
            {languages.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <span className="ms-auto text-xs text-muted">
          {t("runsLeft", { used: digits(used, locale), limit: digits(limit, locale) })}
        </span>
      </div>
      <CodeEditor
        value={code}
        language={language}
        readOnly={readOnly}
        label={t("editor")}
        onChange={(next) => {
          const merged = { ...codes, [language]: next };
          setCodes(merged);
          persist(merged, language);
        }}
        onPaste={(size) => signal("paste", size, item.id)}
      />
      <p className="text-xs text-muted">
        {t("keyboardHint")} {t("pasteNote")}
      </p>
      {!readOnly ? (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void run(false)} loading={running} disabled={!sandboxUp || runsOff || used >= limit}>
              {running ? t("running") : t("run")}
            </Button>
            {pendingId && !running ? (
              <Button variant="outline" disabled={!sandboxUp || runsOff} onClick={() => void run(false, pendingId)}>
                <RefreshCw aria-hidden /> {t("checkRun")}
              </Button>
            ) : null}
          </div>
          {!sandboxUp || runsOff ? (
            <Alert tone={runsOff ? "info" : "warning"}>{t(runsOff ? "off" : "unavailable")}</Alert>
          ) : null}
          <details>
            <summary className="cursor-pointer text-sm font-medium">{t("stdin")}</summary>
            <div className="mt-2 flex flex-col gap-2">
              <Textarea
                dir="ltr"
                rows={3}
                value={stdin}
                onChange={(e) => setStdin(e.target.value)}
                aria-label={t("stdin")}
              />
              <div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => void run(true)}
                  disabled={running || !sandboxUp || runsOff || used >= limit}
                >
                  <RefreshCw aria-hidden /> {t("runCustom")}
                </Button>
              </div>
            </div>
          </details>
        </div>
      ) : null}
      {message ? <Alert tone="warning">{message}</Alert> : null}
      {result ? (
        <section aria-label={t("output")} className="flex flex-col gap-2 rounded-md border border-line p-3 text-sm">
          <h3 className="font-semibold">{t("output")}</h3>
          {result.verdict ? (
            <p>
              <Badge tone={result.verdict === "AC" ? "success" : "danger"}>
                {t.has(`verdict.${result.verdict}`) ? t(`verdict.${result.verdict}`) : result.verdict}
              </Badge>
            </p>
          ) : null}
          {result.compile_output ? (
            <pre dir="ltr" className="overflow-x-auto rounded bg-danger-soft p-2 text-xs">
              {result.compile_output}
            </pre>
          ) : null}
          {result.error ? <p className="text-danger-fg">{result.error}</p> : null}
          <ul className="flex flex-col gap-2">
            {(result.cases ?? []).map((c) => (
              <li key={c.id} className="flex flex-col gap-1 rounded border border-line p-2">
                <span className="flex flex-wrap items-center gap-2">
                  <Badge tone={c.verdict === "AC" ? "success" : "danger"}>
                    {t.has(`verdict.${c.verdict}`) ? t(`verdict.${c.verdict}`) : c.verdict}
                  </Badge>
                  <span className="text-xs text-muted">
                    {c.id}
                    {c.time_ms != null ? ` · ${digits(c.time_ms, locale)} ms` : ""}
                  </span>
                </span>
                {c.verdict !== "AC" && c.stdout !== undefined ? (
                  <span className="grid gap-2 md:grid-cols-2">
                    <pre dir="ltr" className="overflow-x-auto rounded bg-surface-2 p-2 text-xs">
                      {c.stdout}
                    </pre>
                    {c.expected !== undefined ? (
                      <pre dir="ltr" className="overflow-x-auto rounded bg-surface-2 p-2 text-xs">
                        {c.expected}
                      </pre>
                    ) : null}
                  </span>
                ) : null}
                {c.stderr ? (
                  <pre dir="ltr" className="overflow-x-auto rounded bg-danger-soft p-2 text-xs">
                    {c.stderr}
                  </pre>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {spec?.sample_tests?.length ? (
        <details>
          <summary className="cursor-pointer text-sm font-medium">{t("sampleTests")}</summary>
          <ul className="mt-2 flex flex-col gap-2">
            {spec.sample_tests.map((s) => (
              <li key={s.id} className="grid gap-2 text-xs md:grid-cols-2">
                <div className="min-w-0">
                  <p className="font-semibold">{t("input")}</p>
                  <pre dir="ltr" className="overflow-x-auto rounded bg-surface-2 p-2">
                    {s.input}
                  </pre>
                </div>
                <div className="min-w-0">
                  <p className="font-semibold">{t("expected")}</p>
                  <pre dir="ltr" className="overflow-x-auto rounded bg-surface-2 p-2">
                    {s.expected}
                  </pre>
                </div>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}
