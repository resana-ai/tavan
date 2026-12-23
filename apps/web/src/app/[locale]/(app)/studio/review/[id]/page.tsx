import { Card } from "@resana/ui/card";
import { SkeletonCards } from "@resana/ui/skeleton";
import { BookOpenCheck, CheckCircle2, ClipboardList, FilePenLine, LibraryBig } from "lucide-react";
import { setRequestLocale } from "next-intl/server";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Guard } from "@/components/forbidden";
import { unwrap } from "@/lib/api/server";
import { call } from "@/lib/call";
import { PanelSheet, SignQuestion } from "./decision";

type Search = Record<string, string | string[] | undefined>;
type Props = { params: Promise<{ locale: string; id: string }>; searchParams: Promise<Search> };
type Question = {
  id: string;
  version: number;
  result: "approved" | "pending" | "revise";
  points: number;
  lang: string;
  type: string;
};
type Review = {
  test_id: string;
  version: number;
  cut_basis: "start" | "panel";
  cut_score: number;
  pool: "library" | "practice";
  items: Question[];
  selected?: Question & { can_decide: boolean; body_md: string; alt_text?: string; options: string[] };
};

async function ReviewDesk({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const values = await searchParams;
  const fa = locale === "fa";
  const version = Number(values.version);
  const pool = values.pool === "practice" ? "practice" : "library";
  const item = values.item;
  if (!/^[\w-]{1,40}$/.test(id) || !Number.isSafeInteger(version) || version < 1) notFound();
  if (item && (typeof item !== "string" || !/^[\w-]{1,40}$/.test(item))) notFound();
  const selected = typeof item === "string" ? item : undefined;
  const request = await call<Review>("GET", `/v1/ops/tests/${id}/review`, {
    query: {
      expected_version: version,
      pool,
      item_id: selected,
      item_version: selected ? Number(values.revision) : undefined,
    },
  });
  const back = (
    <AppLink className="inline-flex min-h-11 items-center gap-2 text-sm font-medium underline" href="/studio">
      <LibraryBig className="size-4" aria-hidden />
      {fa ? "بازگشت به فهرست آزمون‌ها" : "Back to the test library"}
    </AppLink>
  );
  if ([409, 422].includes(request.response.status)) {
    return (
      <Card role="status" className="space-y-3 p-5">
        <p>
          {fa
            ? "نسخهٔ انتخاب‌شده در دسترس نیست. از فهرست، نسخهٔ فعلی را باز کنید."
            : "This version is unavailable. Open the current test from the library."}
        </p>
        {back}
      </Card>
    );
  }
  const review = unwrap(request);
  const current = review.selected;
  const number = new Intl.NumberFormat(fa ? "fa-IR" : "en");
  const fmt = (n: number) => number.format(n);
  const decisions = {
    approved: fa ? "تأییدشده" : "Approved",
    pending: fa ? "در انتظار بررسی" : "Needs review",
    revise: fa ? "نیازمند اصلاح" : "Revision requested",
  };
  const approved = review.items.filter((row) => row.result === "approved").length;
  const base = `/studio/review/${id}?version=${version}`;
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      {back}
      <header className="space-y-2">
        <h1 className="flex items-center gap-3 text-2xl font-bold">
          <BookOpenCheck aria-hidden />
          {fa ? "بازبینی پرسش‌ها" : "Question review"}
        </h1>
        <p className="text-sm text-muted">
          {fa ? "شناسهٔ آزمون" : "Test ID"} <bdi className="break-all">{review.test_id}</bdi>
        </p>
        <p className="text-sm">
          {fa ? "نسخهٔ آزمون" : "Test version"} {fmt(version)} ·{" "}
          {review.cut_basis === "panel" ? (fa ? "حد نصاب هیئت" : "Panel mark") : fa ? "حد نصاب اولیه" : "Starting mark"}{" "}
          {fmt(review.cut_score)}%
        </p>
        <p className="max-w-prose text-sm text-muted">
          {fa
            ? "متن، گزینه‌ها و امتیاز هر پرسش را بررسی کنید. تنها فردی مستقل از نویسنده می‌تواند نظر نهایی را ثبت کند."
            : "Check wording, options and marks. Only a reviewer independent of the author can record a decision."}
        </p>
      </header>
      <nav className="flex flex-wrap gap-2" aria-label={fa ? "گروه پرسش‌ها" : "Question pool"}>
        {(["library", "practice"] as const).map((value) => (
          <AppLink
            key={value}
            prefetch={false}
            href={base + "&pool=" + value}
            aria-current={pool === value ? "page" : undefined}
            className="inline-flex min-h-11 items-center rounded-control border border-line px-4 aria-[current=page]:bg-fg aria-[current=page]:text-bg"
          >
            {value === "library" ? (fa ? "آزمون" : "Exam") : fa ? "تمرین" : "Practice"}
          </AppLink>
        ))}
      </nav>
      {current && (
        <Card id="question" className="scroll-mt-24 space-y-4 p-5">
          <h2 className="font-semibold">
            <bdi>{current.id}</bdi> · {fa ? "نسخه" : "Version"} {fmt(current.version)} · {fmt(current.points)}{" "}
            {fa ? "امتیاز" : "points"}
          </h2>
          <p className="whitespace-pre-wrap break-words" dir="auto">
            {current.body_md}
          </p>
          {current.alt_text && <p dir="auto">{current.alt_text}</p>}
          {current.options.length > 0 && (
            <ol className="ms-5 list-decimal space-y-2">
              {current.options.map((option, n) => (
                <li key={n}>
                  <bdi className="break-words">{option}</bdi>
                </li>
              ))}
            </ol>
          )}
          {current.can_decide ? (
            <SignQuestion
              key={current.id + ":" + current.version}
              id={id}
              version={version}
              pool={pool}
              item={current.id}
              revision={current.version}
              fa={fa}
            />
          ) : (
            <p role="status">
              {current.result === "pending"
                ? fa
                  ? "بازبین مستقل لازم است."
                  : "An independent reviewer is required."
                : decisions[current.result]}
            </p>
          )}
        </Card>
      )}
      <section aria-labelledby="questions">
        <h2 id="questions" className="mb-3 flex items-center gap-2 font-semibold">
          <ClipboardList className="size-5" aria-hidden />
          {fa
            ? `${fmt(approved)} از ${fmt(review.items.length)} پرسش تأیید شده`
            : `${fmt(approved)} of ${fmt(review.items.length)} approved`}
        </h2>
        {review.items.length === 0 && <p>{fa ? "پرسشی در این گروه نیست." : "No questions in this pool."}</p>}
        <ol className="divide-y divide-line">
          {review.items.map((row, n) => {
            const Icon = row.result === "approved" ? CheckCircle2 : FilePenLine;
            return (
              <li key={row.id + ":" + row.version}>
                <AppLink
                  prefetch={false}
                  href={
                    base +
                    "&pool=" +
                    pool +
                    "&item=" +
                    encodeURIComponent(row.id) +
                    "&revision=" +
                    row.version +
                    "#question"
                  }
                  aria-current={row.id === current?.id && row.version === current.version ? "step" : undefined}
                  className="flex min-h-11 flex-wrap items-center gap-x-4 gap-y-1 py-3 text-sm hover:underline aria-[current=step]:font-bold"
                >
                  <Icon className="size-4" aria-hidden />
                  {fa ? "پرسش" : "Question"} {fmt(n + 1)} · {fa ? "نسخه" : "Version"} {fmt(row.version)}
                  <span className="text-muted">
                    {fmt(row.points)} {fa ? "امتیاز" : "points"}
                  </span>
                  <span className="ms-auto">{decisions[row.result]}</span>
                </AppLink>
              </li>
            );
          })}
        </ol>
      </section>
      {pool === "library" && approved > 0 && approved === review.items.length && (
        <PanelSheet
          key={id + ":" + version}
          id={id}
          version={version}
          versions={Object.fromEntries(review.items.map((q) => [q.id, q.version]))}
          fa={fa}
        />
      )}
    </div>
  );
}

export default function ReviewPage(props: Props) {
  return (
    <Suspense fallback={<SkeletonCards count={2} label="…" />}>
      <Guard need="ops">
        <ReviewDesk {...props} />
      </Guard>
    </Suspense>
  );
}
