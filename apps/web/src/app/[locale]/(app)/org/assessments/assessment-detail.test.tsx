import { within } from "@testing-library/react";
import { archiveAssessment, invitationAction } from "./[id]/actions";
import { ExtensionRow, InvitationActions, Lifecycle, LinkForm, LinkRow, SettingsForm } from "./[id]/detail-forms";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { renderUI, translator } from "@/test/intl";

const { refresh, push, toast } = vi.hoisted(() => ({ refresh: vi.fn(), push: vi.fn(), toast: vi.fn() }));
vi.mock("next/cache", () => ({ refresh }));
vi.mock("next/navigation", () => ({ redirect: push, notFound: vi.fn() }));
vi.mock("next/headers", () => ({
  cookies: async () =>
    new Map([
      ["tavan_session", { value: "session-fixture" }],
      ["tavan_org", { value: "org-fixture" }],
    ]),
}));
vi.mock("next-intl/server", () => ({
  getLocale: async () => "en",
  getTranslations: async (namespace?: string) => translator(namespace, "en"),
}));
vi.mock("@/lib/env", () => ({ env: () => ({ API_INTERNAL_URL: "https://tavan.test" }) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", useRouter: () => ({ push }) }));
vi.mock("@resana/ui/toast", () => ({ toast }));

const transport = vi.fn<typeof fetch>();
const reply = (payload: unknown, status = 200) => transport.mockResolvedValueOnce(Response.json(payload, { status }));
const opts = () => transport.mock.calls.at(-1)![1]!;
const body = () => JSON.parse(String(opts().body));
function form(fields: Record<string, string>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  return data;
}
function field(name: string, value: string) {
  fireEvent.change(document.querySelector("[name=" + name + "]")!, { target: { value } });
}
beforeEach(() => {
  vi.clearAllMocks();
  transport.mockReset();
  vi.stubGlobal("fetch", transport);
});
afterEach(() => vi.unstubAllGlobals());

const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const refreshed = (n = 1) => waitFor(() => expect(refresh).toHaveBeenCalledTimes(n));

it.each([true, false])("keeps the correct draft and published field boundary (locked %s)", async (locked) => {
  const s = {
    id: "assessment",
    version: 5,
    deadline_days: 7,
    randomize: true,
    before: null,
    after: null,
    accept: true,
  };
  renderUI(<SettingsForm locked={locked} s={s} />, "en");
  for (const check of screen.getAllByRole("checkbox")) {
    if (locked) expect(check).toBeDisabled();
    else expect(check).toBeEnabled();
  }
  field("deadline_days", "۱۰");
  field("after_invite_hours", "۱۸");
  reply({});
  click("Settings");
  await refreshed();
  expect(body().settings).toEqual({
    reminders: { before_deadline_hours: 24, after_invite_hours: 18 },
    deadline_days: 10,
    ...(locked ? {} : { accept_badges: ["*"], randomize: true }),
  });
  expect(opts().headers).toMatchObject({ "If-Match": '"5"' });
});

it("duplicates a blocked draft without publishing, then lets the user review the new version", async () => {
  renderUI(<Lifecycle id="a" status="draft" />, "en");
  expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
  reply({ id: "b" });
  click("Make a new version");
  await waitFor(() => expect(push).toHaveBeenCalledWith("/org/assessments/b"));
  expect(String(transport.mock.calls[0]![0])).toMatch(/assessments\/a\/duplicate$/);
});

it("preserves the exact reviewed version and waits for final confirmation", async () => {
  renderUI(<Lifecycle id="a" status="draft" reviewKey="review-3" />, "en");
  click("Publish");
  const dialog = await screen.findByRole("alertdialog");
  expect(transport).not.toHaveBeenCalled();
  reply({});
  fireEvent.click(within(dialog).getByRole("button", { name: "Publish" }));
  await refreshed();
  expect(opts().headers).toMatchObject({ "X-Tavan-Review": "review-3" });
  expect(transport).toHaveBeenCalledOnce();
});

it("retains the provided idempotency key when archiving and rejects an unknown invitation action", async () => {
  reply({});
  await archiveAssessment(form({ id: "a", _idem: "archive-1" }));
  expect(opts().headers).toMatchObject({ "Idempotency-Key": "archive-1" });
  expect(await invitationAction(form({ id: "a", action: "unknown" }))).toMatchObject({
    ok: false,
    error: { status: 422 },
  });
  expect(transport).toHaveBeenCalledOnce();
});

it("submits the chosen link limit and OTP policy without changing other public links", async () => {
  renderUI(<LinkForm id="assessment" />, "en");
  field("label", "Board");
  field("max_attempts", "۲۵");
  fireEvent.click(screen.getByRole("checkbox"));
  reply({});
  click("Create link");
  await refreshed();
  expect(body()).toEqual({ label: "Board", max_attempts: 25, require_otp: true });
});

it("closes only an active public link", async () => {
  const common = { used: "2 of 5", url: "https://tavan.test/link" };
  renderUI(
    <ul>
      <LinkRow link={{ ...common, status: "closed", id: "first" }} />
      <LinkRow link={{ ...common, status: "active", id: "second", label: "Hiring" }} />
    </ul>,
    "en",
  );
  reply({});
  click("Close");
  await refreshed();
  expect(opts().method).toBe("DELETE");
  expect(transport.mock.calls[0]![0]).toBe("https://tavan.test/v1/public-links/second");
});

it.each(["completed", "withdrawn", "cancelled"])("omits controls for %s invitations", (status) => {
  renderUI(<InvitationActions status={status} id="a" />, "en");
  expect(screen.queryByRole("button")).toBeNull();
});

it.each([
  ["Resend", "resend"],
  ["Extend 3 days", "extend"],
  ["Cancel", "cancel"],
] as const)("applies %s only to the selected invitation", async (label, action) => {
  renderUI(<InvitationActions status="sent" id="invite" />, "en");
  reply({});
  click(label);
  await refreshed();
  expect(transport.mock.calls[0]![0]).toBe("https://tavan.test/v1/invitations/invite/" + action);
  expect(body()).toEqual(action === "extend" ? { days: 3 } : {});
});

it.each(["Approve", "Reject"])("sends %s with an explicit extension decision", async (choice) => {
  renderUI(
    <ul>
      <ExtensionRow req={{ id: "ext", reason: "Scheduling", days: "3" }} />
    </ul>,
    "en",
  );
  reply({});
  click(choice);
  await refreshed();
  expect(body()).toEqual({ approve: choice === "Approve" });
});
