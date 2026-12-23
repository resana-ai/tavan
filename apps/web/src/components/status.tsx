import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";

// Positive states use the product tone, the accent of the whole console.
const TONES: Record<string, BadgeTone> = {
  // applications
  submitted: "info",
  eligible: "product",
  not_eligible: "neutral",
  needs_review: "warning",
  waitlisted: "warning",
  booked: "info",
  interviewed: "product",
  trial: "product",
  on_hold: "warning",
  offered: "product",
  hired: "product",
  rejected: "neutral",
  withdrawn: "neutral",
  // bookings and slots
  held: "warning",
  confirmed: "product",
  attended: "product",
  no_show: "danger",
  cancelled: "neutral",
  // requisitions, openings, publications
  draft: "neutral",
  open: "product",
  paused: "warning",
  filled: "product",
  closed: "neutral",
  live: "product",
  published: "info",
  awaiting_manual: "warning",
  removal_pending: "warning",
  removed: "neutral",
  failed: "danger",
  unavailable: "neutral",
  // offers
  sent: "info",
  accepted: "product",
  declined: "neutral",
  expired: "neutral",
  // inbox and tasks
  answered: "info",
  escalated: "danger",
  done: "product",
  snoozed: "neutral",
};

/** A status as a colored badge with its Persian/English label (unknown values shown as is). */
export function Status({ value }: { value: string }) {
  const t = useTranslations("status");
  return (
    <Badge tone={TONES[value] ?? "neutral"} dot>
      {t.has(value) ? t(value) : value}
    </Badge>
  );
}
