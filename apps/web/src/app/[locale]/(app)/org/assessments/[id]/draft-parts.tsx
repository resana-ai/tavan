"use client";

import { ArrowDown, ArrowUp, Check, Plus, Search, Trash2 } from "lucide-react";
import { useState, useTransition } from "react";
import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { toast } from "@resana/ui/toast";
import { findTests, saveParts, type Choices, type DraftPart } from "./part-actions";

interface Props {
  id: string;
  version: number;
  parts: DraftPart[];
  fa: boolean;
}

export function DraftParts({ id, version, parts, fa }: Props) {
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState(parts);
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [choices, setChoices] = useState<Choices | null>(null);
  const [warning, setWarning] = useState("");
  const [busy, start] = useTransition();
  const total = rows.reduce((sum, row) => sum + row.minutes, 0);
  const change = rows.length !== parts.length || rows.some((row, index) => row.key !== parts[index]?.key);
  const digits = (n: number) => n.toLocaleString(fa ? "fa-IR" : "en");
  const time = (n: number) => digits(n) + (fa ? " دقیقه" : " min");
  const unavailable = fa ? "آزمون‌ها بارگذاری نشدند. دوباره تلاش کنید." : "Tests could not be loaded. Try again.";
  const retry = fa
    ? "ذخیره تأیید نشد. انتخاب‌هایتان هنوز اینجا هستند."
    : "Save unconfirmed. Your selection is still here.";
  const search = (term: string, cursor?: string) => {
    setWarning("");
    start(async () => {
      try {
        const page = await findTests(term, cursor);
        if (!page) return setWarning(unavailable);
        setSubmitted(term);
        setChoices(page);
      } catch {
        setWarning(unavailable);
      }
    });
  };
  const save = () => {
    setWarning("");
    start(async () => {
      try {
        const status = await saveParts(
          id,
          version,
          rows.map((p) => p.key),
        );
        if (status === 200) {
          toast({ title: fa ? "بخش‌ها در پیش‌نویس ذخیره شدند" : "Draft parts saved", tone: "success" });
          return;
        }
        if (status === 412 || status === 409) {
          setWarning(
            fa
              ? "پیش‌نویس یا نسخهٔ آزمون تغییر کرده است. قبل از ذخیره صفحه را دوباره بارگذاری و تغییرات را بررسی کنید."
              : "The draft or a test has changed. Reload and review the latest version before saving.",
          );
        } else if (status === 422 || status === 404) {
          setWarning(
            fa
              ? "یکی از آزمون‌ها دیگر در دسترس نیست. آزمون دیگری انتخاب کنید."
              : "A selected test is no longer available. Review your choices.",
          );
        } else {
          setWarning(retry);
        }
      } catch {
        setWarning(retry);
      }
    });
  };
  function move(index: number, delta: number) {
    const list = [...rows];
    const [item] = list.splice(index, 1);
    if (item) list.splice(index + delta, 0, item);
    setRows(list);
  }

  return (
    <div className="space-y-4">
      {rows.length ? (
        <ol className="divide-y divide-line">
          {rows.map((part, i) => (
            <li key={part.key} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="flex min-w-0 flex-wrap items-center gap-2">
                <bdi className="font-medium wrap-anywhere">
                  {digits(i + 1)}. {part.title}
                </bdi>
                <span className="text-sm text-muted">{time(part.minutes)}</span>
              </span>
              {open ? (
                <span className="flex gap-1">
                  <Button
                    variant="ghost"
                    className="size-11 p-0"
                    disabled={busy || i === 0}
                    aria-label={(fa ? "بالا بردن " : "Move up ") + part.title}
                    onClick={() => move(i, -1)}
                  >
                    <ArrowUp aria-hidden />
                  </Button>
                  <Button
                    variant="ghost"
                    className="size-11 p-0"
                    disabled={busy || i === rows.length - 1}
                    aria-label={(fa ? "پایین بردن " : "Move down ") + part.title}
                    onClick={() => move(i, 1)}
                  >
                    <ArrowDown aria-hidden />
                  </Button>
                  <Button
                    variant="ghost"
                    className="size-11 p-0"
                    disabled={busy}
                    aria-label={(fa ? "حذف " : "Remove ") + part.title}
                    onClick={() => setRows(rows.filter((p) => p !== part))}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </span>
              ) : null}
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm text-muted">
          {fa
            ? "برای شروع یک آزمون انتخاب کنید. ذخیرهٔ پیش‌نویس دعوت‌نامه‌ای نمی‌فرستد."
            : "Choose a test to start. Saving the draft sends no invitations."}
        </p>
      )}
      {open ? (
        <div className="space-y-4" aria-busy={busy}>
          <p className="text-sm" role="status">
            {fa
              ? `${digits(rows.length)} از ۱۰ بخش · ${digits(total)} از ۱۸۰ دقیقه`
              : `${rows.length} of 10 parts · ${total} of 180 minutes`}
          </p>
          <form
            role="search"
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              search(query);
            }}
          >
            <Input
              type="search"
              value={query}
              maxLength={100}
              disabled={busy}
              onChange={(event) => setQuery(event.target.value)}
              aria-label={fa ? "جست‌وجوی آزمون" : "Search tests"}
              placeholder={fa ? "نام آزمون یا مهارت" : "Test name or skill"}
            />
            <Button type="submit" variant="outline" disabled={busy}>
              <Search aria-hidden />
              {fa ? "جست‌وجو" : "Search"}
            </Button>
          </form>
          {choices ? (
            <>
              {!choices.items.length && <p>{fa ? "آزمونی پیدا نشد." : "No matching tests."}</p>}
              <ul className="max-h-72 divide-y divide-line overflow-y-auto">
                {choices.items.map((test) => {
                  const added = rows.some((part) => part.test === test.test);
                  const full = total + test.minutes > 180 || rows.length >= 10;
                  const label = added
                    ? fa
                      ? "انتخاب شد"
                      : "Selected"
                    : test.unavailable
                      ? fa
                        ? "کدنویسی غیرفعال است"
                        : "Coding disabled"
                      : full
                        ? fa
                          ? "از حد مجاز بیشتر است"
                          : "Exceeds limit"
                        : fa
                          ? "افزودن"
                          : "Add";
                  return (
                    <li key={test.key} className="flex flex-wrap items-center justify-between gap-2 py-2 pe-2">
                      <span className="min-w-0 text-sm">
                        <bdi className="block font-medium wrap-anywhere">{test.title}</bdi>
                        <span className="text-muted">
                          {time(test.minutes)} · {digits(test.questions)} {fa ? "پرسش" : "questions"}
                        </span>
                      </span>
                      <Button
                        className="min-h-11"
                        variant="outline"
                        disabled={busy || added || test.unavailable || full}
                        aria-label={label + " " + test.title}
                        onClick={() => setRows([...rows, test])}
                      >
                        {added ? <Check aria-hidden /> : !test.unavailable && !full ? <Plus aria-hidden /> : null}
                        {label}
                      </Button>
                    </li>
                  );
                })}
              </ul>
              <div className="flex flex-wrap gap-2">
                {choices.next && (
                  <Button variant="ghost" disabled={busy} onClick={() => search(submitted, choices.next ?? undefined)}>
                    {fa ? "صفحهٔ بعد" : "Next page"}
                  </Button>
                )}
                <Button
                  variant="ghost"
                  disabled={busy}
                  onClick={() => {
                    setQuery("");
                    search("");
                  }}
                >
                  {fa ? "همهٔ آزمون‌ها" : "All tests"}
                </Button>
              </div>
            </>
          ) : null}
          {warning && (
            <p role="alert" className="text-sm">
              {warning}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button disabled={busy || !change || !rows.length} onClick={save}>
              {fa ? "ذخیرهٔ بخش‌ها" : "Save parts"}
            </Button>
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => {
                setOpen(false);
                setRows(parts);
                setQuery("");
                setChoices(null);
                setWarning("");
              }}
            >
              {fa ? "لغو" : "Cancel"}
            </Button>
          </div>
        </div>
      ) : (
        <Button
          variant={parts.length ? "outline" : "primary"}
          onClick={() => {
            setOpen(true);
            search("");
          }}
        >
          <Plus aria-hidden />
          {parts.length ? (fa ? "ویرایش بخش‌ها" : "Edit parts") : fa ? "افزودن آزمون" : "Add a test"}
        </Button>
      )}
    </div>
  );
}
