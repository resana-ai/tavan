"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { ArrowRight, Check, ChevronLeft, ChevronRight, Eye, Flag, Smartphone } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useRouter } from "@/i18n/navigation";
import type { AnswerBody } from "@/lib/offline/types";
import { rememberPractice } from "@/lib/offline/practice-recovery";
import { answered as hasAnswer, currentAnswer, savedQuestions } from "@/lib/progress";
import { useScratch } from "@/lib/scratch";
import type { Item, SavedAnswer, SectionBundle } from "@/lib/types";
import { useAttempt } from "./attempt-provider";
import { Calculator } from "./calculator";
import { CodePanel } from "./code-panel";
import { digits } from "./exam-chrome";
import { Md } from "./md";

type Answer = { choice_ids?: string[]; text?: string; value?: string };

/** One question of a section: answer controls by type, flagging, problem report, the section's tools and navigation. */
export function QuestionScreen({
  bundle,
  section,
  n,
  attemptId,
}: {
  bundle: SectionBundle;
  section: number;
  n: number;
  attemptId: string;
}) {
  const t = useTranslations("exam");
  const common = useTranslations("common");
  const review = useTranslations("review");
  const locale = useLocale();
  const router = useRouter();
  const { attempt, save, mark, marked, store, localAnswers, closeSection, report, lowBandwidth, locked } = useAttempt();
  const item = bundle.items[n];
  const info = attempt.sections[section];
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [answeredIds, setAnswered] = useState(() => savedQuestions([bundle]));
  const [readFailed, setReadFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [ready, setReady] = useState(false);
  const [restored, setRestored] = useState<Record<string, Partial<SavedAnswer>>>({});
  const [scratch, setScratch] = useScratch(attemptId);
  const [reporting, setReporting] = useState(false);
  const versions = useRef<Record<string, number>>({});
  const closed = Boolean(info?.closed);
  const isCode = item?.type === "code" || item?.type === "sql";
  const [narrow, setNarrow] = useState(false);

  useEffect(() => {
    const update = () => setNarrow(window.innerWidth < 1024);
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  useEffect(() => {
    if (!store) return;
    let live = true;
    void localAnswers(section)
      .then((local) => {
        if (!live) return;
        const merged: Record<string, Answer> = {};
        const restored: Record<string, Partial<SavedAnswer>> = {};
        const answered = new Set<string>();
        for (const it of bundle.items) {
          const mine = local.get(it.id);
          const remote = bundle.saved[it.id];
          const chosen = currentAnswer(remote, mine);
          versions.current[it.id] = chosen.version ?? 0;
          restored[it.id] = chosen;
          merged[it.id] = (chosen.answer as Answer | null) ?? {};
          if (hasAnswer(chosen)) answered.add(it.id);
        }
        setAnswered(answered);
        setRestored(restored);
        setAnswers(merged);
        setReadFailed(false);
        setReady(true);
      })
      .catch(() => {
        if (live) setReadFailed(true);
      });
    return () => {
      live = false;
    };
  }, [bundle, section, localAnswers, store, retry]);

  const change = (it: Item, next: Answer) => {
    if (!locked) rememberPractice(attempt, it, section, n);
    setAnswers((prev) => ({ ...prev, [it.id]: next }));
    const body: AnswerBody = { answer: next };
    const has = hasAnswer({ answer: next });
    setAnswered((prev) => {
      const copy = new Set(prev);
      if (has) copy.add(it.id);
      else copy.delete(it.id);
      return copy;
    });
    void save(it.id, section, body, versions.current[it.id] ?? 0);
  };

  const total = bundle.items.length;
  const go = (index: number) => router.push(`/a/${attemptId}/s/${section}/q/${index}` as never);
  const lastSection = section >= attempt.sections.length - 1;
  const isMarked = item ? marked.has(item.id) : false;

  const nav = useMemo(
    () => bundle.items.map((it, i) => ({ id: it.id, i, answered: answeredIds.has(it.id), flagged: marked.has(it.id) })),
    [bundle.items, answeredIds, marked],
  );

  if (!item) return <Alert tone="warning">{t("sectionClosed")}</Alert>;
  const current = answers[item.id] ?? {};
  const name = `q-${item.id}`;

  return (
    <div className="mx-auto grid max-w-6xl gap-6 px-4 py-6 lg:grid-cols-[1fr_16rem]">
      <main id="main" className="flex min-w-0 flex-col gap-5" aria-labelledby="qtitle">
        <nav aria-label={t("sections")} className="flex flex-wrap gap-2 text-sm">
          {attempt.sections.map((s) => (
            <span
              key={s.index}
              aria-current={s.index === section ? "step" : undefined}
              className={`rounded-full px-3 py-1 ${s.index === section ? "bg-product-soft font-semibold text-product-fg" : s.closed ? "text-muted line-through" : "text-muted"}`}
            >
              {s.title}
            </span>
          ))}
        </nav>
        <div className="flex items-start justify-between gap-3">
          <h1 id="qtitle" className="text-sm font-medium text-muted">
            {t("question", { n: digits(n + 1, locale), total: digits(total, locale) })}
          </h1>
          <Button
            variant={isMarked ? "primary" : "outline"}
            size="sm"
            aria-pressed={isMarked}
            onClick={() => void mark(item.id, !isMarked)}
          >
            <Flag aria-hidden />
            {isMarked ? t("unmark") : t("mark")}
          </Button>
        </div>
        <Md text={item.body_md} className="text-lg" />
        {item.alt_text ? <p className="sr-only">{item.alt_text}</p> : null}
        {closed ? <Alert tone="warning">{t("sectionClosed")}</Alert> : null}
        {readFailed ? (
          <Alert tone="danger">
            {review("unreadable")}
            <Button variant="outline" onClick={() => setRetry((v) => v + 1)}>
              {common("retry")}
            </Button>
          </Alert>
        ) : !ready ? null : item.type === "mcq_single" ? (
          <fieldset className="flex flex-col gap-2" disabled={closed}>
            <legend className="mb-2 text-sm text-muted">{t("single")}</legend>
            {item.options.map((o) => (
              <label
                key={o.id}
                className={`flex cursor-pointer items-start gap-3 rounded-md border p-3 ${current.choice_ids?.[0] === o.id ? "border-product-fg bg-product-soft" : "border-line"}`}
              >
                <input
                  type="radio"
                  name={name}
                  className="mt-1.5 size-4"
                  checked={current.choice_ids?.[0] === o.id}
                  onChange={() => change(item, { choice_ids: [o.id] })}
                />
                <Md text={o.text_md} />
              </label>
            ))}
          </fieldset>
        ) : item.type === "mcq_multi" ? (
          <fieldset className="flex flex-col gap-2" disabled={closed}>
            <legend className="mb-2 text-sm text-muted">{t("multi")}</legend>
            {item.options.map((o) => {
              const on = current.choice_ids?.includes(o.id) ?? false;
              return (
                <label
                  key={o.id}
                  className={`flex cursor-pointer items-start gap-3 rounded-md border p-3 ${on ? "border-product-fg bg-product-soft" : "border-line"}`}
                >
                  <input
                    type="checkbox"
                    className="mt-1.5 size-4"
                    checked={on}
                    onChange={(e) =>
                      change(item, {
                        choice_ids: e.target.checked
                          ? [...(current.choice_ids ?? []), o.id]
                          : (current.choice_ids ?? []).filter((x) => x !== o.id),
                      })
                    }
                  />
                  <Md text={o.text_md} />
                </label>
              );
            })}
          </fieldset>
        ) : item.type === "numeric" ? (
          <Field label={t("yourAnswer")}>
            <Input
              inputMode="decimal"
              ltr
              value={current.value ?? ""}
              placeholder={t("numberPlaceholder")}
              disabled={closed}
              onChange={(e) => change(item, { value: e.target.value })}
            />
          </Field>
        ) : item.type === "short" ? (
          <Field label={t("yourAnswer")}>
            <Input
              value={current.text ?? ""}
              placeholder={t("answerPlaceholder")}
              dir="auto"
              disabled={closed}
              onChange={(e) => change(item, { text: e.target.value })}
            />
          </Field>
        ) : item.type === "essay" ? (
          <Field label={t("yourAnswer")}>
            <Textarea
              rows={10}
              dir="auto"
              value={current.text ?? ""}
              placeholder={t("answerPlaceholder")}
              disabled={closed}
              onChange={(e) => change(item, { text: e.target.value })}
            />
          </Field>
        ) : isCode ? (
          narrow ? (
            <div className="flex flex-col gap-3">
              <Alert tone="info">
                <Smartphone aria-hidden className="inline size-4" /> {t("mobileCode")}
              </Alert>
              <CodePanel key={item.id} item={item} section={section} saved={restored[item.id] ?? {}} readOnly />
              <ContinueElsewhere attemptId={attemptId} />
            </div>
          ) : (
            <CodePanel key={item.id} item={item} section={section} saved={restored[item.id] ?? {}} readOnly={closed} />
          )
        ) : null}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          <Button variant="outline" disabled={n === 0} onClick={() => go(n - 1)}>
            <ChevronRight aria-hidden className="ltr:rotate-180" />
            {t("previous")}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setReporting(true)}>
            <Flag aria-hidden /> {t("reportItem")}
          </Button>
          {n < total - 1 ? (
            <Button onClick={() => go(n + 1)}>
              {t("next")}
              <ChevronLeft aria-hidden className="ltr:rotate-180" />
            </Button>
          ) : info?.timed && !lastSection ? (
            <ConfirmDialog
              trigger={
                <Button>
                  <Check aria-hidden /> {t("closeSection")}
                </Button>
              }
              title={t("closeSection")}
              description={t("closeConfirm")}
              confirmLabel={t("closeNow")}
              cancelLabel={common("cancel")}
              onConfirm={async () => {
                await closeSection(section);
                router.push(`/a/${attemptId}/s/${section + 1}/q/0` as never);
              }}
            />
          ) : lastSection ? (
            <Button asChild>
              <Link href={`/a/${attemptId}/review`}>
                <Eye aria-hidden /> {t("review")}
              </Link>
            </Button>
          ) : (
            <Button onClick={() => router.push(`/a/${attemptId}/s/${section + 1}/q/0` as never)}>
              <ArrowRight aria-hidden className="rtl:rotate-180" /> {t("nextSection")}
            </Button>
          )}
        </div>
      </main>
      <aside aria-label={t("sections")} className="flex flex-col gap-4">
        <ol className="grid grid-cols-5 gap-2" aria-label={info?.title}>
          {nav.map((entry) => (
            <li key={entry.id}>
              <Link
                href={`/a/${attemptId}/s/${section}/q/${entry.i}`}
                aria-current={entry.i === n ? "step" : undefined}
                aria-label={`${digits(entry.i + 1, locale)}${entry.flagged ? " ⚑" : ""}${entry.answered ? " ✓" : ""}`}
                className={`flex size-11 items-center justify-center rounded-md border text-sm tabular-nums ${entry.i === n ? "border-product-fg bg-product-soft font-bold" : entry.answered ? "border-success-fg/40 bg-success-soft" : "border-line"} ${entry.flagged ? "ring-2 ring-warning-fg" : ""}`}
              >
                {digits(entry.i + 1, locale)}
              </Link>
            </li>
          ))}
        </ol>
        {info?.calculator || attempt.tools?.calculator ? <Calculator /> : null}
        {!lowBandwidth ? (
          <Field label={t("scratchpad")}>
            <Textarea rows={6} dir="auto" value={scratch} onChange={(e) => setScratch(e.target.value)} />
          </Field>
        ) : null}
      </aside>
      <ReportDialog
        key={item.id}
        open={reporting}
        onOpenChange={setReporting}
        onSend={async (reason, note) => {
          const ok = await report(item.id, reason, note);
          if (ok) toast({ title: t("reportSent"), tone: "success" });
          return ok;
        }}
      />
    </div>
  );
}

function ReportDialog({
  open,
  onOpenChange,
  onSend,
}: {
  open: boolean;
  onOpenChange(open: boolean): void;
  onSend(reason: string, note: string): Promise<boolean>;
}) {
  const t = useTranslations("exam");
  const common = useTranslations("common");
  const [reason, setReason] = useState("wrong_key");
  const [note, setNote] = useState("");
  const [failed, setFailed] = useState(false);
  const [sending, setSending] = useState(false);
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t("reportItem")}
      description={t("reportHelp")}
      confirmLabel={t("reportSend")}
      loading={sending}
      cancelLabel={common("cancel")}
      onConfirm={async () => {
        if (sending) return;
        setSending(true);
        setFailed(false);
        try {
          if (await onSend(reason, note)) {
            setReason("wrong_key");
            setNote("");
            onOpenChange(false);
          } else setFailed(true);
        } finally {
          setSending(false);
        }
      }}
    >
      <fieldset className="flex min-w-0 flex-col gap-3" disabled={sending}>
        <NativeSelect value={reason} aria-label={t("reportItem")} onChange={(e) => setReason(e.target.value)}>
          {["wrong_key", "ambiguous", "typo", "broken_media", "other"].map((r) => (
            <option key={r} value={r}>
              {t(`reportReason.${r}`)}
            </option>
          ))}
        </NativeSelect>
        <Textarea
          rows={3}
          maxLength={1000}
          value={note}
          aria-label={t("reportNote")}
          placeholder={t("reportNote")}
          onChange={(e) => setNote(e.target.value)}
        />
        {failed ? <span role="alert">{t("reportFailed")}</span> : null}
      </fieldset>
    </ConfirmDialog>
  );
}

