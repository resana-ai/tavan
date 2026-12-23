"use client";

import { ClipboardCheck, PenLine } from "lucide-react";
import { useState } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { saveCutScore, signQuestion } from "../../actions";
import { panelPacket } from "../../panel-packet";

type Base = { id: string; version: number; fa: boolean };
type Question = Base & { pool: string; item: string; revision: number };

export function SignQuestion({ id, version, fa, item, pool, revision }: Question) {
  const [choice, setChoice] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  return (
    <ActionForm
      action={signQuestion}
      success={fa ? "نظر شما ثبت شد." : "Decision recorded."}
      className="space-y-4 border-t border-line pt-4"
    >
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="version" value={version} />
      <input type="hidden" name="pool" value={pool} />
      <input type="hidden" name="item" value={item} />
      <input type="hidden" name="revision" value={revision} />
      <label className="block space-y-2">
        <span className="font-medium">{fa ? "نظر پیشنهادی" : "Draft decision"}</span>
        <select
          name="decision"
          required
          value={choice}
          className="block min-h-11 w-full rounded-control border border-line bg-bg px-3 text-fg"
          onChange={(event) => {
            setChoice(event.target.value);
            setConfirmed(false);
          }}
        >
          <option value="">{fa ? "یک نظر انتخاب کنید" : "Choose a decision"}</option>
          <option value="approve">{fa ? "تأیید این نسخه" : "Approve this version"}</option>
          <option value="wording">{fa ? "اصلاح متن" : "Revise wording"}</option>
          <option value="scoring">{fa ? "اصلاح امتیازدهی" : "Revise scoring"}</option>
          <option value="accessibility">{fa ? "اصلاح دسترسی‌پذیری" : "Revise accessibility"}</option>
          <option value="fairness">{fa ? "بازبینی سوگیری" : "Review fairness"}</option>
        </select>
      </label>
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input
          type="checkbox"
          name="confirmed"
          className="size-5 shrink-0"
          disabled={!choice}
          required
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        {fa
          ? "این نسخه را بررسی کرده‌ام و ثبت نهایی با حساب خودم را تأیید می‌کنم."
          : "I have reviewed this version and confirm a final decision under my account."}
      </label>
      <SubmitButton disabled={!choice || !confirmed} className="min-h-11">
        <PenLine className="size-4" aria-hidden />
        {fa ? "ثبت نظر نهایی" : "Record final decision"}
      </SubmitButton>
    </ActionForm>
  );
}

export function PanelSheet({ id, version, versions, fa }: Base & { versions: Record<string, number> }) {
  const [confirmed, setConfirmed] = useState(false);
  const [sheet, setSheet] = useState("");
  const valid = !!panelPacket(sheet, id, version, versions);
  return (
    <ActionForm
      action={saveCutScore}
      success={fa ? "حد نصاب ثبت شد." : "Panel mark recorded."}
      className="space-y-4 border-t border-line pt-4"
    >
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="version" value={version} />
      <input type="hidden" name="versions" value={JSON.stringify(versions)} />
      <input type="hidden" name="locale" value={fa ? "fa" : "en"} />
      <h2 className="font-semibold">{fa ? "ارزیابی هیئت کارشناسان" : "Expert panel ratings"}</h2>
      <p className="max-w-prose text-sm text-muted" id="panel-help">
        {fa
          ? "یک ورودی کامل برگهٔ بازبینی با فیلدهای test_id و draft را وارد کنید. ۵ تا ۳۰ کارشناس مستقل، احتمال پاسخ درست به هر پرسش را بین صفر و یک برآورد می‌کنند."
          : "Paste one complete review entry with test_id and draft. Each of 5–30 independent experts estimates a minimally qualified candidate’s probability of answering each question correctly, from 0 to 1."}
      </p>
      <label className="block space-y-2">
        <span>{fa ? "پیش‌نویس امتیازها" : "Draft ratings"}</span>
        <textarea
          rows={6}
          required
          name="panel"
          dir="ltr"
          aria-describedby="panel-help"
          value={sheet}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={!!sheet.trim() && !valid}
          onChange={(event) => {
            setSheet(event.target.value);
            setConfirmed(false);
          }}
          className="block w-full rounded-control border border-line bg-bg p-3 font-mono text-sm text-fg"
        />
      </label>
      {!!sheet.trim() && !valid && (
        <p role="status" className="text-sm text-muted">
          {fa
            ? "شناسه و نسخهٔ آزمون، نسخهٔ پرسش‌ها و امتیاز هر کارشناس مستقل را بررسی کنید."
            : "Check the test ID and version, each question version, and every independent expert’s ratings."}
        </p>
      )}
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input
          type="checkbox"
          name="confirmed"
          className="size-5 shrink-0"
          required
          checked={confirmed}
          disabled={!valid}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        {fa
          ? "اعتبار اعضای هیئت و تطابق نسخه‌ها را بررسی کرده‌ام."
          : "I verified the panel members and matched these question versions."}
      </label>
      <SubmitButton className="min-h-11" disabled={!valid || !confirmed}>
        <ClipboardCheck className="size-4" aria-hidden />
        {fa ? "ثبت حد نصاب نسخهٔ جدید" : "Save mark as new version"}
      </SubmitButton>
    </ActionForm>
  );
}
