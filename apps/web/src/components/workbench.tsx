"use client";
import { BookOpenCheck, CalendarClock, Download, X } from "lucide-react";
import { useState } from "react";
import type { TestSummary } from "@/lib/types";

type Test = Pick<
  TestSummary,
  "id" | "slug" | "duration_min" | "question_count" | "price_irr" | "title_fa" | "title_en"
>;
export function AssessmentPlanner({ fa, tests }: { fa: boolean; tests: Test[] }) {
  const [selected, setSelected] = useState<string[]>([]);
  const [minutes, setMinutes] = useState(60);
  const plan = tests.filter((item) => selected.includes(item.id));
  const label = (item: Test) => (fa ? item.title_fa : item.title_en) || item.title_fa;
  const n = (value: number) => value.toLocaleString(fa ? "fa-IR" : "en");
  const sum = (key: "duration_min" | "question_count" | "price_irr") =>
    plan.reduce((total, test) => total + test[key], 0);
  const total = sum("duration_min");
  const duration = fa ? "دقیقه" : "min";
  const exportPlan = plan
    .map(
      (item) =>
        label(item) + " · " + n(item.duration_min) + " " + duration + "\n" + (fa ? "" : "/en") + "/tests/" + item.slug,
    )
    .join("\n\n");
  if (!tests.length) return null;
  return (
    <section className="workbench">
      <header>
        <BookOpenCheck aria-hidden />
        <div>
          <h2>{fa ? "برنامهٔ آزمون من" : "My assessment plan"}</h2>
          <p>
            {fa
              ? "از نتایج همین صفحه آزمون انتخاب کنید تا زمان و هزینهٔ دریافت نشان را مقایسه کنید."
              : "Combine tests on this page to compare time and badge fees. Download your plan before changing filters."}
          </p>
        </div>
      </header>
      <div className="wb-row">
        <label className="grow">
          {fa ? "افزودن آزمون" : "Add test"}
          <select
            value=""
            onChange={(e) => {
              const id = e.target.value;
              if (id) setSelected((prev) => [...prev, id]);
            }}
          >
            <option value="">{fa ? "انتخاب از فهرست" : "Choose from results"}</option>
            {tests.map((test) => (
              <option key={test.id} disabled={selected.includes(test.id)} value={test.id}>
                {label(test)} · {n(test.duration_min)} {duration}
              </option>
            ))}
          </select>
        </label>
        <label>
          {fa ? "فرصت روزانه" : "Daily budget"}
          <select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>
            {[30, 45, 60, 90, 120].map((v) => (
              <option key={v} value={v}>
                {n(v)} {duration}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!!plan.length && (
        <>
          <ul className="divide-y divide-line">
            {plan.map((item) => (
              <li key={item.id} className="wb-row py-2">
                <a href={(fa ? "" : "/en") + "/tests/" + item.slug} className="grow hover:underline">
                  {label(item)}
                </a>
                <span>
                  {n(item.duration_min)} {duration}
                </span>
                <button
                  type="button"
                  aria-label={(fa ? "حذف " : "Remove ") + label(item)}
                  onClick={() => setSelected(selected.filter((id) => id !== item.id))}
                >
                  <X aria-hidden />
                </button>
              </li>
            ))}
          </ul>
          <div className="wb-stats" aria-live="polite">
            <span>
              {fa ? "مجموع زمان" : "Total time"}
              <b>
                {n(total)} {duration}
              </b>
            </span>
            <span>
              {fa ? "تعداد پرسش" : "Questions"}
              <b>{n(sum("question_count"))}</b>
            </span>
            <span>
              {fa ? "هزینهٔ نشان‌ها" : "Badge fees"}
              <b>
                {n(sum("price_irr") / 10)} {fa ? "تومان" : "toman"}
              </b>
            </span>
          </div>
          <div className="wb-row">
            <CalendarClock aria-hidden />
            <span className="grow">
              {plan.some((t) => t.duration_min > minutes)
                ? fa
                  ? "برای یکی از آزمون‌ها زمان بیشتری کنار بگذارید."
                  : "One test exceeds your daily budget. Allow a longer sitting."
                : (fa ? "حداقل روز لازم " : "Minimum days ") + n(Math.ceil(total / minutes))}
            </span>
            <a download="tavan-plan.txt" href={"data:text/plain;charset=utf-8," + encodeURIComponent(exportPlan)}>
              <Download aria-hidden />
              {fa ? "ذخیرهٔ برنامه" : "Save plan"}
            </a>
          </div>
        </>
      )}
    </section>
  );
}