function ContinueElsewhere({ attemptId }: { attemptId: string }) {
  const t = useTranslations("exam");
  const resume = useTranslations("resume");
  const { net, sync, locked } = useAttempt();
  const [code, setCode] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const synced = sync.status === "saved" && !locked && sync.pending === 0;
  return (
    <div className="flex flex-col gap-2">
      <Button
        variant="outline"
        disabled={!synced}
        loading={busy}
        onClick={async () => {
          setBusy(true);
          setCode(null);
          setFailed(false);
          try {
            const r = await net({ method: "POST", path: `/v1/attempts/${attemptId}/resume-codes`, body: {} });
            const next = (r.json as { code?: string } | null)?.code;
            if (r.status === 201 && next) setCode(next);
            else setFailed(true);
          } catch {
            setFailed(true);
          } finally {
            setBusy(false);
          }
        }}
      >
        {t("continueElsewhere")}
      </Button>
      {!synced ? <Alert tone="info">{t("syncFirst")}</Alert> : null}
      {failed ? <Alert tone="warning">{t("resumeFailed")}</Alert> : null}
      {code && synced ? (
        <Alert tone="success">
          <p>
            {resume("attempt")}{" "}
            <bdi dir="ltr" className="break-all font-mono">
              {attemptId}
            </bdi>
          </p>
          <p className="text-lg font-bold">{t("resumeCode", { code })}</p>
          <p>{t("resumeHint")}</p>
        </Alert>
      ) : null}
    </div>
  );
}
