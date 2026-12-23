import { CircleCheck, Clock3, MailWarning } from "lucide-react";
import { useTranslations } from "next-intl";
import type { Invitation } from "@/lib/types";

const channels = ["sms", "email", "telegram", "bale", "link"] as const;
const receipts = {
  queued: [Clock3, "invitationQueued", "reminderQueued"],
  delivered: [CircleCheck, "invitationDelivered", "reminderDelivered"],
  failed: [MailWarning, "invitationFailed", "reminderFailed"],
} as const;

/** Receipt from the provider. Candidate progress is shown separately. */
export function InvitationDelivery({ channel, delivery }: Pick<Invitation, "channel" | "delivery">) {
  const t = useTranslations("assessments");
  const name = channels.find((item) => item === channel);
  const receipt = delivery && channel !== "link" ? receipts[delivery.state] : undefined;
  const Icon = receipt?.[0];
  return (
    <div className="grid gap-1">
      <span>{name ? t(`invite.channels.${name}`) : <bdi>{channel}</bdi>}</span>
      {receipt && Icon ? (
        <span
          className={`inline-flex items-center gap-1 text-xs leading-5 ${delivery?.state === "failed" ? "font-medium" : "text-muted"}`}
        >
          <Icon className="size-3.5 shrink-0" aria-hidden />
          {t(`detail.${delivery?.reminder ? receipt[2] : receipt[1]}`)}
        </span>
      ) : null}
    </div>
  );
}
