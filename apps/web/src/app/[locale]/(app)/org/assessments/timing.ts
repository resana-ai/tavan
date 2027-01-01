import type { ActionResult } from "@/lib/action-result";
import { latin } from "@/lib/form";

const limits = {
  deadline_days: [
    1,
    30,
    "Enter a deadline of 1 to 30 whole days.",
    "مهلت را به روز با عددی صحیح از ۱ تا ۳۰ وارد کنید.",
  ],
  max_minutes: [
    5,
    180,
    "Enter a whole number of minutes from 5 to 180.",
    "زمان را به دقیقه با عددی صحیح از ۵ تا ۱۸۰ وارد کنید.",
  ],
  max_attempts: [
    1,
    100_000,
    "Enter a whole number of attempts from 1 to 100,000.",
    "تعداد دفعات را با عددی صحیح از ۱ تا ۱۰۰٬۰۰۰ وارد کنید.",
  ],
  before_deadline_hours: [
    1,
    Number.MAX_SAFE_INTEGER,
    "Enter a valid whole number of hours before the deadline.",
    "ساعت یادآوری پیش از مهلت را با عدد صحیح مثبت وارد کنید.",
  ],
  after_invite_hours: [
    1,
    Number.MAX_SAFE_INTEGER,
    "Enter a valid whole number of hours after the invitation.",
    "ساعت یادآوری پس از دعوت را با عدد صحیح مثبت وارد کنید.",
  ],
} as const;
type Field = keyof typeof limits;

/** A blank optional field is null. Never treat a malformed value as a request to remove a limit. */
export function timingValue(field: Field, input: FormDataEntryValue | null): number | null | undefined {
  if (input === null) return null;
  if (typeof input !== "string") return undefined;
  const digits = input.trim().replace(/[۰-۹٠-٩]/g, latin);
  if (!digits) return null;
  if (!/^(?:\d+|\d{1,3}(?:[,٬ \u00a0\u202f]\d{3})+)$/.test(digits)) return undefined;
  const value = Number(latin(digits));
  const [min, max] = limits[field];
  if (value < min || value > max) return undefined;
  // Individual invitations can override the default deadline. Bound offsets only by Python's datetime range.
  if (field === "before_deadline_hours" && Date.now() - value * 3_600_000 < Date.parse("0001-01-01T00:00:00Z"))
    return undefined;
  if (field === "after_invite_hours" && Date.now() + value * 3_600_000 > Date.parse("9999-12-31T23:59:59Z"))
    return undefined;
  return value;
}

export function timingError(field: Field, locale: string): Extract<ActionResult, { ok: false }> {
  const title = limits[field][locale === "en" ? 2 : 3];
  return { ok: false, error: { status: 422, title, fields: { [field]: title } } };
}
