import { Alert } from "@resana/ui/alert";
import { Card, CardContent, CardHeader } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { hasUser, api } from "@/lib/server";
import { LandingForm } from "./landing-form";

type Props = { params: Promise<{ locale: string; token: string }> };
interface Landing {
  organization: string;
  title: string;
  minutes: number;
  deadline_at: string;
  deadline_display: string;
  signals: string[];
  never_recorded: string[];
  ai_policy: string;
  visible_to: string[];
  result_eta: string;
  status: string;
  consented: boolean;
  can_withdraw: boolean;
  extension_requested: boolean;
}

export default async function InvitationPage({ params }: Props) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("landing");
  const result = await api<Landing>("GET", `/v1/invitations/${token}/landing`);
  if (!result.ok || !result.data) {
    if (result.status !== 404 && result.status !== 410) {
      throw new Error(`Invitation unavailable (${result.status})`);
    }
    return (
      <main id="main" className="mx-auto max-w-lg px-4 py-16">
        <Alert tone="danger">
          <h1>{result.status === 410 ? t("expired") : t("notFound")}</h1>
        </Alert>
      </main>
    );
  }
  const l = result.data;
  const signedIn = await hasUser();
  return (
    <main id="main" className="mx-auto flex max-w-2xl flex-col gap-5 px-4 py-10">
      <Card>
        <CardHeader>
          <p className="text-sm text-muted">{l.organization}</p>
          <h1 className="text-2xl font-bold">{l.title}</h1>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <p>
            {t("minutes", {
              n: locale === "fa" ? String(l.minutes).replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[Number(d)] ?? d) : l.minutes,
            })}
          </p>
          <p>{t("deadline", { when: l.deadline_display })}</p>
          <section aria-label={t("recorded")}>
            <h2 className="mb-1 font-semibold">{t("recorded")}</h2>
            <ul className="list-inside list-disc text-sm">
              {l.signals.map((s) => (
                <li key={s}>{t.has(`signal.${s}`) ? t(`signal.${s}`) : s}</li>
              ))}
            </ul>
            <h2 className="mb-1 mt-3 font-semibold">{t("neverRecorded")}</h2>
            <ul className="flex flex-wrap gap-2 text-sm text-muted">
              {l.never_recorded.map((s) => (
                <li key={s} className="rounded bg-surface-2 px-2 py-0.5">
                  {t.has(`never.${s}`) ? t(`never.${s}`) : s}
                </li>
              ))}
            </ul>
          </section>
          <p className="text-sm">{t.has(`ai.${l.ai_policy}`) ? t(`ai.${l.ai_policy}`) : l.ai_policy}</p>
          <p className="text-sm">
            {t("visibleTo", {
              roles: l.visible_to
                .map((r) => (t.has(`role.${r}`) ? t(`role.${r}`) : r))
                .join(locale === "fa" ? "، " : ", "),
            })}
          </p>
          <p className="text-sm">{t("eta", { eta: l.result_eta })}</p>
        </CardContent>
      </Card>
      <LandingForm
        token={token}
        org={l.organization}
        signedIn={signedIn}
        status={l.status}
        canWithdraw={l.can_withdraw}
        extensionRequested={l.extension_requested}
      />
    </main>
  );
}
