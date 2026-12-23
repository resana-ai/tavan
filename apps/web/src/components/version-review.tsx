import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { getLocale, getTranslations } from "next-intl/server";
import { formatter } from "@/lib/format";
import type { Component, PublicationReview } from "@/lib/types";

export async function VersionReview({ review, components }: { review: PublicationReview; components: Component[] }) {
  const locale = await getLocale();
  const t = await getTranslations("assessments.detail");
  const { digits } = formatter(locale);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("versionReview")}</CardTitle>
        <p className="text-sm text-muted">{t("versionProtection")}</p>
      </CardHeader>
      <CardContent className="space-y-3">
        {!review.ready ? <Alert tone="warning">{t("unreadyVersion")}</Alert> : null}
        <ul className="max-h-80 divide-y divide-line overflow-y-auto">
          {review.rows.map((row, index) => {
            const part = components.find((section) => section.id === row.component_id);
            const same = row.version !== null && row.previous === row.version;
            return (
              <li key={index} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <span className="flex flex-wrap items-center gap-2">
                  <strong>{locale === "en" ? (part?.title_en ?? part?.title) : part?.title}</strong>
                  <bdi dir="ltr" className="break-all text-xs text-muted">
                    {row.id}
                  </bdi>
                </span>
                <span className="flex flex-wrap gap-2">
                  {!same && row.previous !== null ? (
                    <span className="text-muted">{t("previousVersion", { n: digits(row.previous) })}</span>
                  ) : null}
                  {row.kind === "removed" ? t("removedVersion") : null}
                  {row.version !== null ? (
                    <span>
                      {t(same ? "sameVersion" : row.previous === null ? "addedVersion" : "newVersion", {
                        n: digits(row.version),
                      })}
                    </span>
                  ) : null}
                  {!row.ready ? <strong>{t("pendingVersion")}</strong> : null}
                </span>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}
