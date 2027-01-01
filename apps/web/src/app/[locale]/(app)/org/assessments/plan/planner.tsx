"use client";
import { ResultFilters } from "@/components/result-filters";

import { Button } from "@resana/ui/button";
import { ArrowDown, ArrowUp, Clock3, FileText, ListChecks, Save, Search, WandSparkles, X } from "lucide-react";
import { useRef, useState } from "react";
import { AppLink } from "@/components/app-link";
import { suggestFromJob } from "../new/actions";
import { saveDraft } from "./actions";
import { metrics, recommend, type Reference, type Test } from "./plan";

const field = "mt-1 w-full rounded-control border border-line bg-surface px-3 py-2 text-sm text-fg";
type Props = { org: string; fa: boolean; tests: Test[]; references: Reference[]; limited: boolean };

export function Planner({ org, fa, tests, references, limited }: Props) {
  const tr = (en: string, ir: string) => (fa ? ir : en);
  const n = (x: number) => x.toLocaleString(fa ? "fa" : "en");
  const label = (t: Test) => (fa ? t.title_fa : t.title_en) || t.title_fa;
  const [brief, setBrief] = useState("");
  const [job, setJob] = useState<Reference>();
  const [selected, setSelected] = useState(references[0]?.key ?? "");
  const [ids, setIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [budget, setBudget] = useState(60);
  const [count, setCount] = useState(5);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState("");
  const request = useRef<{ payload: string; key: string } | null>(null);
  const byId = new Map(tests.map((t) => [t.id, t]));
  const items = (keys: string[]) => keys.flatMap((id) => byId.get(id) ?? []);
  const choices = job ? [job, ...references] : references;
  const ref = choices.find((r) => r.key === selected);
  const targets = ref?.skills ?? [];
  const plan = items(ids);
  const baseline = items(ref?.ids ?? []);
  const within =
    Number.isInteger(budget) && budget >= 5 && budget <= 180 && Number.isInteger(count) && count >= 1 && count <= 10;
  const suggested = ref ? recommend(tests, ref, budget, count) : [];
  const totals = metrics(plan, targets);
  const preview = metrics(suggested, targets);
  const valid =
    within && !!plan.length && plan.length <= count && totals.minutes <= budget && plan.length === ids.length;
  const minute = tr("min", "دقیقه");
  function change(next: string[]) {
    setSaved("");
    setMessage("");
    setIds([...new Set(next)]);
  }
  function move(i: number, step: number) {
    const next = ids.slice();
    next.splice(i, 1);
    next.splice(i + step, 0, ids[i]!);
    change(next);
  }
  async function importFile(file?: File) {
    if (!file) return;
    setBusy(true);
    setMessage("");
    try {
      if (file.size > 80000 || !/\.(md|txt)$/i.test(file.name)) throw Error();
      const raw = await file.text();
      if (!raw.trim() || raw.length > 20000 || raw.includes("\0")) throw Error();
      setBrief(raw);
    } catch {
      setMessage(
        tr(
          "Choose a TXT or Markdown file containing 1–20,000 characters.",
          "فایل متنی یا مارک‌داون حاوی ۱ تا ۲۰٬۰۰۰ نویسه انتخاب کنید.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  async function analyse() {
    setBusy(true);
    setMessage("");
    try {
      const form = new FormData();
      form.set("job_text", brief.trim());
      form.set("locale", fa ? "fa" : "en");
      const response = await suggestFromJob(form);
      if (!response.ok) {
        setMessage(response.error.title);
        return;
      }
      const matches = [...new Set(response.data?.test_ids ?? [])];
      const available = items(matches);
      if (!available.length) {
        setMessage(
          tr(
            "No matching catalogue tests. Try specific job skills or choose a role.",
            "آزمون منطبق پیدا نشد. مهارت‌های مشخص شغل را بنویسید یا یک نقش انتخاب کنید.",
          ),
        );
        return;
      }
      setJob({
        key: "brief",
        kind: "job",
        title: tr("Job brief suggestions", "پیشنهادهای شرح شغل"),
        ids: available.map((t) => t.id),
        skills: [...new Set(available.map((t) => t.skill_id))],
        missing: matches.length - available.length,
      });
      setSelected("brief");
      setBrief("");
      setMessage(
        tr(
          "Review the suggested skills. Your draft hasn't changed.",
          "مهارت‌های پیشنهادی را بازبینی کنید. پیش‌نویس شما تغییری نکرده است.",
        ),
      );
    } catch {
      setMessage(tr("Could not analyse the brief. Try again.", "بررسی شرح شغل انجام نشد. دوباره تلاش کنید."));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    if (!valid || saved || busy) return;
    const form = new FormData();
    form.set("title", title.trim());
    form.set("minutes", String(budget));
    form.set("org_id", org);
    form.set("locale", fa ? "fa" : "en");
    for (const t of plan) {
      form.append("test_ids", t.id);
      form.append("versions", String(t.version));
    }
    const payload = JSON.stringify([...form]);
    if (request.current?.payload !== payload) request.current = { payload, key: crypto.randomUUID() };
    form.set("_idem", request.current.key);
    setBusy(true);
    setMessage("");
    try {
      const result = await saveDraft(form);
      if (!result.ok) {
        setMessage(result.error.title);
        return;
      }
      if (!result.data?.id) throw Error();
      setSaved(result.data.id);
      request.current = null;
    } catch {
      setMessage(
        tr(
          "Could not confirm the save. Retry to check the same request.",
          "ذخیره تأیید نشد. برای بررسی همین درخواست دوباره تلاش کنید.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  const stats = metrics(baseline, targets);
  const rows = [
    [tr("Minutes", "دقیقه"), n(ref?.originalMinutes ?? stats.minutes), n(preview.minutes), n(totals.minutes)],
    [tr("Tests", "آزمون‌ها"), n(baseline.length), n(suggested.length), n(plan.length)],
    [tr("Questions", "پرسش‌ها"), n(stats.questions), n(preview.questions), n(totals.questions)],
    [
      tr("Skills covered", "مهارت‌های پوشش‌یافته"),
      ...[stats, preview, totals].map((s) => n(targets.length - s.gaps.length) + "/" + n(targets.length)),
    ],
  ];
  return (
    <fieldset disabled={busy} aria-busy={busy} className="min-w-0 space-y-5 text-sm">
      <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_9rem_9rem]">
        <label>
          {tr("Compare against", "مبنای مقایسه")}
          <select className={field} value={selected} onChange={(e) => setSelected(e.target.value)}>
            <option value="">{tr("Custom plan", "طرح دلخواه")}</option>
            {(["role", "assessment", "job"] as const).map((kind) => (
              <optgroup
                key={kind}
                label={
                  kind === "role"
                    ? tr("Role templates", "الگوهای نقش")
                    : kind === "assessment"
                      ? tr("Workspace assessments", "ارزیابی‌های سازمان")
                      : tr("Imported brief", "شرح شغل واردشده")
                }
              >
                {choices
                  .filter((r) => r.kind === kind)
                  .map((r) => (
                    <option key={r.key} value={r.key}>
                      {r.title}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label>
          {tr("Minute limit", "سقف دقیقه")}
          <input
            type="number"
            min={5}
            max={180}
            className={field}
            value={budget || ""}
            onChange={(e) => setBudget(Number(e.target.value))}
          />
        </label>
        <label>
          {tr("Test limit", "سقف آزمون")}
          <input
            type="number"
            min={1}
            max={10}
            className={field}
            value={count || ""}
            onChange={(e) => setCount(Number(e.target.value))}
          />
        </label>
      </div>
      {limited && (
        <p className="text-muted">
          {tr("Showing up to 100 recent items in each list.", "در هر فهرست حداکثر ۱۰۰ مورد اخیر نمایش داده می‌شود.")}
        </p>
      )}
      <details className="border-y border-line py-3">
        <summary className="cursor-pointer font-medium">{tr("Import a job brief", "وارد کردن شرح شغل")}</summary>
        <div className="mt-3 grid gap-3">
          <p className="text-muted">
            {tr(
              "Use a public job description without personal details. Requesting suggestions sends it to Core for skill matching and optional AI analysis.",
              "شرح شغل عمومی و بدون اطلاعات شخصی را وارد کنید. با درخواست پیشنهاد، متن برای تطبیق مهارت و تحلیل اختیاری هوش مصنوعی به هسته فرستاده می‌شود.",
            )}
          </p>
          <input
            type="file"
            accept=".txt,.md"
            aria-label={tr("Upload brief", "بارگذاری شرح شغل")}
            onChange={(e) => {
              void importFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <textarea
            className={field}
            dir="auto"
            rows={4}
            maxLength={20000}
            value={brief}
            onChange={(e) => setBrief(e.target.value)}
            placeholder={tr("Paste at least 20 characters", "دست‌کم ۲۰ کاراکتر وارد کنید")}
            aria-label={tr("Job description", "شرح شغل")}
          />
          <Button
            variant="outline"
            className="justify-self-start"
            disabled={brief.trim().length < 20 || busy}
            onClick={analyse}
          >
            <FileText aria-hidden />
            {tr("Suggest tests", "پیشنهاد آزمون")}
          </Button>
        </div>
      </details>
      {message && (
        <p role="status" className="rounded-control bg-surface-2 p-3">
          {message}
        </p>
      )}
      {!within && (
        <p role="alert">{tr("Choose 5–180 minutes and 1–10 tests.", "۵ تا ۱۸۰ دقیقه و ۱ تا ۱۰ آزمون انتخاب کنید.")}</p>
      )}
      {ref && (
        <section aria-label={tr("Comparison", "مقایسه")} className="space-y-3">
          <table className="w-full table-fixed text-start text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-line">
                {[
                  tr("Measure", "معیار"),
                  tr("Reference", "مبنا"),
                  tr("Suggested", "پیشنهاد"),
                  tr("Your plan", "طرح شما"),
                ].map((t) => (
                  <th className="py-2 text-start font-semibold" key={t}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr className="border-b border-line" key={row[0]}>
                  {row.map((cell, i) => (
                    <td className={i === 3 ? "bg-surface-2 px-2 py-2 font-semibold" : "py-2"} key={i}>
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {ref.kind === "assessment" && (
            <p className="text-muted">
              {tr(
                "Reference duration is historical. Copies use current library versions and workspace defaults.",
                "زمان مبنا مربوط به نسخهٔ ذخیره‌شده است. رونوشت با نسخهٔ کنونی کتابخانه و تنظیمات سازمان ساخته می‌شود.",
              )}
            </p>
          )}
          {ref.missing > 0 && (
            <p role="alert">
              {n(ref.missing)}{" "}
              {tr(
                "custom or unavailable items excluded from library comparisons. Full copying is disabled.",
                "مورد سفارشی یا ناموجود از مقایسه کنار گذاشته شد. رونوشت کامل ممکن نیست.",
              )}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => change(ref.ids)}
              disabled={!!ref.missing || !baseline.length}
            >
              <ListChecks aria-hidden />
              {tr("Copy reference", "رونوشت از مبنا")}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!suggested.length}
              onClick={() => change(suggested.map((t) => t.id))}
            >
              <WandSparkles aria-hidden />
              {tr("Use suggestion", "اعمال پیشنهاد")}
            </Button>
            <span className="text-muted">
              {tr(
                "One test per skill, prioritising coverage within your limits.",
                "برای هر مهارت یک آزمون، با اولویت بیشترین پوشش در محدودهٔ تعیین‌شده.",
              )}
            </span>
          </div>
          <p dir="auto">
            {suggested.map(label).join(tr(", ", "، ")) ||
              tr("No test fits the limits.", "هیچ آزمونی با این محدودیت‌ها سازگار نیست.")}
          </p>
        </section>
      )}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <h2 className="flex items-center gap-2 font-semibold">
            <Search aria-hidden className="size-4" />
            {tr("Test library", "کتابخانه آزمون")}
          </h2>
          <ResultFilters
            fa={fa}
            title={tr("Find tests", "انتخاب آزمون")}
            layout="catalogue"
            search={tr("Search tests", "جست‌وجوی آزمون")}
            labels={[tr("Difficulty", "سطح"), tr("Exercise type", "نوع تمرین"), tr("Selection", "وضعیت انتخاب")]}
            maximum={tr("Max minutes per test", "حداکثر دقیقه برای هر آزمون")}
            order={[tr("Shortest first", "کوتاه‌ترها"), tr("Longest first", "طولانی‌ترها")]}
            rows={tests.map((t) => ({
              text: [t.skill_id, t.title_en, t.title_fa, t.slug].join(" "),
              amount: t.duration_min,
              facets: [
                {
                  basic: tr("Basic", "پایه"),
                  intermediate: tr("Intermediate", "متوسط"),
                  advanced: tr("Advanced", "پیشرفته"),
                }[t.level],
                t.has_coding ? tr("Includes coding", "دارای برنامه‌نویسی") : tr("No coding", "بدون برنامه‌نویسی"),
                ids.includes(t.id) ? tr("In this draft", "در این پیش‌نویس") : tr("Not selected", "انتخاب‌نشده"),
              ],
            }))}
          >
            {tests.map((t) => (
              <label key={t.id} className="flex cursor-pointer items-center gap-3 py-3">
                <input
                  type="checkbox"
                  className="size-4 accent-fg"
                  checked={ids.includes(t.id)}
                  disabled={!ids.includes(t.id) && ids.length >= 10}
                  onChange={() => change(ids.includes(t.id) ? ids.filter((id) => id !== t.id) : [...ids, t.id])}
                />
                <span className="grow">
                  {label(t)}
                  <span className="block text-xs text-muted">
                    {t.skill_id} · {t.has_coding ? tr("Coding", "برنامه‌نویسی") + " · " : ""}
                    {n(t.question_count)} {tr("questions", "پرسش")}
                  </span>
                </span>
                <span>
                  {n(t.duration_min)} {minute}
                </span>
              </label>
            ))}
          </ResultFilters>
        </section>
        <section className="space-y-3">
          <h2 className="flex flex-wrap items-center gap-2 font-semibold">
            <Clock3 className="size-4" aria-hidden />
            {tr("Your draft", "پیش‌نویس شما")} · {n(totals.minutes)} / {n(budget)} {minute}
          </h2>
          <progress
            className="h-2 w-full appearance-none overflow-hidden rounded-full bg-surface-2 text-fg [&::-moz-progress-bar]:bg-fg [&::-webkit-progress-bar]:bg-surface-2 [&::-webkit-progress-value]:bg-fg"
            value={Math.min(totals.minutes, Math.max(1, budget))}
            max={Math.max(1, budget)}
            aria-label={tr("Minutes used", "زمان استفاده‌شده")}
          />
          {totals.coding > 0 && (
            <p className="text-muted">
              {tr(
                "Coding exercises included. Check language support and runner availability before publishing.",
                "تمرین برنامه‌نویسی دارد. پیش از انتشار، پشتیبانی زبان و امکان اجرای کد را بررسی کنید.",
              )}
            </p>
          )}
          {within && totals.minutes > budget && (
            <p role="alert">
              {n(totals.minutes - budget)} {tr("minutes over the limit", "دقیقه بیشتر از سقف زمان")}
            </p>
          )}
          {within && ids.length > count && (
            <p role="alert">
              {tr("Remove tests or raise the test limit.", "آزمونی حذف کنید یا سقف تعداد را افزایش دهید.")}
            </p>
          )}
          {!!totals.gaps.length && (
            <p className="text-muted">
              {tr("Missing skills", "مهارت‌های پوشش‌نیافته")} · {totals.gaps.join(tr(", ", "، "))}
            </p>
          )}
          {!ids.length && (
            <p>
              {tr("Choose library tests or apply a suggestion.", "از کتابخانه انتخاب کنید یا پیشنهاد را اعمال کنید.")}
            </p>
          )}
          <ol className="divide-y divide-line">
            {plan.map((t, i) => (
              <li key={t.id} className="flex items-center gap-1 py-2">
                <span className="grow">
                  {n(i + 1)}. {label(t)}{" "}
                  <span className="text-muted">
                    · {n(t.duration_min)} {minute}
                  </span>
                </span>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  disabled={i === 0}
                  aria-label={tr("Move up ", "بالا بردن ") + label(t)}
                  onClick={() => move(i, -1)}
                >
                  <ArrowUp />
                </Button>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  disabled={i === plan.length - 1}
                  aria-label={tr("Move down ", "پایین بردن ") + label(t)}
                  onClick={() => move(i, 1)}
                >
                  <ArrowDown />
                </Button>
                <Button
                  size="icon-sm"
                  variant="ghost"
                  aria-label={tr("Remove ", "حذف ") + label(t)}
                  onClick={() => change(ids.filter((id) => id !== t.id))}
                >
                  <X />
                </Button>
              </li>
            ))}
          </ol>
          <label className="block">
            {tr("New draft title", "عنوان پیش‌نویس تازه")}
            <input
              className={field}
              minLength={3}
              maxLength={200}
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                setSaved("");
              }}
            />
          </label>
          <Button onClick={save} disabled={!valid || title.trim().length < 3 || busy || !!saved}>
            <Save aria-hidden />
            {tr("Save as draft", "ذخیرهٔ پیش‌نویس")}
          </Button>
          {saved && (
            <p role="status">
              <AppLink className="underline" href={"/org/assessments/" + saved}>
                {tr("Draft saved. Open for review", "پیش‌نویس ذخیره شد. بازبینی کنید")}
              </AppLink>
            </p>
          )}
        </section>
      </div>
    </fieldset>
  );
}
