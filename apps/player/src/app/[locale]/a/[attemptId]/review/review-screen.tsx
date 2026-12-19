"use client";

import { Send } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { ConfirmDialog } from "@resana/ui/dialog";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState, useTransition } from "react";
import { useAttempt } from "@/components/attempt-provider";
import { digits } from "@/components/exam-chrome";
import { Link, useRouter } from "@/i18n/navigation";
import { answered as hasAnswer, currentAnswer, savedQuestions } from "@/lib/progress";
import type { SectionBundle, SectionInfo } from "@/lib/types";

/** The summary before the final submit: unanswered and flagged questions, and any answers still waiting to sync. */
type ReviewProps = { attemptId: string; bundles: SectionBundle[]; sections?: SectionInfo[] };

export function ReviewScreen(props: ReviewProps) {
  const { attempt } = useAttempt();
  const { bundles, sections = attempt.sections } = props;
  const t = useTranslations("review");
  const common = useTranslations("common");
  const router = useRouter();
  const [pending, start] = useTransition();
  const open = sections.filter((part) => !part.closed);
  const unopened = open.find((part) => part.timed && !part.closes_at);
  const complete =
    sections.length > 0 &&
    bundles.length === open.length &&
    open.every((expected, i) => {
      const received = bundles[i];
      return (
        received &&
        received.section.id === expected.id &&
        received.section.index === expected.index &&
        received.items.length === expected.item_count
      );
    });
  if (!unopened && complete) return <ReadyReview {...props} closed={sections.length - open.length} />;
  return (
    <main id="main" className="mx-auto flex max-w-2xl flex-col items-start gap-5 px-4 py-10">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      {unopened ? (
        <>
          <Alert tone="info">{t("notStarted", { section: unopened.title })}</Alert>
          <Button asChild>
            <Link prefetch={false} href={`/a/${props.attemptId}/s/${unopened.index}/q/0`}>
              {t("beginSection")}
            </Link>
          </Button>
        </>
      ) : (
        <>
          <Alert tone="warning">{t("incomplete")}</Alert>
          <Button loading={pending} onClick={() => start(() => router.refresh())}>
            {common("retry")}
          </Button>
        </>
      )}
    </main>
  );
}

function ReadyReview({ attemptId, bundles, closed }: ReviewProps & { closed: number }) {
  const t = useTranslations("review");
  const common = useTranslations("common");
  const locale = useLocale();
  const { sync, store, locked, marked, localAnswers, submit, flush } = useAttempt();
  const [answered, setAnswered] = useState(() => savedQuestions(bundles));
  const [readFailed, setReadFailed] = useState(false);
  const [readable, setReadable] = useState(false);
  const [retry, setRetry] = useState(0);
  const [failed, setFailed] = useState(false);
  const [pending, start] = useTransition();
  useEffect(() => {
    let active = true;
    void (async () => {
      const next = savedQuestions(bundles);
      for (const b of bundles) {
        const local = await localAnswers(b.section.index);
        if (!active) return;
        for (const [id, a] of local) {
          if (hasAnswer(currentAnswer(b.saved[id], a))) next.add(id);
          else next.delete(id);
        }
      }
      if (active) {
        setAnswered(next);
        setReadFailed(false);
        setReadable(true);
      }
    })().catch(() => {
      if (active) setReadFailed(true);
    });
    return () => {
      active = false;
    };
  }, [sync.pending, bundles, localAnswers, retry]);
  const all = bundles.flatMap((b) => b.items.map((it) => ({ id: it.id, section: b.section.index, n: it.n })));
  const unanswered = all.filter((q) => !answered.has(q.id));
  const flagged = all.filter((q) => marked.has(q.id));
  return (
    <main id="main" className="mx-auto flex max-w-2xl flex-col gap-5 px-4 py-10">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      {readFailed ? (
        <Alert tone="danger">
          {t("unreadable")}
          <Button variant="outline" onClick={() => setRetry((n) => n + 1)}>
            {common("retry")}
          </Button>
        </Alert>
      ) : null}
      {closed > 0 ? <Alert tone="info">{t("closed", { n: digits(closed, locale) })}</Alert> : null}
      {all.length > 0 ? (
        <p>{t("answered", { n: digits(all.length - unanswered.length, locale), total: digits(all.length, locale) })}</p>
      ) : null}
      {sync.pending > 0 ? (
        <Alert tone="info">
          {t("pending", { n: digits(sync.pending, locale) })}
          <Button size="sm" variant="outline" type="button" onClick={() => void flush()}>
            {t("syncNow")}
          </Button>
        </Alert>
      ) : null}
      {[
        ["unanswered", unanswered],
        ["flagged", flagged],
      ].map(([key, list]) =>
        (list as typeof all).length ? (
          <section
            key={key as string}
            aria-label={t(key as "unanswered", { n: digits((list as typeof all).length, locale) })}
          >
            <h2 className="mb-2 font-semibold">
              {t(key as "unanswered", { n: digits((list as typeof all).length, locale) })}
            </h2>
            <ul className="flex flex-wrap gap-2">
              {(list as typeof all).map((q) => (
                <li key={q.id}>
                  <Link
                    className="inline-flex min-h-11 items-center rounded-md border border-line px-3 py-1 text-sm hover:bg-surface-2"
                    href={`/a/${attemptId}/s/${q.section}/q/${q.n}`}
                  >
                    {t("goTo", { n: digits(q.n + 1, locale) })}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ) : null,
      )}
      <div>
        <ConfirmDialog
          onOpenChange={() => setFailed(false)}
          trigger={
            <Button
              loading={pending}
              disabled={
                !readable ||
                readFailed ||
                !store ||
                locked ||
                sync.status === "rejected" ||
                sync.status === "closed" ||
                sync.status === "locked"
              }
            >
              <Send aria-hidden /> {t("submit")}
            </Button>
          }
          title={t("submit")}
          description={
            <>
              {t("submitConfirm")}
              {failed ? (
                <span role="alert" className="mt-3 block text-danger-fg">
                  {t("failed")}
                </span>
              ) : null}
            </>
          }
          confirmDisabled={
            pending ||
            !readable ||
            readFailed ||
            !store ||
            locked ||
            ["closed", "rejected", "locked"].includes(sync.status)
          }
          confirmLabel={t("submit")}
          cancelLabel={common("cancel")}
          onConfirm={async () => {
            start(async () => {
              setFailed(false);
              try {
                setFailed(!(await submit()));
              } catch {
                setFailed(true);
              }
            });
          }}
        />
      </div>
    </main>
  );
}
