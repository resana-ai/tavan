import { UIProvider } from "@resana/ui/provider";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { StrictMode, type ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import { Launcher } from "@/app/[locale]/launch/launcher";
import { PublicForm } from "@/app/[locale]/p/[token]/public-form";
import { LandingForm } from "@/app/[locale]/t/[token]/landing-form";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import * as actions from "@/lib/start-actions";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/start-actions", () => ({
  sendPublicOtp: vi.fn(),
  startFromPublicLink: vi.fn(),
  loadChallenge: vi.fn(),
  requestExtension: vi.fn(),
  startFromInvitation: vi.fn(),
  withdrawInvitation: vi.fn(),
}));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
  window.history.replaceState(null, "", "/");
});
const entry = "internalInvitationOnly";
const draw = (node: ReactNode, locale: "en" | "fa" = "en") =>
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : fa} timeZone="Asia/Tehran">
      <UIProvider locale={locale}>{node}</UIProvider>
    </NextIntlClientProvider>,
  );
const button = (name: string) => screen.getByRole("button", { name });
const box = (name: string) => screen.getByRole("textbox", { name });
const change = (name: string, value: string) => fireEvent.change(box(name), { target: { value } });
const invitation = {
  token: entry,
  signedIn: true,
  status: "sent",
  canWithdraw: true,
  extensionRequested: false,
  org: "Cedar",
};
const link = en.publicLink;
const landing = en.landing;
async function requestCode() {
  vi.mocked(actions.sendPublicOtp).mockResolvedValueOnce({ status: 201, ok: true, otpId: "one" });
  change(link.phone, "۰۹۱۲ ۰۰۰ ۰۰۰۰");
  fireEvent.click(button(link.sendCode));
  await screen.findByText(link.codeSent);
  await waitFor(() => expect(screen.getByRole("checkbox")).toBeEnabled());
}

it("asks the signed-in candidate for consent without also demanding a second phone code", async () => {
  vi.mocked(actions.startFromPublicLink).mockResolvedValueOnce({ ok: true, attemptId: "att_plain" });
  draw(<PublicForm token={entry} signedIn />);
  expect(screen.queryByLabelText(link.phone)).toBeNull();
  const start = button(landing.start);
  expect(start).toBeDisabled();
  change(link.name, "Dana");
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(start);
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/a/att_plain/check"));
  expect(actions.startFromPublicLink).toHaveBeenCalledWith(
    entry,
    expect.objectContaining({ shareResult: true, name: "Dana", locale: "en" }),
  );
});

it("invalidates the previous confirmation when the candidate edits their number", async () => {
  draw(<PublicForm token={entry} signedIn={false} />);
  expect(button(link.sendCode)).toBeDisabled();
  await requestCode();
  expect(actions.sendPublicOtp).toHaveBeenCalledWith(entry, "09120000000");
  change(link.code, "۱۲۳۴۵۶");
  expect(box(link.code)).toHaveValue("123456");
  fireEvent.click(screen.getByRole("checkbox"));
  expect(button(landing.start)).toBeEnabled();
  change(link.phone, "09120000001");
  expect(screen.queryByLabelText(link.code)).toBeNull();
  expect(button(landing.start)).toBeDisabled();
  expect(screen.getByRole("link", { name: en.common.signIn })).toHaveAttribute(
    "href",
    "/api/auth/login?returnTo=%2Fen%2Fp%2F" + entry,
  );
});

it("requests a human response to a required challenge and lets the candidate retry loading it", async () => {
  vi.mocked(actions.startFromPublicLink)
    .mockResolvedValueOnce({ ok: false, status: 429, captchaRequired: true })
    .mockResolvedValueOnce({ ok: true, attemptId: "att_done" });
  vi.mocked(actions.loadChallenge)
    .mockResolvedValueOnce(null)
    .mockResolvedValueOnce({ question: "Read the displayed prompt", token: "local-prompt" });
  draw(<PublicForm token={entry} signedIn={false} />);
  await requestCode();
  fireEvent.click(screen.getByRole("checkbox"));
  change(link.code, "abcde");
  expect(button(landing.start)).toBeDisabled();
  change(link.code, "012345");
  fireEvent.click(button(landing.start));
  const retry = await screen.findByRole("button", { name: en.common.retry });
  await waitFor(() => expect(retry).toBeEnabled());
  fireEvent.click(retry);
  await screen.findByText("Read the displayed prompt");
  await waitFor(() => expect(box(link.captcha)).toBeEnabled());
  expect(screen.queryByText(link.retry)).toBeNull();
  expect(screen.queryByText(link.closed)).toBeNull();
  expect(button(landing.start)).toBeDisabled();
  change(link.captcha, "۴");
  fireEvent.click(button(landing.start));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/a/att_done/check"));
  expect(actions.startFromPublicLink).toHaveBeenLastCalledWith(
    entry,
    expect.objectContaining({ captchaToken: "local-prompt", captchaAnswer: "4", code: "012345", otpId: "one" }),
  );
});

