import { getTranslations, setRequestLocale } from "next-intl/server";
import { ResumeForm } from "./resume-form";

async function labels(locale: "en" | "fa") {
  const t = await getTranslations({ locale });
  return {
    name: t("meta.name"),
    title: t("resume.title"),
    noScript: t("resume.noScript"),
    description: t("resume.description"),
    attempt: t("resume.attempt"),
    code: t("resume.code"),
    go: t("resume.go"),
    failed: t("resume.failed"),
  };
}

export default async function ResumePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [fa, en] = await Promise.all([labels("fa"), labels("en")]);
  return <ResumeForm initial={locale === "en" ? "en" : "fa"} labels={{ fa, en }} />;
}
