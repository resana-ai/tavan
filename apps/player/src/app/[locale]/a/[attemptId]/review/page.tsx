import { setRequestLocale } from "next-intl/server";
import { api } from "@/lib/server";
import type { AttemptView, SectionBundle } from "@/lib/types";
import { ReviewScreen } from "./review-screen";

export default async function ReviewPage({ params }: { params: Promise<{ locale: string; attemptId: string }> }) {
  const { locale, attemptId } = await params;
  setRequestLocale(locale);
  const { data } = await api<AttemptView>("GET", `/v1/attempts/${attemptId}`, { attempt: attemptId });
  // Reading an unopened timed section starts its clock. Reviewing another
  // section must not do this, nor request content that is already closed.
  const sections =
    data?.status === "in_progress"
      ? data.sections.map((part) => ({
          ...part,
          closed: part.closed || Boolean(part.closes_at && Date.parse(part.closes_at) <= Date.parse(data.server_time)),
        }))
      : [];
  const open = sections.filter((part) => !part.closed);
  const bundles = open.some((part) => part.timed && !part.closes_at)
    ? []
    : await Promise.all(
        open.map(({ index }) =>
          api<SectionBundle>("GET", `/v1/attempts/${attemptId}/sections/${index}`, { attempt: attemptId }),
        ),
      );
  return (
    <ReviewScreen
      attemptId={attemptId}
      sections={sections}
      bundles={bundles.flatMap((b) => (b.data ? [b.data] : []))}
    />
  );
}