it("keeps answers on a failed code request and never assumes delivery", async () => {
  vi.mocked(actions.sendPublicOtp)
    .mockResolvedValueOnce({ ok: false, status: 429, title: "Retry later" })
    .mockRejectedValueOnce(new Error("offline"));
  draw(<PublicForm token={entry} signedIn={false} />);
  change(link.phone, "09120000001");
  fireEvent.click(button(link.sendCode));
  await screen.findByText("Retry later");
  await waitFor(() => expect(button(link.sendCode)).toBeEnabled());
  fireEvent.click(button(link.sendCode));
  await screen.findByText(link.retry);
  expect(actions.sendPublicOtp).toHaveBeenCalledTimes(2);
  expect(box(link.phone)).toHaveValue("09120000001");
  expect(screen.queryByText(link.codeSent)).toBeNull();
  expect(actions.startFromPublicLink).not.toHaveBeenCalled();
});

it("sends a consented invitation only once per explicit attempt and restores the check screen", async () => {
  vi.mocked(actions.startFromInvitation)
    .mockResolvedValueOnce({ ok: false, status: 410 })
    .mockResolvedValueOnce({ ok: true, attemptId: "att_done" });
  draw(<LandingForm {...invitation} />, "fa");
  expect(button(fa.landing.start)).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(button(fa.landing.start));
  await screen.findByText(fa.landing.expired);
  await waitFor(() => expect(button(fa.landing.start)).toBeEnabled());
  expect(actions.startFromInvitation).toHaveBeenCalledTimes(1);
  fireEvent.click(button(fa.landing.start));
  await waitFor(() => expect(router.push).toHaveBeenCalledWith("/a/att_done/check"));
  expect(actions.startFromInvitation).toHaveBeenCalledTimes(2);
  expect(actions.startFromInvitation).toHaveBeenCalledWith(entry, "fa", true, false);
});

it("uses local sign-in for anonymous visits and shows no actions after withdrawal", () => {
  const shown = draw(<LandingForm {...invitation} signedIn={false} />);
  expect(screen.getByRole("link", { name: en.common.signIn })).toHaveAttribute(
    "href",
    "/api/auth/login?returnTo=%2Fen%2Ft%2F" + entry,
  );
  shown.unmount();
  draw(<LandingForm {...invitation} status="withdrawn" />);
  expect(screen.getByText(landing.withdrawn)).toBeVisible();
  expect(screen.queryByRole("checkbox")).toBeNull();
});

it("keeps the withdrawal dialog open on failure, then disables the start path immediately on confirmation", async () => {
  vi.mocked(actions.withdrawInvitation).mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  draw(<LandingForm {...invitation} />);
  fireEvent.click(button(landing.withdraw));
  expect(actions.withdrawInvitation).not.toHaveBeenCalled();
  const dialog = within(await screen.findByRole("alertdialog"));
  fireEvent.click(dialog.getByRole("button", { name: landing.withdraw }));
  await dialog.findByText(landing.failed);
  await waitFor(() => expect(dialog.getByRole("button", { name: landing.withdraw })).toBeEnabled());
  fireEvent.click(dialog.getByRole("button", { name: landing.withdraw }));
  await screen.findByText(landing.withdrawn);
  expect(actions.withdrawInvitation).toHaveBeenCalledTimes(2);
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(router.refresh).toHaveBeenCalledTimes(1);
});

it("keeps the extension reason for retry and removes the action after a receipt", async () => {
  vi.mocked(actions.requestExtension).mockResolvedValueOnce(false).mockResolvedValueOnce(true);
  draw(<LandingForm {...invitation} />);
  fireEvent.click(screen.getByText(landing.extension, { selector: "summary" }));
  expect(button(landing.extension)).toBeDisabled();
  change(landing.extensionReason, "  Change of shift  ");
  fireEvent.click(button(landing.extension));
  await screen.findByText(landing.failed);
  expect(box(landing.extensionReason)).toHaveValue("  Change of shift  ");
  await waitFor(() => expect(button(landing.extension)).toBeEnabled());
  fireEvent.click(button(landing.extension));
  await screen.findByText(landing.extensionSent);
  expect(actions.requestExtension).toHaveBeenCalledWith(entry, "Change of shift");
  expect(screen.queryByRole("button", { name: landing.extension })).toBeNull();
});

it("handles strict-mode setup twice but makes a single private launch request", async () => {
  window.history.replaceState(null, "", "/en/launch#a=att_local&t=private&d=desktop");
  const fetched = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetched);
  draw(
    <StrictMode>
      <Launcher />
    </StrictMode>,
  );
  expect(window.location.hash).toBe("");
  await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/a/att_local/check"));
  expect(fetched).toHaveBeenCalledTimes(1);
  expect(screen.queryByText(en.launch.invalid)).toBeNull();
});

it.each(["", "#a=att_local&t=private&d=desktop"])(
  "offers a safe retry when the launch information is unavailable",
  async (fragment) => {
    window.history.replaceState(null, "", "/en/launch" + fragment);
    const fetched = vi.fn().mockRejectedValue(new Error("offline"));
    vi.stubGlobal("fetch", fetched);
    draw(<Launcher />);
    await screen.findByText(en.launch.invalid);
    expect(router.replace).not.toHaveBeenCalled();
    expect(window.location.hash).toBe("");
  },
);
