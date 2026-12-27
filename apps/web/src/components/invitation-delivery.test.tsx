import { screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { MESSAGES, renderUI } from "@/test/intl";
import { InvitationDelivery } from "./invitation-delivery";

for (const locale of ["fa", "en"] as const) {
  const words = MESSAGES[locale].assessments;

  it("distinguishes invitation progress from a reminder outcome in " + locale, () => {
    renderUI(
      <>
        <InvitationDelivery channel="email" delivery={{ state: "delivered", reminder: false }} />
        <InvitationDelivery channel="sms" delivery={{ state: "failed", reminder: true }} />
        <InvitationDelivery channel="telegram" delivery={{ state: "queued", reminder: false }} />
      </>,
      locale,
    );
    expect(screen.getByText(words.invite.channels.email)).toBeVisible();
    expect(screen.getByText(words.detail.invitationDelivered)).toBeVisible();
    expect(screen.getByText(words.detail.reminderFailed)).toBeVisible();
    expect(screen.getByText(words.detail.invitationQueued)).toBeVisible();
    expect(screen.queryByText(words.detail.invitationFailed)).toBeNull();
  });

  it("does not invent a receipt for links or legacy messages in " + locale, () => {
    renderUI(
      <>
        <InvitationDelivery channel="email" />
        <InvitationDelivery channel="link" delivery={{ state: "delivered", reminder: false }} />
      </>,
      locale,
    );
    expect(screen.getByText(words.invite.channels.link)).toBeVisible();
    expect(screen.queryByText(words.detail.invitationDelivered)).toBeNull();
    expect(screen.queryByText(words.detail.invitationQueued)).toBeNull();
  });
}
