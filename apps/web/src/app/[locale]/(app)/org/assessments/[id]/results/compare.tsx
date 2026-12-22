"use client";

import { Scale } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { toast } from "@resana/ui/toast";
import { useLocale, useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { compareAttempts } from "./actions";

export interface Row {
  id: string;
  name: string;
}
type Comparison = {
  columns: { id: string; title: string | null }[];
  rows: {
    attempt_id: string;
    candidate: string;
    scaled: number | null;
    sections: { id: string; scaled: number | null }[];
  }[];
};

/** Tick two to five candidates and see them section by section. */
export function Compare({
  assessmentId,
  rows,
  children,
}: {
  assessmentId: string;
  rows: Row[];
  children: React.ReactNode;
}) {
  const t = useTranslations("assessments.results");
  const locale = useLocale();
  const [picked, setPicked] = useState<string[]>([]);
  const [result, setResult] = useState<Comparison | null>(null);
  const [pending, start] = useTransition();
  const fmt = (n: number | null | undefined) =>
    n == null ? "—" : new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en").format(Math.round(n));
  return (
    <div className="flex flex-col gap-4">
      <ul className="flex flex-wrap gap-x-6 gap-y-2" aria-label={t("compare")}>
        {rows.map((r) => (
          <li key={r.id}>
            <CheckboxField
              label={t("pick", { name: r.name })}
              checked={picked.includes(r.id)}
              disabled={pending || (!picked.includes(r.id) && picked.length >= 5)}
              onCheckedChange={(v) => {
                setResult(null);
                setPicked((p) => (v === true ? [...p, r.id] : p.filter((x) => x !== r.id)));
              }}
            />
          </li>
        ))}
      </ul>
      <div>
        <Button
          variant="outline"
          disabled={picked.length < 2}
          loading={pending}
          onClick={() => {
            setResult(null);
            start(async () => {
              const form = new FormData();
              form.set("assessment", assessmentId);
              picked.forEach((p) => form.append("attempt_id", p));
              const r = await compareAttempts(form);
              if (r.ok && r.data) setResult(r.data as Comparison);
              else if (!r.ok) toast({ title: r.error.title, tone: "danger" });
            });
          }}
        >
          <Scale aria-hidden /> {t("compare")}
        </Button>
      </div>
      {result ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("compareTitle")}</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <THead>
                <TR>
                  <TH>{t("candidate")}</TH>
                  <TH>{t("score")}</TH>
                  {result.columns.map((s) => (
                    <TH key={s.id}>{s.title}</TH>
                  ))}
                </TR>
              </THead>
              <TBody>
                {result.rows.map((a) => (
                  <TR key={a.attempt_id}>
                    <TD mobileLabel={t("candidate")}>{a.candidate}</TD>
                    <TD mobileLabel={t("score")}>{fmt(a.scaled)}</TD>
                    {result.columns.map((s) => (
                      <TD mobileLabel={s.title} key={s.id}>
                        {fmt(a.sections.find((x) => x.id === s.id)?.scaled)}
                      </TD>
                    ))}
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      ) : null}
      {children}
    </div>
  );
}
